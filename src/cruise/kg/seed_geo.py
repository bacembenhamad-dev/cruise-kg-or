"""Sea graph and zones of the seed: Waypoint, RegulatoryZone, WeatherZone nodes and their links."""

from pathlib import Path

import shapely
from neo4j import ManagedTransaction

from cruise.data.geo import to_local_nm
from cruise.data.regulations import load_regulations
from cruise.data.sea_graph import load_sea_graph
from cruise.data.zones import load_land, regulatory_zones, weather_zones

BATCH = 5000
SIMPLIFY_DEG = 0.01
WKT_DECIMALS = 5
ALL_SEA_ZONE = "MED"  # contains every node, so no IN_ZONE edge is stored for it


def collect_geo(seed_dir: Path, cfg: dict) -> dict:
    """Build the zones and the sea graph from seed/ and return the query parameters."""
    seed_dir = Path(seed_dir)
    land = load_land(seed_dir)
    bbox = tuple(cfg["sea_graph"]["bbox"])
    zones = {**regulatory_zones(seed_dir, land, bbox), **weather_zones(seed_dir, land)}
    g = load_sea_graph(seed_dir, cfg)
    grid = [i for i, k in enumerate(g.kind) if k == "grid"]
    lon, lat = g.lon[grid], g.lat[grid]

    zone_rows = {"RegulatoryZone": [], "WeatherZone": []}
    in_zone = []
    for z in zones.values():
        wkt = shapely.to_wkt(
            z.geometry.simplify(SIMPLIFY_DEG, preserve_topology=True),
            rounding_precision=WKT_DECIMALS,
        )
        row = {"id": z.id, "name": z.name, "wkt": wkt, "sources": list(z.source_ids)}
        if z.kind == "RegulatoryZone":
            row |= {"type": z.type, "area_nm2": float(to_local_nm(z.geometry).area)}
        zone_rows[z.kind].append(row)
        if z.id != ALL_SEA_ZONE:
            hit = shapely.contains_xy(z.geometry, lon, lat)
            in_zone += [{"w": g.ids[grid[k]], "z": z.id} for k in hit.nonzero()[0]]

    lanes, access = [], []
    for (a, b), nm, kind in zip(g.edges.tolist(), g.nm.tolist(), g.edge_kind, strict=True):
        if kind == "lane":
            a, b = min(a, b), max(a, b)
            lanes.append({"a": g.ids[a], "b": g.ids[b], "nm": nm})
        else:
            port, wp = (a, b) if g.kind[a] == "port" else (b, a)
            access.append({"p": g.ids[port], "w": g.ids[wp], "nm": nm})
    zone_ids = {z.id for z in zones.values()}
    applies = [
        {"r": r.id, "z": zid}
        for r in load_regulations(seed_dir)
        for zid in r.applies_to
        if zid in zone_ids
    ]
    return {
        "reg_zones": zone_rows["RegulatoryZone"],
        "weather_zones": zone_rows["WeatherZone"],
        "waypoints": [
            {"id": g.ids[i], "lat": float(g.lat[i]), "lon": float(g.lon[i])} for i in grid
        ],
        "lanes": lanes,
        "access": access,
        "in_zone": in_zone,
        "applies": applies,
        "keys": {
            "RegulatoryZone": [r["id"] for r in zone_rows["RegulatoryZone"]],
            "WeatherZone": [r["id"] for r in zone_rows["WeatherZone"]],
            "Waypoint": [g.ids[i] for i in grid],
        },
    }


def _run(tx: ManagedTransaction, query: str, rows: list[dict]) -> None:
    for k in range(0, len(rows), BATCH):
        tx.run(query, rows=rows[k : k + BATCH])


def write_geo(tx: ManagedTransaction, d: dict) -> None:
    """Write zones, waypoints and their relationships; Source, Port and Regulation must exist."""
    _run(
        tx,
        "UNWIND $rows AS r MERGE (z:RegulatoryZone {id: r.id}) "
        "SET z.type = r.type, z.name = r.name, z.wkt = r.wkt, z.area_nm2 = r.area_nm2, "
        "    z.seeded = true "
        "WITH z, r UNWIND r.sources AS sid MATCH (s:Source {id: sid}) "
        "MERGE (z)-[:SOURCED_FROM]->(s)",
        d["reg_zones"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MERGE (z:WeatherZone {id: r.id}) "
        "SET z.name = r.name, z.wkt = r.wkt, z.seeded = true "
        "WITH z, r UNWIND r.sources AS sid MATCH (s:Source {id: sid}) "
        "MERGE (z)-[:SOURCED_FROM]->(s)",
        d["weather_zones"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MATCH (g:Regulation {id: r.r}), (z:RegulatoryZone {id: r.z}) "
        "MERGE (g)-[:APPLIES_TO]->(z)",
        d["applies"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MERGE (w:Waypoint {id: r.id}) "
        "SET w.location = point({latitude: r.lat, longitude: r.lon}), w.seeded = true",
        d["waypoints"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MATCH (a:Waypoint {id: r.a}), (b:Waypoint {id: r.b}) "
        "MERGE (a)-[l:SEA_LANE]->(b) SET l.nm = r.nm",
        d["lanes"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MATCH (p:Port {id: r.p}), (w:Waypoint {id: r.w}) "
        "MERGE (p)-[x:ACCESS]->(w) SET x.nm = r.nm",
        d["access"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MATCH (w:Waypoint {id: r.w}) "
        "MATCH (z) WHERE (z:RegulatoryZone OR z:WeatherZone) AND z.id = r.z "
        "MERGE (w)-[:IN_ZONE]->(z)",
        d["in_zone"],
    )
