"""Load seed/ into Neo4j.

Idempotent: in one transaction the seed-owned part of the graph (sources, ship, ports, port
constraints, regulations, the published route) is made equal to seed/, so running it twice
changes nothing and a row deleted from seed/ disappears from the graph.
"""

from dataclasses import asdict
from pathlib import Path

from neo4j import Driver, ManagedTransaction

from cruise.config import load_config
from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import (
    ITINERARY_FILE,
    load_itinerary,
    load_port_constraints,
    load_ports,
    load_ship,
)
from cruise.data.recovery_rules import load_recovery_rules
from cruise.data.regulations import load_regulations
from cruise.data.seed_files import SEED_DIR, load_sources, read_seed_csv
from cruise.kg.driver import apply_schema, get_driver
from cruise.kg.seed_geo import collect_geo, write_geo, write_leg_geo

ROUTE_ID = "MSC-MERAVIGLIA-2026-07-20"
# (label, key) of seed-owned nodes (flagged seeded = true); those whose key left seed/ are
# deleted. Nodes created at runtime (no flag) are never touched.
SEEDED_NODES = (
    ("Source", "id"),
    ("Ship", "imo"),
    ("Port", "id"),
    ("PortConstraint", "id"),
    ("Regulation", "id"),
    ("RegulatoryZone", "id"),
    ("WeatherZone", "id"),
    ("Waypoint", "id"),
    ("Scenario", "id"),
    ("Situation", "id"),
    ("Measure", "id"),
)


def _collect(seed_dir: Path, route_id: str) -> dict:
    """Read and validate every seed file; return the query parameters."""
    ship = load_ship(seed_dir)
    ship_props = {
        k: v for k, v in asdict(ship).items() if k not in ("source_id", "other_source_ids")
    }
    ports = load_ports(seed_dir)
    cons = load_port_constraints(seed_dir)
    cons["id"] = cons["port_id"] + "|" + cons["type"] + "|" + cons["source_id"]
    regs = []
    for r in load_regulations(seed_dir):
        props = {k: v for k, v in asdict(r).items() if k not in ("phase_in", "params", "source_id")}
        props.pop("other_source_ids")
        props |= r.params
        props["phase_in_years"] = sorted(r.phase_in)
        props["phase_in_values"] = [float(r.phase_in[y]) for y in sorted(r.phase_in)]
        regs.append(
            {
                "id": r.id,
                "props": props,
                "applies_to": r.applies_to,
                "sources": [r.source_id, *r.other_source_ids],
            }
        )
    calls = load_itinerary(seed_dir)
    dm = load_distance_matrix(seed_dir)
    legs = []
    for k in range(1, len(calls)):
        a, b = calls[k - 1], calls[k]
        i, j = dm.ids.index(a.port_id), dm.ids.index(b.port_id)
        legs.append(
            {
                "id": f"{route_id}|{k}",
                "seq": k,
                "dep": a.port_id,
                "arr": b.port_id,
                "nm": float(dm.nm[i, j]),
                "dist_kind": str(dm.kind[i, j]),
                "source_id": str(dm.source[i, j]),
                "dep_h": a.dep_h,
                "arr_h": b.arr_h,
            }
        )
    situations, measures = load_recovery_rules(seed_dir)
    itinerary_sources = sorted(set(read_seed_csv(Path(seed_dir) / ITINERARY_FILE)["source_id"]))
    return {
        "sources": load_sources(seed_dir).to_dict("records"),
        "imo": ship.imo,
        "ship": ship_props,
        "ship_sources": [ship.source_id, *ship.other_source_ids],
        "ports": ports.to_dict("records"),
        "constraints": cons.to_dict("records"),
        "regulations": regs,
        "legs": legs,
        "route_sources": itinerary_sources,
        "situations": [
            {"id": s.id, "name": s.name, "trigger": s.trigger, "measures": list(s.measures)}
            for s in situations
        ],
        "measures": [asdict(m) for m in measures],
        "keys": {
            "Source": [s["id"] for s in load_sources(seed_dir).to_dict("records")],
            "Ship": [ship.imo],
            "Port": list(ports["id"]),
            "PortConstraint": list(cons["id"]),
            "Regulation": [r["id"] for r in regs],
            "Situation": [s.id for s in situations],
            "Measure": [m.id for m in measures],
        },
    }


def _write(tx: ManagedTransaction, d: dict, route_id: str, year: int) -> None:
    tx.run(
        "MATCH (r:Route {id: $rid}) OPTIONAL MATCH (r)-[:HAS_LEG]->(l:Leg) DETACH DELETE l, r",
        rid=route_id,
    )
    tx.run(
        "MATCH (a)-[x:SOURCED_FROM|HAS_CONSTRAINT|APPLIES_TO|SUBJECT_TO"
        "|SEA_LANE|ACCESS|IN_ZONE|CONDITIONS|RECOMMENDS]->(b) WHERE a.seeded AND b.seeded DELETE x"
    )
    for label, key in SEEDED_NODES:  # fixed internal names, not user input
        tx.run(
            f"MATCH (n:{label}) WHERE n.seeded AND NOT n.{key} IN $keys DETACH DELETE n",
            keys=d["keys"][label] if label in d["keys"] else d["geo"]["keys"][label],
        )

    tx.run(
        "UNWIND $rows AS r MERGE (s:Source {id: r.id}) SET s += r, s.seeded = true",
        rows=d["sources"],
    )
    tx.run(
        "MERGE (s:Ship {imo: $imo}) SET s += $props, s.seeded = true WITH s "
        "UNWIND $sources AS sid MATCH (src:Source {id: sid}) MERGE (s)-[:SOURCED_FROM]->(src)",
        imo=d["imo"],
        props=d["ship"],
        sources=d["ship_sources"],
    )
    tx.run(
        "UNWIND $rows AS r MERGE (p:Port {id: r.id}) "
        "SET p.name = r.name, p.country = r.country, p.eu = r.eu, p.tender_only = r.tender_only, "
        "    p.location = point({latitude: r.lat, longitude: r.lon}), p.seeded = true "
        "WITH p, r MATCH (s:Source {id: r.source_id}) "
        "MERGE (p)-[:SOURCED_FROM {field: 'location'}]->(s)",
        rows=d["ports"],
    )
    tx.run(
        "UNWIND $rows AS r WITH r WHERE r.tender_source_id <> '' "
        "MATCH (p:Port {id: r.id}), (s:Source {id: r.tender_source_id}) "
        "MERGE (p)-[:SOURCED_FROM {field: 'tender_only'}]->(s)",
        rows=d["ports"],
    )
    tx.run(
        "UNWIND $rows AS r MERGE (c:PortConstraint {id: r.id}) "
        "SET c.port_id = r.port_id, c.type = r.type, c.value = r.value, c.unit = r.unit, "
        "    c.status = r.status, c.seeded = true "
        "WITH c, r MATCH (p:Port {id: r.port_id}), (s:Source {id: r.source_id}) "
        "MERGE (p)-[:HAS_CONSTRAINT]->(c) MERGE (c)-[:SOURCED_FROM]->(s)",
        rows=d["constraints"],
    )
    tx.run(
        "UNWIND $rows AS r MERGE (g:Regulation {id: r.id}) "
        "SET g = r.props, g.seeded = true WITH g, r "
        "UNWIND r.sources AS sid MATCH (s:Source {id: sid}) MERGE (g)-[:SOURCED_FROM]->(s)",
        rows=d["regulations"],
    )
    tx.run(
        "UNWIND $rows AS r UNWIND r.applies_to AS pid "
        "MATCH (g:Regulation {id: r.id}), (p:Port {id: pid}) MERGE (g)-[:APPLIES_TO]->(p)",
        rows=d["regulations"],
    )
    tx.run(
        "UNWIND $rows AS r MERGE (m:Measure {id: r.id}) "
        "SET m.action = r.action, m.model_edit = r.model_edit, m.seeded = true",
        rows=d["measures"],
    )
    tx.run(
        "UNWIND $rows AS r MERGE (s:Situation {id: r.id}) "
        "SET s.name = r.name, s.trigger = r.trigger, s.seeded = true WITH s, r "
        "UNWIND range(0, size(r.measures) - 1) AS i "
        "MATCH (m:Measure {id: r.measures[i]}) MERGE (s)-[:RECOMMENDS {rank: i + 1}]->(m)",
        rows=d["situations"],
    )
    write_geo(tx, d["geo"])
    tx.run(
        "MATCH (s:Ship {imo: $imo}), (g:Regulation) "
        "WHERE (g.min_gt IS NULL OR s.gt >= g.min_gt) "
        "  AND (g.in_force_from IS NULL OR toInteger(left(g.in_force_from, 4)) <= $year) "
        "MERGE (s)-[:SUBJECT_TO]->(g)",
        imo=d["imo"],
        year=year,
    )
    tx.run(
        "MATCH (s:Ship {imo: $imo}) "
        "CREATE (r:Route {id: $rid, kind: 'published', year: $year})<-[:ASSIGNED_TO]-(s) "
        "WITH r UNWIND $sources AS sid MATCH (src:Source {id: sid}) "
        "CREATE (r)-[:SOURCED_FROM]->(src)",
        imo=d["imo"],
        rid=route_id,
        year=year,
        sources=d["route_sources"],
    )
    tx.run(
        "MATCH (r:Route {id: $rid}) UNWIND $legs AS l "
        "MATCH (a:Port {id: l.dep}), (b:Port {id: l.arr}) "
        "OPTIONAL MATCH (s:Source {id: l.source_id}) "
        "CREATE (x:Leg {id: l.id, seq: l.seq, nm: l.nm, dist_kind: l.dist_kind, "
        "               dep_h: l.dep_h, arr_h: l.arr_h}) "
        "CREATE (r)-[:HAS_LEG {seq: l.seq}]->(x), (x)-[:DEPARTS_FROM]->(a), "
        "       (x)-[:ARRIVES_AT]->(b) "
        "FOREACH (_ IN CASE WHEN s IS NULL THEN [] ELSE [1] END | "
        "         CREATE (x)-[:SOURCED_FROM {field: 'nm'}]->(s))",
        rid=route_id,
        legs=d["legs"],
    )
    write_leg_geo(tx, d["geo"], route_id)


def node_counts(driver: Driver) -> dict[str, int]:
    """Number of nodes per label in the whole graph."""
    rows, _, _ = driver.execute_query(
        "MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS c"
    )
    return {r["label"]: r["c"] for r in rows}


def seed_graph(
    driver: Driver,
    seed_dir: Path = SEED_DIR,
    year: int = 2026,
    route_id: str = ROUTE_ID,
    cfg: dict | None = None,
) -> dict[str, int]:
    """Apply the schema, load seed/ in one transaction and return node counts per label.

    The ship is SUBJECT_TO a regulation when its GT reaches min_gt (or there is none) and the
    rule is in force in `year`.
    """
    data = _collect(Path(seed_dir), route_id)
    data["geo"] = collect_geo(Path(seed_dir), cfg or load_config())
    apply_schema(driver)
    with driver.session() as session:
        session.execute_write(_write, data, route_id, year)
    return node_counts(driver)


def main() -> None:
    """CLI: `python -m cruise.kg.seed` (via `make seed`)."""
    cfg = load_config()
    drv = get_driver()
    try:
        counts = seed_graph(
            drv,
            Path(cfg["paths"]["seed"]),
            cfg["itinerary"]["year"],
            cfg["itinerary"]["id"],
            cfg,
        )
    finally:
        drv.close()
    for label, c in sorted(counts.items()):
        print(f"{label:15s} {c}")


if __name__ == "__main__":
    main()
