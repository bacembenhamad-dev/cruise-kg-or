"""Save, load and list optimisation runs as runtime Route and Leg nodes in the graph.

A saved run is a `Route {run: true}` with its legs, ports, crossed zones and scenario. It is
never flagged `seeded`, so `make seed` leaves it alone, and it can never replace the
published route.
"""

import math

import pandas as pd
import shapely
from neo4j import Driver, ManagedTransaction

from cruise.data.zones import Zone, zone_crossings
from cruise.models.runs import TOTAL_KEYS, LegRecord, RunRecord

RUN_LIST_COLUMNS = [
    "run_id",
    "kind",
    "scenario_id",
    "total_eur",
    "ashore_h",
    "max_hs_m",
    "converged",
    "params_hash",
]
LEG_FLOATS = ("nm", "dep_h", "arr_h", "v_kn", "fuel_t", "co2_t", "eur", "ets_factor", "max_hs_m")


def _none(v):
    """NaN as None (a null property is simply not stored); anything else unchanged."""
    return None if isinstance(v, float) and math.isnan(v) else v


def _nan(v) -> float:
    """Null as NaN, the inverse of `_none` for floats."""
    return float("nan") if v is None else float(v)


def _route_props(rec: RunRecord) -> dict:
    props = {
        "kind": rec.kind,
        "scenario_id": rec.scenario_id,
        "params_hash": rec.params_hash,
        "converged": rec.converged,
        "run": True,
        "param_keys": list(rec.params),
        "dual_rows": list(rec.duals),
        "dual_eur_per_h": [float(v) for v in rec.duals.values()],
    }
    props |= {k: _none(rec.totals[k]) for k in TOTAL_KEYS}
    props |= {f"param_{k}": _none(v) for k, v in rec.params.items()}
    return props


def _leg_row(rec: RunRecord, leg: LegRecord, zones: dict[str, Zone]) -> dict:
    row = {
        "id": f"{rec.run_id}:{leg.seq}",
        "seq": leg.seq,
        "a": leg.a,
        "b": leg.b,
        "within_limits": leg.within_limits,
        "geometry": leg.wkt,
        "t_h": _none(leg.arr_h - leg.dep_h),
        "crosses": zone_crossings(shapely.from_wkt(leg.wkt), zones),
    }
    return row | {k: _none(getattr(leg, k)) for k in LEG_FLOATS}


def _save(tx: ManagedTransaction, rec: RunRecord, imo: int, zones: dict[str, Zone]) -> None:
    existing = tx.run("MATCH (r:Route {id: $id}) RETURN r.run AS run", id=rec.run_id).data()
    if any(not r["run"] for r in existing):
        raise ValueError(f"refus d'écraser la route publiée {rec.run_id}")
    found = tx.run(
        "OPTIONAL MATCH (s:Scenario {id: $sid}) OPTIONAL MATCH (h:Ship {imo: $imo}) "
        "RETURN s IS NOT NULL AS scenario, h IS NOT NULL AS ship",
        sid=rec.scenario_id,
        imo=imo,
    ).single()
    if not (found["scenario"] and found["ship"]):
        raise ValueError(
            f"scénario {rec.scenario_id} ou navire absent du graphe : lancer make seed"
        )

    tx.run(
        "MATCH (r:Route {id: $id, run: true}) OPTIONAL MATCH (r)-[:HAS_LEG]->(l:Leg) "
        "DETACH DELETE l, r",
        id=rec.run_id,
    )
    tx.run(
        "MATCH (s:Ship {imo: $imo}), (sc:Scenario {id: $sid}) "
        "CREATE (r:Route {id: $id}) SET r += $props "
        "CREATE (s)-[:ASSIGNED_TO]->(r), (r)-[:OF_SCENARIO]->(sc)",
        imo=imo,
        sid=rec.scenario_id,
        id=rec.run_id,
        props=_route_props(rec),
    )
    rows = [_leg_row(rec, leg, zones) for leg in rec.legs]
    n = tx.run(
        "MATCH (r:Route {id: $id}) UNWIND $rows AS l "
        "MATCH (a:Port {id: l.a}), (b:Port {id: l.b}) "
        "CREATE (x:Leg {id: l.id, seq: l.seq, nm: l.nm, dep_h: l.dep_h, arr_h: l.arr_h, "
        "               t_h: l.t_h, v_kn: l.v_kn, fuel_t: l.fuel_t, co2_t: l.co2_t, "
        "               eur: l.eur, ets_factor: l.ets_factor, max_hs_m: l.max_hs_m, "
        "               within_limits: l.within_limits, geometry: l.geometry}) "
        "CREATE (r)-[:HAS_LEG {seq: l.seq}]->(x), (x)-[:DEPARTS_FROM]->(a), "
        "       (x)-[:ARRIVES_AT]->(b) "
        "RETURN count(x) AS n",
        id=rec.run_id,
        rows=rows,
    ).single()["n"]
    if n != len(rows):
        raise ValueError(f"port absent du graphe pour {len(rows) - n} trajet(s) : lancer make seed")
    tx.run(
        "MATCH (:Route {id: $id})-[:HAS_LEG]->(l:Leg) "
        "UNWIND $rows AS r WITH l, r WHERE l.seq = r.seq UNWIND r.crosses AS c "
        "MATCH (z) WHERE (z:RegulatoryZone OR z:WeatherZone) AND z.id = c.z "
        "CREATE (l)-[:CROSSES {nm_inside: c.nm}]->(z)",
        id=rec.run_id,
        rows=rows,
    )


def save_run(driver: Driver, rec: RunRecord, imo: int, zones: dict[str, Zone]) -> None:
    """Write a run to the graph in one transaction, replacing an earlier run with the same id.

    Raises:
        ValueError: when the id is that of a published route, or the scenario or ship is not
            in the graph. Nothing is written.
    """
    with driver.session() as session:
        session.execute_write(_save, rec, imo, zones)


def load_run(driver: Driver, run_id: str) -> RunRecord:
    """Read a saved run back, the exact inverse of `save_run`.

    Raises:
        KeyError: when no saved run has this id.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (r:Route {id: $id, run: true}) RETURN properties(r) AS p", id=run_id
    )
    if not rows:
        raise KeyError(run_id)
    p = rows[0]["p"]
    leg_rows, _, _ = driver.execute_query(
        "MATCH (:Route {id: $id})-[:HAS_LEG]->(l:Leg) "
        "MATCH (l)-[:DEPARTS_FROM]->(a:Port), (l)-[:ARRIVES_AT]->(b:Port) "
        "RETURN properties(l) AS l, a.id AS a, b.id AS b ORDER BY l.seq",
        id=run_id,
    )
    legs = tuple(
        LegRecord(
            seq=r["l"]["seq"],
            a=r["a"],
            b=r["b"],
            within_limits=r["l"]["within_limits"],
            wkt=r["l"]["geometry"],
            **{k: _nan(r["l"].get(k)) for k in LEG_FLOATS},
        )
        for r in leg_rows
    )
    return RunRecord(
        run_id=run_id,
        kind=p["kind"],
        scenario_id=p["scenario_id"],
        params={k: p.get(f"param_{k}") for k in p["param_keys"]},
        params_hash=p["params_hash"],
        totals={k: _nan(p.get(k)) for k in TOTAL_KEYS},
        legs=legs,
        duals=dict(zip(p["dual_rows"], p["dual_eur_per_h"], strict=True)),
        converged=p["converged"],
    )


def list_runs(driver: Driver) -> pd.DataFrame:
    """The saved runs (not the published route), one row each, sorted by run id."""
    rows, _, _ = driver.execute_query(
        "MATCH (r:Route {run: true}) RETURN r.id AS run_id, r.kind AS kind, "
        "r.scenario_id AS scenario_id, r.total_eur AS total_eur, r.ashore_h AS ashore_h, "
        "r.max_hs_m AS max_hs_m, r.converged AS converged, r.params_hash AS params_hash "
        "ORDER BY run_id"
    )
    return pd.DataFrame([dict(r) for r in rows], columns=RUN_LIST_COLUMNS)
