"""Decision queries on the knowledge graph.

Spec §5.2: Q1, Q2-ETS, Q3, Q4, Q5, Q6, Q7, Q8, Q9, Q10, Q11.
"""

from collections.abc import Sequence
from typing import NamedTuple

import pandas as pd
from neo4j import Driver

# Order of the conservative checks; the first failure becomes the `reason`.
CHECKS = ("longueur", "tirant d'eau", "profondeur", "plafond passagers", "mouillage seulement")
PROVENANCE_KEYS = {
    "Ship": "imo",
    "Port": "id",
    "PortConstraint": "id",
    "Regulation": "id",
    "Route": "id",
    "Leg": "id",
}
# Cypher fragments of the ETS phase-in of $year, shared by Q2, Q9 and Q11 (`g` is EU_ETS).
_PHASE_KNOWN = (
    "[i IN range(0, size(g.phase_in_years) - 1) "
    "WHERE g.phase_in_years[i] <= $year | g.phase_in_values[i]] AS known "
)
_PHASE_VALUE = "CASE WHEN size(known) = 0 THEN 0.0 ELSE known[-1] END AS ph "


def _frame(records: list[dict], nullable: tuple[str, ...]) -> pd.DataFrame:
    """DataFrame keeping None (not NaN) in the `nullable` columns."""
    df = pd.DataFrame(records)
    for col in nullable:
        df[col] = pd.Series([r[col] for r in records], dtype=object)
    return df


def _first_failure(
    ship: dict, tender_only: bool, lim: dict[str, float], ukc_m: float
) -> str | None:
    """First failing check for one set of limits (a missing limit type does not restrict)."""
    inf = float("inf")
    ok = {
        "longueur": ship["loa_m"] <= lim.get("max_loa_m", inf),
        "tirant d'eau": ship["draft_m"] <= lim.get("max_draft_m", inf),
        "profondeur": ship["draft_m"] + ukc_m <= lim.get("depth_m", inf),
        "plafond passagers": ship["pax_max"] <= lim.get("max_pax", inf),
        "mouillage seulement": not tender_only,
    }
    return next((c for c in CHECKS if not ok[c]), None)


def is_seeded(driver: Driver, imo: int) -> bool:
    """True when the graph holds the Ship with this IMO number (i.e. `make seed` has run)."""
    rows, _, _ = driver.execute_query(
        "MATCH (s:Ship {imo: $imo}) RETURN count(s) > 0 AS ok", imo=imo
    )
    return bool(rows[0]["ok"])


def compatible_ports(driver: Driver, imo: int, ukc_m: float) -> pd.DataFrame:
    """Q1 — can the ship berth at each port?

    Conservative evaluation takes the strictest value of each limit type across sources,
    optimistic the most lenient; `conflict` marks ports where the sources disagree on the answer.

    Returns:
        DataFrame with port_id, name, ok_conservative, ok_optimistic, conflict, reason and
        ships_per_day (float, the strictest daily cap across sources; NaN when none).

    Raises:
        ValueError: if no Ship has this IMO number.
    """
    ships, _, _ = driver.execute_query(
        "MATCH (s:Ship {imo: $imo}) RETURN s.loa_m AS loa_m, s.draft_m AS draft_m, "
        "s.pax_max AS pax_max",
        imo=imo,
    )
    if not ships:
        raise ValueError(f"no Ship with imo {imo} in the graph (run `make seed`)")
    ship = dict(ships[0])
    rows, _, _ = driver.execute_query(
        "MATCH (p:Port) OPTIONAL MATCH (p)-[:HAS_CONSTRAINT]->(c:PortConstraint) "
        "WITH p, c.type AS t, min(c.value) AS lo, max(c.value) AS hi "
        "RETURN p.id AS port_id, p.name AS name, p.tender_only AS tender_only, "
        "       collect(CASE WHEN t IS NULL THEN null ELSE {t: t, lo: lo, hi: hi} END) AS lims "
        "ORDER BY port_id"
    )
    out = []
    for r in rows:
        lo = {x["t"]: x["lo"] for x in r["lims"]}
        hi = {x["t"]: x["hi"] for x in r["lims"]}
        reason = _first_failure(ship, r["tender_only"], lo, ukc_m)
        ok_cons = reason is None
        ok_opt = _first_failure(ship, r["tender_only"], hi, ukc_m) is None
        out.append(
            {
                "port_id": r["port_id"],
                "name": r["name"],
                "ok_conservative": ok_cons,
                "ok_optimistic": ok_opt,
                "conflict": ok_cons != ok_opt,
                "reason": reason,
                "ships_per_day": float(lo.get("ships_per_day", float("nan"))),
            }
        )
    return _frame(out, nullable=("reason",))


def leg_ets_factors(driver: Driver, route_id: str, year: int) -> pd.DataFrame:
    """Q2 — EU ETS share of each leg's emissions, computed in Cypher from the graph.

    Mirrors cruise.data.regulations.ets_leg_factor: coverage by the EU status of both ports times
    the phase-in of `year`; 0 when the assigned ship is not SUBJECT_TO EU_ETS.

    Returns:
        DataFrame with seq, dep, arr, ets_factor ordered by seq.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (r:Route {id: $rid})-[h:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(a:Port), "
        "      (l)-[:ARRIVES_AT]->(b:Port) "
        "MATCH (g:Regulation {id: 'EU_ETS'}) "
        "OPTIONAL MATCH (s:Ship)-[:ASSIGNED_TO]->(r) "
        "WITH h.seq AS seq, a, b, g, EXISTS { (s)-[:SUBJECT_TO]->(g) } AS subject, "
        + _PHASE_KNOWN
        + "WITH seq, a, b, g, subject, "
        + _PHASE_VALUE
        + "RETURN seq, a.id AS dep, b.id AS arr, "
        "  CASE WHEN NOT subject THEN 0.0 "
        "       WHEN a.eu AND b.eu THEN g.coverage_intra * ph "
        "       WHEN a.eu OR b.eu THEN g.coverage_extra * ph ELSE 0.0 END AS ets_factor "
        "ORDER BY seq",
        rid=route_id,
        year=year,
    )
    return pd.DataFrame([dict(r) for r in rows], columns=["seq", "dep", "arr", "ets_factor"])


def port_windows(driver: Driver, route_id: str) -> pd.DataFrame:
    """Q5 — published arrival/departure hours (from T0) of each call, rebuilt from the legs.

    Returns:
        DataFrame with seq, port_id, arr_h, dep_h; call k is where leg k arrives.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(a:Port), "
        "      (l)-[:ARRIVES_AT]->(b:Port) "
        "RETURN l.seq AS seq, a.id AS dep, b.id AS arr, l.dep_h AS dep_h, l.arr_h AS arr_h "
        "ORDER BY seq",
        rid=route_id,
    )
    if not rows:
        return pd.DataFrame(columns=["seq", "port_id", "arr_h", "dep_h"])
    calls = [{"seq": 0, "port_id": rows[0]["dep"], "arr_h": None, "dep_h": rows[0]["dep_h"]}]
    for k, leg in enumerate(rows, start=1):
        nxt = rows[k]["dep_h"] if k < len(rows) else None
        calls.append({"seq": k, "port_id": leg["arr"], "arr_h": leg["arr_h"], "dep_h": nxt})
    return _frame(calls, nullable=("arr_h", "dep_h"))


def sea_graph_export(driver: Driver) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Q4 — the sea graph as stored: grid waypoints plus port nodes, lanes and access links.

    Returns:
        nodes: id, lat, lon, kind ("grid"|"port"), zones (sorted list of zone ids, [] for ports).
        edges: a, b, nm, kind ("lane"|"access"); each stored relationship once (access: a = port).
    """
    wp, _, _ = driver.execute_query(
        "MATCH (w:Waypoint) "
        "RETURN w.id AS id, w.location.latitude AS lat, w.location.longitude AS lon, "
        "       'grid' AS kind, [(w)-[:IN_ZONE]->(z) | z.id] AS zones"
    )
    ports, _, _ = driver.execute_query(
        "MATCH (p:Port)-[:ACCESS]->() WITH DISTINCT p "
        "RETURN p.id AS id, p.location.latitude AS lat, p.location.longitude AS lon, "
        "       'port' AS kind, [] AS zones"
    )
    nodes = [{**dict(r), "zones": sorted(r["zones"])} for r in [*wp, *ports]]
    lanes, _, _ = driver.execute_query(
        "MATCH (a:Waypoint)-[l:SEA_LANE]->(b:Waypoint) "
        "RETURN a.id AS a, b.id AS b, l.nm AS nm, 'lane' AS kind"
    )
    access, _, _ = driver.execute_query(
        "MATCH (a:Port)-[l:ACCESS]->(b:Waypoint) "
        "RETURN a.id AS a, b.id AS b, l.nm AS nm, 'access' AS kind"
    )
    return (
        pd.DataFrame(nodes, columns=["id", "lat", "lon", "kind", "zones"]),
        pd.DataFrame([dict(r) for r in [*lanes, *access]], columns=["a", "b", "nm", "kind"]),
    )


def zones_crossed(driver: Driver, route_id: str, scenario_id: str) -> pd.DataFrame:
    """Q3 — regulatory and weather zones each leg crosses, with the scenario's weather alert.

    Weather values are the leg's EXPOSURE in the scenario: the zone's worst weather during
    that leg's window, not over the whole cruise (that overview is Scenario-[:CONDITIONS]).

    Returns:
        One row per (leg, zone) ordered by seq, zone_label, zone_id: seq, zone_id, zone_label
        ("RegulatoryZone"|"WeatherZone"), zone_type, nm_inside, binding (True when any
        regulation applying to the zone is binding; None for weather zones), regulations
        (sorted ids; [] for weather zones), hs_max, wind_max, alert_level, window_start_h,
        window_end_h (hours from T0 of the leg window; all five None for regulatory zones).

    Raises:
        ValueError: if no Scenario has this id.
    """
    known, _, _ = driver.execute_query(
        "MATCH (s:Scenario {id: $sid}) RETURN s.id AS id", sid=scenario_id
    )
    if not known:
        raise ValueError(f"no Scenario {scenario_id!r} in the graph (run `make seed`)")
    rows, _, _ = driver.execute_query(
        "MATCH (:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[c:CROSSES]->(z) "
        "WHERE z:RegulatoryZone OR z:WeatherZone "
        "OPTIONAL MATCH (g:Regulation)-[:APPLIES_TO]->(z) "
        "OPTIONAL MATCH (l)-[k:EXPOSURE {scenario_id: $sid}]->(z) "
        "WITH l, c, z, k, collect(CASE WHEN g IS NULL THEN null "
        "                         ELSE {id: g.id, binding: g.binding} END) AS regs "
        "RETURN l.seq AS seq, z.id AS zone_id, "
        "       CASE WHEN z:RegulatoryZone THEN 'RegulatoryZone' ELSE 'WeatherZone' END "
        "         AS zone_label, "
        "       z.type AS zone_type, c.nm_inside AS nm_inside, regs, "
        "       k.hs_max AS hs_max, k.wind_max AS wind_max, k.alert_level AS alert_level, "
        "       k.window_start_h AS window_start_h, k.window_end_h AS window_end_h "
        "ORDER BY seq, zone_label, zone_id",
        rid=route_id,
        sid=scenario_id,
    )
    out = []
    for r in rows:
        reg = r["zone_label"] == "RegulatoryZone"
        out.append(
            {
                "seq": r["seq"],
                "zone_id": r["zone_id"],
                "zone_label": r["zone_label"],
                "zone_type": r["zone_type"] if reg else "WEATHER",
                "nm_inside": r["nm_inside"],
                "binding": any(bool(x["binding"]) for x in r["regs"]) if reg else None,
                "regulations": sorted(x["id"] for x in r["regs"]) if reg else [],
                "hs_max": None if reg else r["hs_max"],
                "wind_max": None if reg else r["wind_max"],
                "alert_level": None if reg else r["alert_level"],
                "window_start_h": None if reg else r["window_start_h"],
                "window_end_h": None if reg else r["window_end_h"],
            }
        )
    cols = ["seq", "zone_id", "zone_label", "zone_type", "nm_inside", "binding", "regulations"]
    weather = ["hs_max", "wind_max", "alert_level", "window_start_h", "window_end_h"]
    if not out:
        return pd.DataFrame(columns=cols + weather)
    return _frame(out, nullable=("binding", *weather))


def provenance(driver: Driver, label: str, key: str, value) -> list[dict]:
    """Q7 — sources behind a node and its port constraints.

    Args:
        label, key: node label and its key property; only pairs in PROVENANCE_KEYS are accepted.
        value: key value (e.g. "LGO").

    Returns:
        One dict per Source: id, title, publisher, url, retrieved.

    Raises:
        ValueError: for a label/key pair outside the whitelist.
    """
    if label not in PROVENANCE_KEYS or PROVENANCE_KEYS[label] != key:
        raise ValueError(f"provenance: unsupported label/key {label!r}/{key!r}")
    rows, _, _ = driver.execute_query(
        f"MATCH (n:{label} {{{key}: $value}}) "  # label/key whitelisted above
        "OPTIONAL MATCH (n)-[:HAS_CONSTRAINT]->(c:PortConstraint) "
        "WITH n, collect(c) AS cs UNWIND [n] + cs AS x "
        "MATCH (x)-[:SOURCED_FROM]->(s:Source) "
        "RETURN DISTINCT s.id AS id, s.title AS title, s.publisher AS publisher, s.url AS url, "
        "       s.retrieved AS retrieved ORDER BY id",
        value=value,
    )
    return [dict(r) for r in rows]


def routing_rules(driver: Driver, imo: int) -> pd.DataFrame:
    """Q8 — zones M1 routing must treat as no-go or open-loop-ban for the ship.

    Binding regulations the ship is SUBJECT_TO: kind 'access' gives a no_go zone, an
    open_loop_banned_within_nm gives an open_loop_ban zone.

    Returns:
        DataFrame with zone_id, regulation_id, rule ordered by rule then zone_id.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (s:Ship {imo: $imo})-[:SUBJECT_TO]->(g:Regulation {binding: true})"
        "-[:APPLIES_TO]->(z:RegulatoryZone) "
        "WITH z, g, CASE WHEN g.kind = 'access' THEN 'no_go' "
        "                WHEN g.open_loop_banned_within_nm IS NOT NULL THEN 'open_loop_ban' "
        "           END AS rule "
        "WHERE rule IS NOT NULL "
        "RETURN z.id AS zone_id, g.id AS regulation_id, rule ORDER BY rule, zone_id",
        imo=imo,
    )
    return pd.DataFrame([dict(r) for r in rows], columns=["zone_id", "regulation_id", "rule"])


def berth_rules(driver: Driver, route_id: str, year: int) -> pd.DataFrame:
    """Q9 — per-stay berth rules: EU ETS share of at-berth emissions and open-loop ban.

    One row per call where leg `seq` arrives and leg `seq + 1` departs. `ets_factor` is the berth
    coverage by the port's EU status times the phase-in of `year` (as Q2), 0 when the assigned
    ship is not SUBJECT_TO EU_ETS. `open_loop_banned` holds when the ship is SUBJECT_TO a binding
    regulation with an `open_loop_banned` property that APPLIES_TO the port.

    Returns:
        DataFrame with seq, port_id, ets_factor, open_loop_banned ordered by seq.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (r:Route {id: $rid})-[h:HAS_LEG]->(:Leg)-[:ARRIVES_AT]->(p:Port), "
        "      (r)-[h2:HAS_LEG]->(:Leg)-[:DEPARTS_FROM]->(p) "
        "WHERE h2.seq = h.seq + 1 "
        "MATCH (g:Regulation {id: 'EU_ETS'}) "
        "OPTIONAL MATCH (s:Ship)-[:ASSIGNED_TO]->(r) "
        "WITH h.seq AS seq, p, g, s, EXISTS { (s)-[:SUBJECT_TO]->(g) } AS subject, "
        + _PHASE_KNOWN
        + "WITH seq, p, g, s, subject, "
        + _PHASE_VALUE
        + "RETURN seq, p.id AS port_id, "
        "  CASE WHEN NOT subject THEN 0.0 "
        "       WHEN p.eu THEN g.coverage_berth_eu * ph "
        "       ELSE g.coverage_berth_non_eu * ph END AS ets_factor, "
        "  EXISTS { MATCH (s)-[:SUBJECT_TO]->(b:Regulation {binding: true})-[:APPLIES_TO]->(p) "
        "           WHERE b.open_loop_banned IS NOT NULL } AS open_loop_banned "
        "ORDER BY seq",
        rid=route_id,
        year=year,
    )
    return pd.DataFrame(
        [dict(r) for r in rows], columns=["seq", "port_id", "ets_factor", "open_loop_banned"]
    )


def stay_taxes(driver: Driver, route_id: str, year: int) -> pd.DataFrame:
    """Q10 — per-stay passenger tax: threshold and the two per-passenger rates.

    One row per call where leg `seq` arrives and leg `seq + 1` departs, for the stays whose port
    a binding `fiscal` regulation APPLIES_TO that the assigned ship is SUBJECT_TO and that is in
    force by `year` (same `in_force_from` test as the SUBJECT_TO seeding).

    Returns:
        DataFrame with seq, port_id, threshold_h, eur_per_pax_le, eur_per_pax_gt (floats) ordered
        by seq.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (r:Route {id: $rid})-[h:HAS_LEG]->(:Leg)-[:ARRIVES_AT]->(p:Port), "
        "      (r)-[h2:HAS_LEG]->(:Leg)-[:DEPARTS_FROM]->(p) "
        "WHERE h2.seq = h.seq + 1 "
        "MATCH (s:Ship)-[:ASSIGNED_TO]->(r), "
        "      (s)-[:SUBJECT_TO]->(g:Regulation {kind: 'fiscal', binding: true})"
        "-[:APPLIES_TO]->(p) "
        "WHERE (g.in_force_from IS NULL OR toInteger(left(g.in_force_from, 4)) <= $year) "
        "RETURN h.seq AS seq, p.id AS port_id, "
        "  toFloat(g.stay_threshold_h) AS threshold_h, "
        "  toFloat(g.eur_per_pax_le_12h) AS eur_per_pax_le, "
        "  toFloat(g.eur_per_pax_gt_12h) AS eur_per_pax_gt "
        "ORDER BY seq",
        rid=route_id,
        year=year,
    )
    return pd.DataFrame(
        [dict(r) for r in rows],
        columns=["seq", "port_id", "threshold_h", "eur_per_pax_le", "eur_per_pax_gt"],
    )


def situation_measures(driver: Driver) -> pd.DataFrame:
    """Q6 — recovery measures the rules recommend for each situation, best first.

    Returns:
        DataFrame with situation_id, situation, trigger, measure_id, action, model_edit, rank
        ordered by situation_id, rank.
    """
    rows, _, _ = driver.execute_query(
        "MATCH (s:Situation)-[r:RECOMMENDS]->(m:Measure) "
        "RETURN s.id AS situation_id, s.name AS situation, s.trigger AS trigger, "
        "       m.id AS measure_id, m.action AS action, m.model_edit AS model_edit, "
        "       r.rank AS rank "
        "ORDER BY situation_id, rank"
    )
    cols = ["situation_id", "situation", "trigger", "measure_id", "action", "model_edit", "rank"]
    return pd.DataFrame([dict(r) for r in rows], columns=cols)


class ItineraryRules(NamedTuple):
    """Q2, Q9 and Q10 results for one port sequence."""

    legs: pd.DataFrame
    berths: pd.DataFrame
    taxes: pd.DataFrame


def itinerary_rules(driver: Driver, imo: int, ports: Sequence[str], year: int) -> ItineraryRules:
    """Q11 — Q2, Q9 and Q10 for any port sequence of one ship, without a stored Route.

    Leg k runs from ports[k-1] to ports[k]; stay i is at ports[i], 0 < i < len(ports) - 1.
    Same rules as Q2 (leg ETS share), Q9 (berth ETS share, open-loop ban) and Q10 (stay tax).

    Returns:
        ItineraryRules: legs (seq 1..m, Q2 columns), berths and taxes (seq 1..m-1, Q9/Q10 columns).

    Raises:
        ValueError: on fewer than 2 ports, an unknown port id or an unknown IMO.
    """
    ports = list(ports)
    if len(ports) < 2:
        raise ValueError(f"itinerary needs at least 2 ports, got {len(ports)}")
    ships, _, _ = driver.execute_query("MATCH (s:Ship {imo: $imo}) RETURN s.imo AS imo", imo=imo)
    if not ships:
        raise ValueError(f"no Ship with imo {imo} in the graph (run `make seed`)")
    known, _, _ = driver.execute_query(
        "MATCH (p:Port) WHERE p.id IN $ports RETURN p.id AS id", ports=ports
    )
    unknown = sorted(set(ports) - {r["id"] for r in known})
    if unknown:
        raise ValueError(f"unknown port ids {unknown} (run `make seed`)")
    legs, _, _ = driver.execute_query(
        "MATCH (g:Regulation {id: 'EU_ETS'}), (s:Ship {imo: $imo}) "
        "WITH g, EXISTS { (s)-[:SUBJECT_TO]->(g) } AS subject, "
        + _PHASE_KNOWN
        + "WITH g, subject, "
        "     " + _PHASE_VALUE + "UNWIND range(1, size($ports) - 1) AS seq "
        "MATCH (a:Port {id: $ports[seq - 1]}), (b:Port {id: $ports[seq]}) "
        "RETURN seq, a.id AS dep, b.id AS arr, "
        "  CASE WHEN NOT subject THEN 0.0 "
        "       WHEN a.eu AND b.eu THEN g.coverage_intra * ph "
        "       WHEN a.eu OR b.eu THEN g.coverage_extra * ph ELSE 0.0 END AS ets_factor "
        "ORDER BY seq",
        imo=imo,
        ports=ports,
        year=year,
    )
    berths, _, _ = driver.execute_query(
        "MATCH (g:Regulation {id: 'EU_ETS'}), (s:Ship {imo: $imo}) "
        "WITH g, s, EXISTS { (s)-[:SUBJECT_TO]->(g) } AS subject, " + _PHASE_KNOWN + "WITH g, s, "
        "     subject, " + _PHASE_VALUE + "UNWIND range(1, size($ports) - 2) AS seq "
        "MATCH (p:Port {id: $ports[seq]}) "
        "RETURN seq, p.id AS port_id, "
        "  CASE WHEN NOT subject THEN 0.0 "
        "       WHEN p.eu THEN g.coverage_berth_eu * ph "
        "       ELSE g.coverage_berth_non_eu * ph END AS ets_factor, "
        "  EXISTS { MATCH (s)-[:SUBJECT_TO]->(b:Regulation {binding: true})-[:APPLIES_TO]->(p) "
        "           WHERE b.open_loop_banned IS NOT NULL } AS open_loop_banned "
        "ORDER BY seq",
        imo=imo,
        ports=ports,
        year=year,
    )
    taxes, _, _ = driver.execute_query(
        "UNWIND range(1, size($ports) - 2) AS seq "
        "MATCH (p:Port {id: $ports[seq]}), (s:Ship {imo: $imo})"
        "-[:SUBJECT_TO]->(g:Regulation {kind: 'fiscal', binding: true})-[:APPLIES_TO]->(p) "
        "WHERE (g.in_force_from IS NULL OR toInteger(left(g.in_force_from, 4)) <= $year) "
        "RETURN seq, p.id AS port_id, "
        "  toFloat(g.stay_threshold_h) AS threshold_h, "
        "  toFloat(g.eur_per_pax_le_12h) AS eur_per_pax_le, "
        "  toFloat(g.eur_per_pax_gt_12h) AS eur_per_pax_gt "
        "ORDER BY seq",
        imo=imo,
        ports=ports,
        year=year,
    )
    return ItineraryRules(
        pd.DataFrame([dict(r) for r in legs], columns=["seq", "dep", "arr", "ets_factor"]),
        pd.DataFrame(
            [dict(r) for r in berths], columns=["seq", "port_id", "ets_factor", "open_loop_banned"]
        ),
        pd.DataFrame(
            [dict(r) for r in taxes],
            columns=["seq", "port_id", "threshold_h", "eur_per_pax_le", "eur_per_pax_gt"],
        ),
    )
