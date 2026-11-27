"""Sea graph and zones of the seed: Waypoint, RegulatoryZone, WeatherZone nodes and their links."""

from pathlib import Path

import shapely
from neo4j import ManagedTransaction
from shapely.geometry import LineString

from cruise.data.fleet import load_itinerary
from cruise.data.geo import line_nm, to_local_nm
from cruise.data.regulations import load_regulations
from cruise.data.sea_graph import load_sea_graph, route_geometry
from cruise.data.seed_files import load_parameters
from cruise.data.zones import Zone, load_land, regulatory_zones, weather_zones
from cruise.weather.snapshot import WeatherSnapshot, load_scenarios
from cruise.weather.summaries import zone_conditions

BATCH = 5000
SIMPLIFY_DEG = 0.01
WKT_DECIMALS = 5
ALL_SEA_ZONE = "MED"  # contains every node, so no IN_ZONE edge is stored for it
MIN_CROSSING_NM = 0.05  # shorter overlaps are rounding noise, no CROSSES edge
CRUISE_TAIL_H = 24  # the weather window runs to the last departure plus this (also the
# window end of the last leg, whose arrival time is not published)
NOGO_ZONE = "IT_MPA"  # published legs are routed around it (ships > 500 GT banned inside)
REPLAY_SOURCES = ("OPEN_METEO_MARINE", "OPEN_METEO_ARCHIVE")
SYNTHETIC_SOURCES = ("ASSUMPTION",)


def _nan_to_none(v: float) -> float | None:
    return None if v != v else float(v)


def _scenario_rows(
    snaps: dict[str, WeatherSnapshot],
    wzones: dict[str, Zone],
    hours: tuple[float, float],
    params: dict,
) -> list[dict]:
    """One row per frozen scenario with its per-weather-zone conditions over the cruise."""
    rows = []
    for sid, snap in snaps.items():
        m = snap.manifest
        cond = zone_conditions(snap, wzones, hours, params)
        rows.append(
            {
                "id": sid,
                "kind": snap.kind,
                "window_start": m["window_start"],
                "window_end": m["window_end"],
                "replay_t0": m["replay_t0"],
                "fields_sha256": m["fields_sha256"],
                "sources": list(REPLAY_SOURCES if snap.kind == "replay" else SYNTHETIC_SOURCES),
                "conditions": [_condition(r) for r in cond.itertuples(index=False)],
            }
        )
    return rows


def _condition(r) -> dict:
    """One zone_conditions row as Cypher parameters (NaN as null)."""
    return {
        "z": r.zone_id,
        "hs_max": _nan_to_none(r.hs_max),
        "wind_max": _nan_to_none(r.wind_max),
        "gust_max": _nan_to_none(r.gust_max),
        "hours": int(r.hours_hs_above_comf),
        "level": r.alert_level,
    }


def _exposure(
    snaps: dict[str, WeatherSnapshot],
    crossed: dict[str, Zone],
    window: tuple[float, float],
    params: dict,
) -> list[dict]:
    """Worst weather of each crossed weather zone during the leg window, per scenario."""
    if not crossed:
        return []
    return [
        {**_condition(r), "sid": sid, "w0": float(window[0]), "w1": float(window[1])}
        for sid, snap in snaps.items()
        for r in zone_conditions(snap, crossed, window, params).itertuples(index=False)
    ]


def zone_crossings(line: LineString, zones: dict[str, Zone]) -> list[dict]:
    """nm of `line` inside each zone, for zones crossed over more than MIN_CROSSING_NM.

    Weather zones are disjoint boxes that share edges: a stretch lying on a shared edge is
    counted once, in the weather zone listed first, so a leg's weather-zone lengths never add
    up to more than the leg. Regulatory zones overlap by design and are measured whole.
    """
    out = []
    counted = None  # weather-zone stretches already attributed
    for z in zones.values():
        piece = line.intersection(z.geometry)
        if z.kind == "WeatherZone":
            if counted is not None:
                piece = piece.difference(counted)
            counted = piece if counted is None else counted.union(piece)
        nm = line_nm(piece)
        if nm > MIN_CROSSING_NM:
            out.append({"z": z.id, "nm": round(nm, 1)})
    return out


def _leg_rows(
    seed_dir: Path,
    g,
    zones: dict[str, Zone],
    snaps: dict[str, WeatherSnapshot],
    params: dict,
) -> list[dict]:
    """Geometry, sea length, zone crossings and weather exposure of each published leg (by seq).

    Legs are the shortest sea routes that avoid the NOGO_ZONE lanes when that zone exists.
    The exposure window of leg k is [dep_h of call k-1, arr_h of call k]; the last arrival is
    not published, so that leg's window ends CRUISE_TAIL_H after its departure.
    """
    calls = load_itinerary(seed_dir)
    avoid = zones.get(NOGO_ZONE)
    rows = []
    for k in range(1, len(calls)):
        dep, arr = calls[k - 1], calls[k]
        sea_nm, line = route_geometry(g, dep.port_id, arr.port_id, avoid=avoid)
        crosses = zone_crossings(line, zones)
        crossed = {c["z"]: zones[c["z"]] for c in crosses if zones[c["z"]].kind == "WeatherZone"}
        w0 = dep.dep_h
        w1 = arr.arr_h if arr.arr_h is not None else (None if w0 is None else w0 + CRUISE_TAIL_H)
        rows.append(
            {
                "seq": k,
                "wkt": shapely.to_wkt(line, rounding_precision=WKT_DECIMALS),
                "sea_nm": float(sea_nm),
                "crosses": crosses,
                "exposure": [] if w0 is None else _exposure(snaps, crossed, (w0, w1), params),
            }
        )
    return rows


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
    calls = load_itinerary(seed_dir)
    hours = (0, max(c.dep_h for c in calls if c.dep_h is not None) + CRUISE_TAIL_H)
    wzones = {z.id: z for z in zones.values() if z.kind == "WeatherZone"}
    params = load_parameters(seed_dir)
    snaps = load_scenarios()
    scenarios = _scenario_rows(snaps, wzones, hours, params)
    return {
        "scenarios": scenarios,
        "legs_geo": _leg_rows(seed_dir, g, zones, snaps, params),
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
            "Scenario": [r["id"] for r in scenarios],
        },
    }


def _run(tx: ManagedTransaction, query: str, rows: list[dict], **params) -> None:
    for k in range(0, len(rows), BATCH):
        tx.run(query, rows=rows[k : k + BATCH], **params)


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
    _run(
        tx,
        "UNWIND $rows AS r MERGE (s:Scenario {id: r.id}) "
        "SET s.kind = r.kind, s.window_start = r.window_start, s.window_end = r.window_end, "
        "    s.replay_t0 = r.replay_t0, s.fields_sha256 = r.fields_sha256, s.seeded = true "
        "WITH s, r UNWIND r.sources AS sid MATCH (x:Source {id: sid}) "
        "MERGE (s)-[:SOURCED_FROM]->(x)",
        d["scenarios"],
    )
    _run(
        tx,
        "UNWIND $rows AS r MATCH (s:Scenario {id: r.id}) UNWIND r.conditions AS c "
        "MATCH (z:WeatherZone {id: c.z}) "
        "MERGE (s)-[k:CONDITIONS]->(z) "
        "SET k.hs_max = c.hs_max, k.wind_max = c.wind_max, k.gust_max = c.gust_max, "
        "    k.hours_hs_above_comf = c.hours, k.alert_level = c.level",
        d["scenarios"],
    )


def write_leg_geo(tx: ManagedTransaction, d: dict, route_id: str) -> None:
    """Set geometry and sea_nm on the published legs, link them to the zones they cross
    (CROSSES) and to the weather they meet there in each scenario (EXPOSURE).

    Call right after the legs are created: CROSSES and EXPOSURE disappear with the legs
    (DETACH DELETE).
    """
    _run(
        tx,
        "UNWIND $rows AS r MATCH (:Route {id: $rid})-[:HAS_LEG]->(l:Leg {seq: r.seq}) "
        "SET l.geometry = r.wkt, l.sea_nm = r.sea_nm "
        "WITH l, r UNWIND r.crosses AS c "
        "MATCH (z) WHERE (z:RegulatoryZone OR z:WeatherZone) AND z.id = c.z "
        "MERGE (l)-[x:CROSSES]->(z) SET x.nm_inside = c.nm",
        d["legs_geo"],
        rid=route_id,
    )
    _run(
        tx,
        "UNWIND $rows AS r MATCH (:Route {id: $rid})-[:HAS_LEG]->(l:Leg {seq: r.seq}) "
        "UNWIND r.exposure AS e MATCH (z:WeatherZone {id: e.z}) "
        "MERGE (l)-[x:EXPOSURE {scenario_id: e.sid}]->(z) "
        "SET x.hs_max = e.hs_max, x.wind_max = e.wind_max, x.gust_max = e.gust_max, "
        "    x.hours_hs_above_comf = e.hours, x.alert_level = e.level, "
        "    x.window_start_h = e.w0, x.window_end_h = e.w1",
        d["legs_geo"],
        rid=route_id,
    )
