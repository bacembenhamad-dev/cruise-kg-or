# cruise-kg-or — P3 Sea graph, weather snapshots and zones Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A licence-clean sea graph of the Western Mediterranean, frozen and checksummed weather snapshots (a July 2025 replay, the Mistral of March 2025 and a synthetic calm), regulatory and weather zones in the knowledge graph, and the queries Q3 (zones crossed by a route, with alerts) and Q4 (sea-graph export for M1).

**Architecture:** A regular 0.2° grid with 16-neighbour lanes is cut by the Natural Earth land mask; ports are linked to nearby sea nodes. Zones are derived at load time from sourced definitions in `seed/geo/` (PSSA vertices from MEPC.380(80), a 3 nm buffer of French land, Italian MPAs from OpenStreetMap plus 2 nm, named analysis boxes for weather). Open-Meteo is called only by a fetch CLI; scenarios are frozen as `fields.npz` + `manifest.yaml` (sha256) under `scenarios/weather/<id>/` and are the only weather the rest of the code reads. Eurostat SeaRoute/MARNET is not used: its network data derive from an ORNL layer whose licence could not be verified (spec §2.4 fallback: grid + waypoints). The hand-written Moore-Dijkstra moves forward from P4 so that sea distances and published-leg geometries exist now; P4 adds weather costs and pruning.

**Tech Stack:** Python 3.12 in Docker, shapely ≥ 2.0, numpy, pandas, PyYAML, urllib (no `requests`), plotly ≥ 5.24 (map), pyshp ≥ 2.3 (dev group, build script only), Neo4j 5 Community, pytest, ruff; NetworkX in tests only.

**Spec:** `docs/superpowers/specs/2026-11-27-cruise-dss-design.md` — §2.1 (zones), §2.4 (weather sources, reproducibility, Mistral), §4 M1 (graph ingredients), §5 (KG labels and relations, Q3, Q4), §8 (no simulated value shown as observed), §9 E0/E3, §11 P3. Existing code: P0–P2 on `main` (`cruise.data.*`, `cruise.models.floyd`, `cruise.kg.*`).

## Global Constraints

- All Python runs in Docker through `make`; never `uv run` on the host. Unit tests never touch the network.
- Domain bbox (lon_min, lat_min, lon_max, lat_max) = `(-0.5, 35.0, 16.5, 44.6)`; sea grid `res_deg = 0.2`; port links within `port_link_nm = 15`; a port link may cross land only within `port_clearance_nm = 1.5` of the port point.
- Tests share `BBOX = tuple(load_config()["sea_graph"]["bbox"])` and `LEGS = [("MRS", "BCN"), ("BCN", "LGO"), ("LGO", "PMO"), ("PMO", "NAP"), ("NAP", "LIV"), ("LIV", "MRS")]`, defined once in `tests/conftest.py`.
- Distances in nm by `haversine_nm` (R = 3440.065); buffers in a local equirectangular projection `x = lon·cos(43°)·60, y = lat·60` (nm).
- Weather: Marine API `https://marine-api.open-meteo.com/v1/marine`, `models=meteofrance_wave`, `cell_selection=sea`, hourly `wave_height,wave_direction,wave_period,swell_wave_height`; Archive API `https://archive-api.open-meteo.com/v1/archive`, `models=ecmwf_ifs`, `wind_speed_unit=kn`, hourly `wind_speed_10m,wind_direction_10m,wind_gusts_10m`; always `timezone=GMT`; batches of 100 points; weather lattice 0.5° over sea points of the bbox.
- Open-Meteo free tier (non-commercial, ≤ 10,000 calls/day); every snapshot manifest carries "Weather data by Open-Meteo.com (CC BY 4.0)" + https://open-meteo.com/en/licence + model names. Natural Earth is public domain. `seed/geo/it_mpa_osm.geojson` is ODbL (© OpenStreetMap contributors), stated in `sources.csv`.
- Weather zones are **project analysis boxes**, not official areas: `source_id = ASSUMPTION`, and the dashboard must say so later.
- Every new source row goes in `seed/sources.csv`; every seed-owned node gets `seeded = true` (P2 rule: only flagged nodes are pruned).
- **Downloads need Bacem's go-ahead before the first run**: Natural Earth zips from naciscdn.org (≈ 8.5 MB), one Overpass query to overpass-api.de (OSM, Task 8), Open-Meteo JSON (≈ 16 GET requests per scenario pair). Raw downloads go to `data/cache/` (git-ignored); only derived, clipped files are committed.
- New dependencies get one line each in `d:/mainy/claude/knowledge/stack-decisions.md`: shapely, plotly, pyshp.
- Commits: conventional prefix, no AI attribution lines. Run `make check-clean` before declaring the plan done.

## Review Focus

1. **Open-Meteo returns nulls, an error object, or a cell other than the one asked** → NaN is kept (never 0), an `{"error": true}` payload raises `OpenMeteoError` with its `reason`, and returned coordinates are stored in the snapshot (Task 4).
2. **A frozen snapshot edited or corrupted after freezing** → `load_snapshot` raises `SnapshotError` on sha256 mismatch (Task 4).
3. **Weather asked for a cruise hour outside the frozen window** → `SnapshotError`, never clamped to the first/last hour (Task 4).
4. **A port whose reference point lies on the land mask, or with no sea node in reach** → links within the clearance, or the build fails naming the port (Task 2).
5. **A no-go area (MPA + 2 nm) that cuts an itinerary port off** → the reachability check fails loudly (Task 8).

---

### Task 1: Land mask, geometry helpers and sourced zone definitions

**Files:**
- Create: `src/cruise/data/build_geo.py` (CLI `python -m cruise.data.build_geo`), `src/cruise/data/zones.py`, `seed/geo/land_wmed.geojson`, `seed/geo/france_wmed.geojson` (both generated by the CLI), `seed/geo/pssa_nwmed_mepc380.csv`, `seed/geo/weather_zones.csv`, `tests/unit/test_zones.py`, `tests/unit/test_geo_helpers.py`
- Modify: `src/cruise/data/geo.py`, `pyproject.toml` (shapely runtime, pyshp dev), `conf/config.yaml`, `seed/sources.csv`, `.gitattributes` (`*.npz binary`, `*.geojson text eol=lf`), stack-decisions

**Interfaces:**
- Consumes: `haversine_nm` (P1), `require_known_sources`, `SeedError`, `read_seed_csv` (P1).
- Produces: in `geo.py`: `to_local_nm(geom) -> BaseGeometry`, `from_local_nm(geom) -> BaseGeometry`, `buffer_nm(geom, nm: float) -> BaseGeometry`, `line_nm(geom) -> float` (haversine summed along every (Multi)LineString part). In `zones.py`: `Zone` (frozen dataclass: `id: str, kind: str` ∈ {"RegulatoryZone","WeatherZone"}`, type: str, name: str, geometry: BaseGeometry, source_ids: tuple[str, ...]`); `load_land(seed_dir: Path = SEED_DIR) -> BaseGeometry`; `dms_to_deg(d: float, m: float, s: float) -> float`; `regulatory_zones(seed_dir: Path, land: BaseGeometry, bbox: tuple[float, float, float, float]) -> dict[str, Zone]` with ids `MED` (type ECA), `NWMED_PSSA` (PSSA), `FR_3NM` (OPENLOOP_BAN), and `IT_MPA` (MPA_NOGO, only if `seed/geo/it_mpa_osm.geojson` exists — Task 8); `weather_zones(seed_dir: Path, land: BaseGeometry) -> dict[str, Zone]`. Config `sea_graph: {bbox: [-0.5, 35.0, 16.5, 44.6], res_deg: 0.2, port_link_nm: 15, port_clearance_nm: 1.5}`.

- [ ] **Step 1: Seed files.**
  `pssa_nwmed_mepc380.csv` columns `pt,lat_deg,lat_min,lat_sec,lon_deg,lon_min,lon_sec,source_id,status` with MEPC.380(80) Annex 1 (WGS84, all `IMO_MEPC380`, status `verified`; add to the IMO_MEPC380 title that A–H were read from the rendered PDF page because the text layer is incomplete):
  `A 38 39 59.379 0 6 0.000` · `B 38 39 59.379 0 47 59.476` · `C 38 50 3.331 1 0 0.398` · `D 39 19 1.812 1 0 25.212` · `E 39 28 42.075 1 40 2.495` · `F 39 51 21.986 2 16 9.853` · `G 40 34 13.067 4 4 31.926` · `H 40 58 0 8 12 0` · `I 41 9 10.8 9 31 10.8` · `J 42 21 14.4 11 31 0`.
  `weather_zones.csv` columns `id,name,lon_min,lat_min,lon_max,lat_max,source_id` (all `ASSUMPTION`, disjoint boxes, gaps allowed): `LION Golfe du Lion 3.0 41.8 6.5 43.7` · `LIGURE Mer Ligure 6.5 42.9 10.4 44.6` · `BALEARES Mer des Baléares -0.5 38.5 3.0 42.5` · `SARDAIGNE_O Mer de Sardaigne 3.0 37.5 8.4 41.8` · `CANAL_SARDAIGNE Canal de Sardaigne 8.4 36.6 11.5 38.9` · `TYRRH_N Tyrrhénienne nord 9.5 40.6 14.8 42.9` · `TYRRH_S Tyrrhénienne sud 11.5 37.9 16.5 40.6` · `SICILE Canal de Sicile 11.5 35.0 16.5 37.9`.
  Sources to add: `NATURAL_EARTH` (Natural Earth 1:10m land, minor islands, admin-0 countries v5.1.1, https://www.naturalearthdata.com/about/terms-of-use/, public domain), `OPEN_METEO_MARINE` (https://open-meteo.com/en/docs/marine-weather-api, CC BY 4.0), `OPEN_METEO_ARCHIVE` (https://open-meteo.com/en/docs/historical-weather-api, CC BY 4.0), `OSM_IT_MPA` (OpenStreetMap via Overpass, https://www.openstreetmap.org/copyright, ODbL 1.0).
- [ ] **Step 2: `build_geo.py`** — downloads (with Bacem's yes) `https://naciscdn.org/naturalearth/10m/physical/ne_10m_land.zip`, `.../physical/ne_10m_minor_islands.zip`, `.../cultural/ne_10m_admin_0_countries.zip` into `data/cache/raw/`, reads them with pyshp, clips to the bbox, writes `land_wmed.geojson` (land ∪ minor islands) and `france_wmed.geojson` (feature with `ADM0_A3 == "FRA"`), 6-decimal coordinates. Pure functions `clip_to_bbox(geom, bbox)` and `geometry_from_shapes(shapes)` are unit-tested; the download is not.
- [ ] **Step 3: Write the failing tests**

```python
@pytest.mark.unit
def test_dms_to_deg():
    assert dms_to_deg(38, 39, 59.379) == pytest.approx(38.666494, abs=1e-6)

@pytest.mark.unit
def test_buffer_nm_is_isotropic():  # 3 nm east and 3 nm north of a point
    b = buffer_nm(Point(5.0, 43.0), 3.0)
    assert b.contains(Point(5.0 + 2.9 / (60 * cos(radians(43))), 43.0))
    assert b.contains(Point(5.0, 43.0 + 2.9 / 60)) and not b.contains(Point(5.0, 43.0 + 3.1 / 60))

@pytest.mark.unit
def test_line_nm_matches_haversine():
    assert line_nm(LineString([(5.3547, 43.3194), (2.1833, 41.3667)])) == pytest.approx(
        haversine_nm(43.3194, 5.3547, 41.3667, 2.1833))

@pytest.mark.unit
def test_pssa_polygon(zones):
    pssa = zones["NWMED_PSSA"].geometry
    assert pssa.contains(Point(4.0, 42.5)) and pssa.contains(Point(9.0, 43.6))
    assert not pssa.contains(Point(5.0, 39.0)) and not pssa.contains(Point(2.7, 39.3))

@pytest.mark.unit
def test_french_3nm_band(zones):
    fr = to_local_nm(zones["FR_3NM"].geometry)
    assert fr.distance(to_local_nm(Point(5.3547, 43.3194))) < 0.5   # Marseille
    assert fr.distance(to_local_nm(Point(8.7519, 41.9278))) < 0.5   # Ajaccio
    assert not zones["FR_3NM"].geometry.contains(Point(5.0, 42.5))

@pytest.mark.unit
def test_zones_exclude_land(zones, land):
    assert zones["NWMED_PSSA"].geometry.intersection(land).area < 1e-9

@pytest.mark.unit
def test_weather_zones_are_disjoint(wzones):
    ids = list(wzones)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            assert wzones[a].geometry.intersection(wzones[b].geometry).area < 1e-9
    assert wzones["LION"].geometry.contains(Point(4.63, 42.04))
```
  (module fixtures `land = load_land()`, `zones = regulatory_zones(Path("seed"), land, BBOX)`, `wzones = weather_zones(Path("seed"), land)`.)
- [ ] **Step 4: Run** `make test` → FAIL (module missing). Then run `python -m cruise.data.build_geo` via `make shell` (needs the download go-ahead) and commit the two GeoJSON files.
- [ ] **Step 5: Implement** — PSSA ring = A…J, `(J.lon, lat_max)`, `(lon_min, lat_max)`, `(lon_min, A.lat)`, back to A, minus land (the H→I straight segment stands in for the Sardinian coast; note it in `docs/data-quality.md`). `MED` = bbox box minus land. No `BONIFACIO_STRAIT` zone: MEPC.204(62) coordinates were not obtained, so `BONIFACIO_BONIFREP` keeps no APPLIES_TO edge (off-itinerary; note it). `FR_3NM` = `buffer_nm(france, 3) − land` (it spills ≤ 3 nm into Spanish/Italian waters at the borders — note it). Use `shapely.prepared`/`contains_xy` where vectorised.
- [ ] **Step 6: Run** `make test` → PASS, `make lint` clean. **Commit** `feat: land mask, PSSA/FR 3 nm/weather zones from sourced definitions`.

---

### Task 2: Sea grid graph

**Files:**
- Create: `src/cruise/data/sea_graph.py`, `tests/unit/test_sea_graph.py`

**Interfaces:**
- Consumes: `load_land`, `load_ports` (P1), config `sea_graph`.
- Produces: `SeaGraph` (frozen dataclass: `ids: list[str]`, `lat: np.ndarray`, `lon: np.ndarray`, `kind: np.ndarray` ("grid"|"port"), `edges: np.ndarray` (m, 2) int, `nm: np.ndarray` (m,), `edge_kind: np.ndarray` ("lane"|"access")`, `index: dict[str, int]`) with `adjacency() -> list[list[tuple[int, float]]]` (undirected); `build_sea_graph(land, ports: pd.DataFrame, bbox, res_deg: float, port_link_nm: float, port_clearance_nm: float) -> SeaGraph`; `load_sea_graph(seed_dir: Path = SEED_DIR, cfg: dict | None = None, cache_dir: Path = Path("data/cache")) -> SeaGraph` (cached as `sea_graph_<sha256 of land file + ports.csv + cfg section>.npz`).

- [ ] **Step 1: Write the failing tests**

```python
ISLAND = box(1.35, 1.35, 1.65, 1.65)
STRIP = box(0.0, 0.29, 2.0, 0.31)          # thin land between grid rows 0.2 and 0.4

@pytest.mark.unit
def test_nodes_on_land_are_dropped():
    g = build_sea_graph(ISLAND, _ports([]), (0, 0, 3, 3), 0.1, 15, 1.5)
    assert not any(ISLAND.contains(Point(x, y)) for x, y in zip(g.lon, g.lat))

@pytest.mark.unit
def test_lane_crossing_thin_land_is_dropped():
    g = build_sea_graph(STRIP, _ports([]), (0, 0, 2, 1), 0.2, 15, 1.5)
    segs = [LineString([(g.lon[a], g.lat[a]), (g.lon[b], g.lat[b])]) for a, b in g.edges]
    assert not any(s.intersects(STRIP) for s in segs)

@pytest.mark.unit
def test_port_on_land_links_within_clearance():
    land = box(0.0, 0.0, 1.0, 3.0)                       # port sits 0.5 nm inside the coast
    g = build_sea_graph(land, _ports([("P", 1.5, 1.0 - 0.5 / 60)]), (0, 0, 3, 3), 0.1, 15, 1.5)
    assert (g.edge_kind[np.any(g.edges == g.index["P"], axis=1)] == "access").sum() >= 1

@pytest.mark.unit
def test_unreachable_port_names_itself():
    with pytest.raises(SeedError, match="INLAND"):
        build_sea_graph(box(0, 0, 3, 3), _ports([("INLAND", 1.5, 1.5)]), (0, 0, 4, 4), 0.1, 15, 1.5)

@pytest.mark.unit
def test_real_graph(real):
    assert 1500 <= (real.kind == "grid").sum() <= 4000
    assert {"MRS", "BCN", "LGO", "PMO", "NAP", "LIV"} <= set(real.ids)
    a, b = real.edges[0]
    assert real.nm[0] == pytest.approx(haversine_nm(real.lat[a], real.lon[a], real.lat[b], real.lon[b]))
    g = nx.Graph(); g.add_edges_from(map(tuple, real.edges))
    assert nx.has_path(g, real.index["MRS"], real.index["LGO"])
```
  (`_ports(rows)` builds a DataFrame with `id, lat, lon`; `real` = module fixture `load_sea_graph()`; the `_ports` helper takes `(id, lat, lon)` tuples.)
- [ ] **Step 2: Run** `make test` → FAIL.
- [ ] **Step 3: Implement.** Grid node `W{j}_{i}` at `(lon_min + i·res, lat_min + j·res)`, kept if not in land. Lane offsets (half set, undirected): `(0,1) (1,0) (1,1) (1,-1) (1,2) (2,1) (1,-2) (2,-1)`; a lane is kept if both ends are sea and the segment does not intersect land (vectorised `shapely.intersects` on a prepared geometry). Each port connects to its ≤ 8 nearest grid nodes within `port_link_nm` whose segment does not intersect `land − buffer_nm(port, port_clearance_nm)`; none → `SeedError("port <id>: no sea node within 15 nm")`. Edge nm = `haversine_nm`.
- [ ] **Step 4: Run** → PASS, lint clean. **Commit** `feat: 0.2° sea grid with 16-neighbour lanes and port access links`.

---

### Task 3: Moore-Dijkstra (course Ch7) and sea distances vs Pub. 151 (E0)

**Files:**
- Create: `src/cruise/models/dijkstra.py`, `src/cruise/validation/__init__.py`, `src/cruise/validation/sea_distances.py`, `tests/unit/test_dijkstra.py`, `tests/unit/test_sea_distances.py`
- Modify: `src/cruise/data/sea_graph.py` (add `route_geometry`), `docs/data-quality.md`

**Interfaces:**
- Consumes: `SeaGraph.adjacency()`, `load_distance_matrix` (P1).
- Produces: `NoRoute(ValueError)`; `moore_dijkstra(adj: list[list[tuple[int, float]]], source: int, target: int | None = None) -> tuple[np.ndarray, np.ndarray]` (π with `inf` when unreached, predecessor with `-1`; stops once `target` is settled; `ValueError` on a negative weight); `shortest_path(adj, source: int, target: int) -> tuple[float, list[int]]` (raises `NoRoute`); `route_geometry(graph: SeaGraph, a: str, b: str) -> tuple[float, LineString]`; `sea_vs_pub151(graph: SeaGraph, dm: DistanceMatrix) -> pd.DataFrame` (`a, b, pub151_nm, sea_nm, ratio` for every published pair).

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_dijkstra_matches_networkx_on_random_graphs():
    rng = np.random.default_rng(1)
    for _ in range(50):
        n = int(rng.integers(3, 30))
        edges = [(i, j, float(rng.uniform(1, 50))) for i in range(n) for j in range(n)
                 if i != j and rng.random() < 0.3]
        adj = [[] for _ in range(n)]
        for i, j, w in edges: adj[i].append((j, w))
        pi, _ = moore_dijkstra(adj, 0)
        g = nx.DiGraph(); g.add_nodes_from(range(n)); g.add_weighted_edges_from(edges)
        ref = nx.single_source_dijkstra_path_length(g, 0)
        assert all(pi[v] == pytest.approx(ref.get(v, np.inf)) for v in range(n))

@pytest.mark.unit
def test_path_weights_sum_to_pi():
    adj = [[(1, 1.0), (2, 5.0)], [(2, 1.0)], []]
    d, path = shortest_path(adj, 0, 2)
    assert (d, path) == (2.0, [0, 1, 2])

@pytest.mark.unit
def test_no_route_and_negative_weight():
    with pytest.raises(NoRoute): shortest_path([[], []], 0, 1)
    with pytest.raises(ValueError): moore_dijkstra([[(1, -1.0)], []], 0)

@pytest.mark.unit
def test_itinerary_legs_within_8_percent_of_pub151():   # spec §4 M1 / §9 E0
    df = sea_vs_pub151(load_sea_graph(), load_distance_matrix()).set_index(["a", "b"])
    for a, b in LEGS:
        r = df.loc[(a, b), "ratio"] if (a, b) in df.index else df.loc[(b, a), "ratio"]
        assert 0.92 <= r <= 1.08, (a, b, r)
```
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** Moore-Dijkstra with the course's π notation and a binary heap (`heapq`, lazy deletion). **Step 4: Run** → PASS.
- [ ] **Step 5: Record E0** — in `make shell`, print `sea_vs_pub151` summary (median, min, max ratio, pairs outside ±8 %) into `docs/data-quality.md`. A leg outside ±8 % is a test failure: lower `res_deg` to 0.1 (ruling) before anything else.
- [ ] **Step 6: Commit** `feat: hand-written Moore-Dijkstra and sea distances vs Pub. 151 (E0)`.

---

### Task 4: Open-Meteo client and frozen snapshot format (offline)

**Files:**
- Create: `src/cruise/weather/__init__.py`, `src/cruise/weather/openmeteo.py`, `src/cruise/weather/snapshot.py`, `tests/fixtures/openmeteo_marine_2pts.json`, `tests/fixtures/openmeteo_error.json`, `tests/unit/test_openmeteo.py`, `tests/unit/test_snapshot.py`

**Interfaces:**
- Consumes: `load_land`, config `weather` (added here).
- Produces: `OpenMeteoError(RuntimeError)`; `request_url(base: str, lats: Sequence[float], lons: Sequence[float], start: str, end: str, model: str, variables: Sequence[str], extra: dict[str, str] | None = None) -> str`; `parse_response(payload: list | dict, variables: Sequence[str]) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray, np.ndarray]` (times as `datetime64[h]` UTC, fields `(t, p)` float32 with NaN for null, returned lat, returned lon); `fetch_json(url: str, timeout_s: float = 60, retries: int = 3) -> list | dict` (urllib, User-Agent `cruise-kg-or/0.1`). `SnapshotError(RuntimeError)`; `WeatherSnapshot` (frozen dataclass: `scenario_id: str, kind: str` ("replay"|"synthetic")`, times: np.ndarray, lat: np.ndarray, lon: np.ndarray, fields: dict[str, np.ndarray], replay_t0: np.datetime64, manifest: dict`); `weather_lattice(land, bbox, step_deg: float = 0.5) -> tuple[np.ndarray, np.ndarray]`; `write_snapshot(snap: WeatherSnapshot, out_dir: Path) -> Path`; `load_snapshot(out_dir: Path) -> WeatherSnapshot`; `index_at(snap: WeatherSnapshot, hour_from_t0: float) -> int`; `synthetic_calm(lat, lon, t0: np.datetime64, hours: int) -> WeatherSnapshot`.
  Config: `weather: {lattice_deg: 0.5, batch_points: 100, marine: {url, model: meteofrance_wave, variables: [...], extra: {cell_selection: sea}}, wind: {url, model: ecmwf_ifs, variables: [...], extra: {wind_speed_unit: kn}}, scenarios: {...}}` (scenarios in Task 5).

- [ ] **Step 1: Fixtures** — `openmeteo_marine_2pts.json`: a JSON **list** of 2 objects shaped as the live API (keys `latitude, longitude, generationtime_ms, utc_offset_seconds, timezone, timezone_abbreviation, elevation, hourly_units, hourly`), 4 hourly times from `2025-03-29T00:00`, with one `null` in point 2's `wave_height`; returned latitude `42.0417` for a requested `42.04`. `openmeteo_error.json`: `{"reason": "Invalid value: ...", "error": true}`.
- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.unit
def test_url_pins_model_and_utc():
    url = request_url(MARINE, [42.04], [4.63], "2025-03-29", "2025-04-05", "meteofrance_wave",
                      ["wave_height"], {"cell_selection": "sea"})
    q = parse_qs(urlparse(url).query)
    assert q["models"] == ["meteofrance_wave"] and q["timezone"] == ["GMT"]
    assert q["start_date"] == ["2025-03-29"] and q["cell_selection"] == ["sea"]

@pytest.mark.unit
def test_parse_keeps_null_as_nan_and_returned_coords():
    times, f, lat, lon = parse_response(_load("openmeteo_marine_2pts.json"), ["wave_height"])
    assert f["wave_height"].shape == (4, 2) and np.isnan(f["wave_height"][1, 1])
    assert lat[0] == pytest.approx(42.0417) and times[0] == np.datetime64("2025-03-29T00", "h")

@pytest.mark.unit
def test_error_payload_raises_with_reason():
    with pytest.raises(OpenMeteoError, match="Invalid value"):
        parse_response(_load("openmeteo_error.json"), ["wave_height"])

@pytest.mark.unit
def test_snapshot_round_trip_and_tamper(tmp_path):
    snap = synthetic_calm(np.array([42.0]), np.array([4.5]), np.datetime64("2025-03-29T12", "h"), 48)
    out = write_snapshot(snap, tmp_path / "calm")
    back = load_snapshot(out)
    assert back.times[0] == snap.times[0] and back.fields.keys() == snap.fields.keys()
    (out / "fields.npz").write_bytes((out / "fields.npz").read_bytes() + b"x")
    with pytest.raises(SnapshotError, match="sha256"):
        load_snapshot(out)

@pytest.mark.unit
def test_index_at_inside_and_outside_window():
    snap = synthetic_calm(np.array([42.0]), np.array([4.5]), np.datetime64("2025-03-29T12", "h"), 48)
    assert index_at(snap, 0) == 0 and index_at(snap, 47) == 47
    with pytest.raises(SnapshotError): index_at(snap, 48)
    with pytest.raises(SnapshotError): index_at(snap, -1)

@pytest.mark.unit
def test_lattice_is_sea_only():
    lat, lon = weather_lattice(load_land(), BBOX, 0.5)
    assert 250 <= len(lat) <= 550 and not any(load_land().contains(Point(x, y)) for x, y in zip(lon, lat))
```
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement.** `fields.npz` via `np.savez_compressed` (times as int64 hours since epoch, lat, lon, returned_lat, returned_lon, one array per variable); `manifest.yaml` holds `scenario_id, kind, window_start, window_end, replay_t0, lattice_deg, n_points, variables` (with units), `endpoints`, `models`, `retrieved_at`, `raw_sha256` (dict), `fields_sha256`, `attribution`. `index_at(h) = round((replay_t0 + h) − times[0])` in hours, error outside `[0, len(times))`. Synthetic calm: all fields 0.0, `kind = "synthetic"`, `times[0] = t0`.
- [ ] **Step 5: Run** → PASS, lint clean. **Commit** `feat: Open-Meteo client and checksummed weather snapshot format`.

---

### Task 5: Fetch and freeze the scenarios (network, once)

**Files:**
- Create: `src/cruise/weather/fetch.py` (CLI `python -m cruise.weather.fetch <scenario_id>`), `scenarios/weather/{jul_2025,mistral_2025_03,calm}/{fields.npz,manifest.yaml}` (generated), `tests/unit/test_scenarios.py`
- Modify: `conf/config.yaml`, `Makefile` (`weather: $(DEV) uv run python -m cruise.weather.fetch $(SCENARIO)`), `docs/data-quality.md`

**Interfaces:**
- Consumes: Task 4 API, `load_land`.
- Produces: `fetch_scenario(scenario_id: str, cfg: dict, seed_dir: Path = SEED_DIR, out_root: Path = Path("scenarios/weather"), raw_root: Path = Path("data/cache/weather")) -> Path`; `load_scenarios(root: Path = Path("scenarios/weather")) -> dict[str, WeatherSnapshot]` (in `snapshot.py`).
  Config `weather.scenarios`: `jul_2025: {kind: replay, start: "2025-07-20", end: "2025-07-27", replay_t0: "2025-07-20T17:00"}` (same calendar days as the 2026 cruise, T0 = Marseille 19:00 CEST); `mistral_2025_03: {kind: replay, start: "2025-03-29", end: "2025-04-05", replay_t0: "2025-03-29T12:00"}` (puts the Marseille → Barcelona leg on the 29 March evening peak); `calm: {kind: synthetic, replay_t0: "2026-07-20T17:00", hours: 192}`.

- [ ] **Step 1: Dry run (network, with Bacem's yes)** — one 2-point request on each API for 2025-03-29; check that the Archive API also answers with a top-level list (verified only for Marine). If not, `parse_response` gets a branch and a fixture — ruling.
- [ ] **Step 2: Implement `fetch_scenario`** — lattice from Task 4, batches of `batch_points`, both APIs, raw batches gzipped to `raw_root/<id>/` with sha256 in the manifest, 1 s pause between requests, then `write_snapshot`. `calm` writes `synthetic_calm` without network.
- [ ] **Step 3: Fetch** `make weather SCENARIO=jul_2025`, `SCENARIO=mistral_2025_03`, `SCENARIO=calm`; commit the three folders.
- [ ] **Step 4: Write the tests (they read the committed files)**

```python
@pytest.mark.unit
def test_scenarios_load_and_cover_the_cruise(scen):
    assert set(scen) == {"jul_2025", "mistral_2025_03", "calm"}
    for s in scen.values():
        index_at(s, 0); index_at(s, 168)       # T0 … one day after the last departure

@pytest.mark.unit
def test_mistral_is_a_storm_in_the_gulf_of_lion(scen, lion_points):
    s = scen["mistral_2025_03"]
    assert np.nanmax(s.fields["wave_height"][:, lion_points]) >= 5.0
    assert np.nanmax(s.fields["wind_gusts_10m"][:, lion_points]) >= 50.0

@pytest.mark.unit
def test_july_is_much_calmer_than_the_mistral(scen, lion_points):
    jul = np.nanmax(scen["jul_2025"].fields["wave_height"][:, lion_points])
    assert jul < 0.6 * np.nanmax(scen["mistral_2025_03"].fields["wave_height"][:, lion_points])

@pytest.mark.unit
def test_few_missing_values(scen):
    for s in scen.values():
        for v in s.fields.values():
            assert np.isnan(v).mean() < 0.05
```
  (`lion_points` = indices of snapshot points inside `weather_zones(...)["LION"]`.) Expected PASS on the frozen data; a failure is a data finding to rule on, never a reason to edit the frozen files.
- [ ] **Step 5: Record** per-scenario maxima (Hs, wind, gusts, where and when) in `docs/data-quality.md`, stating that `mistral_2025_03` is a **replay** of 29 Mar – 5 Apr 2025 fields on the cruise timeline, not observed cruise weather. **Commit** `feat: frozen July 2025, Mistral 2025 and calm weather scenarios`.

---

### Task 6: Sea graph and zones in the knowledge graph, Q4 export

**Files:**
- Create: `src/cruise/kg/seed_geo.py`, `tests/integration/test_seed_geo.py`
- Modify: `src/cruise/kg/seed.py`, `src/cruise/kg/queries.py`

**Interfaces:**
- Consumes: `load_sea_graph`, `regulatory_zones`, `weather_zones`, `load_land`, P2 `seed_graph` transaction.
- Produces: `collect_geo(seed_dir: Path, cfg: dict) -> dict` and `write_geo(tx, d: dict) -> None` called from `seed_graph` inside the same transaction; `seed_graph(driver, seed_dir, year, route_id, cfg: dict | None = None)` (loads `conf/config.yaml` when `None`). Graph: `RegulatoryZone {id, type, name, wkt, area_nm2, seeded}`, `WeatherZone {id, name, wkt, seeded}` (wkt simplified with tolerance 0.01°), both `SOURCED_FROM` their sources; `(Regulation)-[:APPLIES_TO]->(RegulatoryZone)` for zone ids in `applies_to`; `Waypoint {id, location: point, seeded}`; `(Waypoint)-[:SEA_LANE {nm}]->(Waypoint)` stored once (lower index → higher); `(Port)-[:ACCESS {nm}]->(Waypoint)`; `(Waypoint)-[:IN_ZONE]->(RegulatoryZone|WeatherZone)` for every zone except `MED` (every node is in it). `SEEDED_NODES` gains `RegulatoryZone`, `WeatherZone`, `Waypoint`; the refreshed relationship types gain `SEA_LANE|ACCESS|IN_ZONE`. `sea_graph_export(driver) -> tuple[pd.DataFrame, pd.DataFrame]`: nodes `id, lat, lon, kind ("grid"|"port"), zones: list[str]`; edges `a, b, nm, kind ("lane"|"access")`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.integration
def test_export_round_trips_the_python_graph(seeded):
    nodes, edges = sea_graph_export(seeded)
    g = load_sea_graph()
    assert set(nodes["id"]) == set(g.ids) and len(edges) == len(g.edges)

@pytest.mark.integration
def test_dijkstra_on_export_equals_python(seeded):
    nodes, edges = sea_graph_export(seeded)
    d_kg, _ = shortest_path(_adj(nodes, edges), *_ix(nodes, "MRS", "BCN"))
    g = load_sea_graph()
    d_py, _ = shortest_path(g.adjacency(), g.index["MRS"], g.index["BCN"])
    assert d_kg == pytest.approx(d_py)

@pytest.mark.integration
def test_waypoint_zones(seeded):
    nodes, _ = sea_graph_export(seeded)
    near = _nearest(nodes, 42.5, 4.0)
    assert {"NWMED_PSSA", "LION"} <= set(near["zones"])

@pytest.mark.integration
def test_pssa_regulation_applies_to_zone(seeded):
    rows, _, _ = seeded.execute_query(
        "MATCH (:Regulation {id:'NWMED_PSSA'})-[:APPLIES_TO]->(z:RegulatoryZone) RETURN z.id AS id")
    assert [r["id"] for r in rows] == ["NWMED_PSSA"]
```
  (test helpers: `_adj(nodes, edges)` builds an undirected adjacency list from the export, `_ix(nodes, a, b)` maps two ids to row indices, `_nearest(nodes, lat, lon)` returns the closest node row.)
  P2's `test_seed_is_idempotent` and `test_reseed_keeps_nodes_the_seed_does_not_own` must stay green with the new labels.
- [ ] **Step 2: Run** `make test-int` → FAIL. **Step 3: Implement** with one `UNWIND $rows` query per label/relationship (batches of 5,000 rows). **Step 4: Run** → PASS; `make seed` prints the new counts. **Commit** `feat: waypoints, sea lanes, regulatory and weather zones in the graph, Q4 export`.

---

### Task 7: Scenarios, published-leg geometry, CROSSES and Q3

**Files:**
- Create: `src/cruise/weather/summaries.py`, `tests/unit/test_summaries.py`, `tests/integration/test_zones_crossed.py`
- Modify: `src/cruise/kg/seed_geo.py`, `src/cruise/kg/seed.py`, `src/cruise/kg/queries.py`

**Interfaces:**
- Consumes: `load_scenarios`, `index_at`, `weather_zones`, `regulatory_zones`, `route_geometry`, `line_nm`, `load_parameters` (`h_safe_m = 5`, `h_comf_m = 2.5`, `w_safe_kn = 45`), `load_itinerary`.
- Produces: `zone_conditions(snap: WeatherSnapshot, zones: dict[str, Zone], hours: tuple[float, float], params: dict[str, Param]) -> pd.DataFrame` (`zone_id, hs_max, wind_max, gust_max, hours_hs_above_comf, alert_level`; `alert_level = "rouge"` if `hs_max ≥ h_safe_m` or `wind_max ≥ w_safe_kn`, `"orange"` if `hs_max ≥ h_comf_m`, else `"vert"`; hours = `(0, last itinerary departure + 24)`). Graph: `Scenario {id, kind, window_start, window_end, replay_t0, fields_sha256, seeded}` `SOURCED_FROM` `OPEN_METEO_MARINE` + `OPEN_METEO_ARCHIVE` (replays) or `ASSUMPTION` (calm); `(Scenario)-[:CONDITIONS {hs_max, wind_max, gust_max, hours_hs_above_comf, alert_level}]->(WeatherZone)`; published `Leg` gains `geometry` (WKT LineString of `route_geometry`) and `sea_nm`; `(Leg)-[:CROSSES {nm_inside}]->(RegulatoryZone|WeatherZone)` when `nm_inside > 0`. `SEEDED_NODES` gains `Scenario`. `zones_crossed(driver, route_id: str, scenario_id: str) -> pd.DataFrame`: `seq, zone_id, zone_label, zone_type, nm_inside, binding (bool for regulatory: any APPLIES_TO regulation binding; None for weather), regulations: list[str], hs_max, wind_max, alert_level` (weather columns None for regulatory rows); unknown scenario → `ValueError`. This refines spec §5.1: per-scenario values live on `CONDITIONS`, so one `WeatherZone` node serves every scenario. Test fixtures: `scen = load_scenarios()`, `wz = weather_zones(Path("seed"), load_land())`, `params = load_parameters()`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_alert_levels(scen, wz, params):
    df = zone_conditions(scen["mistral_2025_03"], wz, (0, 168), params).set_index("zone_id")
    assert df.loc["LION", "alert_level"] == "rouge"
    calm = zone_conditions(scen["calm"], wz, (0, 168), params)
    assert set(calm["alert_level"]) == {"vert"}

@pytest.mark.integration
def test_first_leg_crosses_pssa_fr3nm_and_lion(seeded):
    df = zones_crossed(seeded, ROUTE, "mistral_2025_03")
    leg1 = df[df["seq"] == 1].set_index("zone_id")
    assert {"NWMED_PSSA", "FR_3NM", "LION"} <= set(leg1.index)
    assert not leg1.loc["NWMED_PSSA", "binding"] and leg1.loc["FR_3NM", "binding"]
    assert leg1.loc["LION", "alert_level"] == "rouge"

@pytest.mark.integration
def test_july_lion_not_red(seeded):
    df = zones_crossed(seeded, ROUTE, "jul_2025")
    assert (df.query("zone_id == 'LION'")["alert_level"] != "rouge").all()

@pytest.mark.integration
def test_weather_zone_lengths_fit_in_the_leg(seeded):
    df = zones_crossed(seeded, ROUTE, "calm")
    legs = {r["seq"]: r["nm"] for r in seeded.execute_query(
        "MATCH (:Route {id:$r})-[:HAS_LEG]->(l) RETURN l.seq AS seq, l.sea_nm AS nm", r=ROUTE)[0]}
    w = df[df["zone_label"] == "WeatherZone"].groupby("seq")["nm_inside"].sum()
    assert all(w[s] <= legs[s] + 0.5 for s in w.index)

@pytest.mark.integration
def test_unknown_scenario_raises(seeded):
    with pytest.raises(ValueError, match="nope"):
        zones_crossed(seeded, ROUTE, "nope")
```
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (`nm_inside = line_nm(leg ∩ zone)`). **Step 4: Run** `make test` and `make test-int` → PASS. **Commit** `feat: weather scenarios, leg geometry, zone crossings and Q3 alerts in the graph`.

---

### Task 8: Italian marine protected areas + 2 nm (no-go, D.M. 2 March 2012)

**Files:**
- Create: `seed/geo/it_mpa_osm.geojson` (generated), `tests/unit/test_it_mpa.py`
- Modify: `src/cruise/data/build_geo.py` (subcommand `--mpa`), `src/cruise/data/zones.py`, `docs/data-quality.md`

**Interfaces:**
- Consumes: `regulatory_zones` (adds `IT_MPA` when the file exists — Task 1), `load_sea_graph`, `shortest_path`.
- Produces: `IT_MPA` zone = `buffer_nm(union of MPA polygons, 2) − land`, sources `IT_DM_20120302` + `OSM_IT_MPA`; `reachable_without(graph: SeaGraph, zone: Zone, ports: Sequence[str] = ("MRS", "BCN", "LGO", "PMO", "NAP", "LIV")) -> bool` in `sea_graph.py` — every listed port reaches every other using only lanes that do not intersect the zone (access links exempt).

- [ ] **Step 1: Overpass (with Bacem's yes)** — POST this query (form field `data`) to `https://overpass-api.de/api/interpreter`, raw answer to `data/cache/raw/it_mpa_overpass.json`:

```
[out:json][timeout:180];
area["ISO3166-1"="IT"][admin_level=2]->.it;
(
  relation["boundary"="protected_area"]["name"~"area marina protetta|AMP |parco sommerso|riserva marina|secche",i](area.it)(35,6,44.6,16.5);
  relation["boundary"="protected_area"]["protection_title"~"marin",i](area.it)(35,6,44.6,16.5);
  relation["boundary"="national_park"]["name"~"arcipelago",i](area.it)(35,6,44.6,16.5);
);
out geom;
```
  Assemble each relation's member ways with `shapely.ops.polygonize` (union of the pieces); keep a feature if its polygon minus land has area > 0; write `name, osm_id, tags` per feature.
- [ ] **Step 2: Write the tests**

```python
@pytest.mark.unit
def test_reference_sites_present():
    names = " | ".join(f["properties"]["name"] for f in _geojson("seed/geo/it_mpa_osm.geojson"))
    assert "Arcipelago Toscano" in names and "Capo Gallo" in names

@pytest.mark.unit
def test_itinerary_ports_stay_reachable():
    z = regulatory_zones(Path("seed"), load_land(), BBOX)["IT_MPA"]
    assert reachable_without(load_sea_graph(), z)
```
- [ ] **Step 3: Run** → FAIL (file / function missing), implement, run → PASS. Record in `docs/data-quality.md` which of the 8 reference sites are present (Secche della Meloria, Arcipelago Toscano, Regno di Nettuno, Punta Campanella, Gaiola, Capo Gallo – Isola delle Femmine, Isole Egadi, Ustica) and that the decree's port-access adjustment (art. 1 c. 1) is modelled as exempt access links. A failing reachability test is a finding to rule on (e.g. Livorno vs Meloria), never silenced.
- [ ] **Step 4: `make seed`** (IN_ZONE / CROSSES pick IT_MPA up), all suites green. **Commit** `feat: Italian MPA no-go zone (2 nm) from OpenStreetMap`.

---

### Task 9: Significant wave height map

**Files:**
- Create: `src/cruise/viz/__init__.py`, `src/cruise/viz/maps.py`, `tests/unit/test_maps.py`
- Modify: `pyproject.toml` (plotly), `Makefile` (`map: $(DEV) uv run python -m cruise.viz.maps $(SCENARIO) $(HOUR)` → `outputs/hs_<scenario>_h<hour>.html`), stack-decisions

**Interfaces:**
- Consumes: `load_scenarios`, `index_at`, `route_geometry`, `load_itinerary`, `regulatory_zones`.
- Produces: `hs_map(snap: WeatherSnapshot, hour_from_t0: float, legs: list[LineString], zones: dict[str, Zone] | None = None) -> plotly.graph_objects.Figure` (Scattergeo: one marker trace `"Hs (m)"` coloured by `wave_height` at that hour, one line trace per leg named `"Leg <n>"`, optional zone outlines; offline, no tiles; French labels).

- [ ] **Step 1: Write the failing tests** (fixture `legs` = the six `route_geometry(load_sea_graph(), a, b)[1]` for `LEGS`)

```python
@pytest.mark.unit
def test_map_traces(scen, legs):
    fig = hs_map(scen["mistral_2025_03"], 6, legs)
    names = [t.name for t in fig.data]
    assert names[0] == "Hs (m)" and sum(n.startswith("Leg ") for n in names) == 6

@pytest.mark.unit
def test_map_outside_window_raises(scen, legs):
    with pytest.raises(SnapshotError):
        hs_map(scen["calm"], 10_000, legs)
```
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; `make map SCENARIO=mistral_2025_03 HOUR=6` writes the HTML; open it in the browser pane and screenshot it for Bacem.
- [ ] **Step 5: Final checks** — `make lint`, `make test`, `make test-int`, `make check-clean` all green. **Commit** `feat: Hs map with routes and zones`.

---

## After this plan

P4 (M1 weather routing) reuses `moore_dijkstra`, `load_sea_graph` and `index_at`: arc costs from fuel + ETS + comfort, pruning by `h_safe_m`, `w_safe_kn` and `IT_MPA`, time-dependent weather by fixed-point passes. P5 (LP + duals) needs SciPy.
