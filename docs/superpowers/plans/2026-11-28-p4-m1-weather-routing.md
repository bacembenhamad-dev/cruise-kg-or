# cruise-kg-or — P4 M1 weather routing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** M1 routes each leg of the cruise over the sea graph with the hand-written Moore-Dijkstra. Arc costs are fuel + EU ETS + comfort, with the weather read at the ship's passage time. Arcs above the safety limits or inside the Italian no-go zone are pruned. The KG says which zones apply. A CLI and a map show calm and storm routes side by side.

**Architecture:** The sea graph is made directed: both directions of every edge. Each arc's weather is read at the hour the ship passes its tail node. The arc's value is the worse of its two end nodes, and each node takes the nearest frozen lattice point. A leg is solved by static-weight Dijkstra passes, as the course requires (Ch7). Pass 1 estimates passage times from the great circle. Each later pass uses distances along the previous pass's shortest-path tree. The iteration stops when the weather on the route's own arcs is the same at the estimated and the realised times, or after `max_passes`. Bellman-Ford (Ch8) is written by hand as the independent oracle, and P7 reuses it for the time graph with negative arcs. The KG feeds M1 with Q2 (ETS share per leg) and a new Q8 (which binding rules make a zone a no-go or an open-loop-ban zone for this ship). Geometry stays in Python, as in P3.

**Tech Stack:** Python 3.12 in Docker, numpy, shapely ≥ 2.0, pandas, plotly ≥ 5.24, Neo4j 5 Community, pytest, ruff; NetworkX in tests only. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`. Relevant sections:
- §4 M1: the graph, the parameters, the pruning set U′, the cost c_u, the outputs and the validation.
- §3: fixed-point integration (≤ 3 passes).
- §6: comfort via the ε-constraint; the bottleneck version is pruning.
- §8: parameters with source and status; nothing simulated shown as observed.
- §9: E0 (calm ⇒ d_k ≈ Pub. 151 ± 8 %), E3 (storm ⇒ detour or reported infeasibility, no H_safe violation), §9.2 (oracles on 50 random graphs, absorbing circuit detected, NoRoute).
- §11: P4.

Existing code: P0–P3 on `main`. P3 deferred items: `docs/superpowers/plans/2026-11-27-p3-followups.md`.

## Global Constraints

- **Running code:**
  - All Python runs in Docker through `make` (`make test`, `make test-int`, `make lint`, `make check-clean`); never `uv run` on the host.
  - A single test file: `docker compose -f docker/docker-compose.yml --env-file .env run --rm --no-deps dev uv run pytest <path> -v`.
  - Unit tests never touch the network or Neo4j.
- **Spec cost, verbatim:** c_u = (p_k + EF·P_EUA·φ_k)·SFOC·k·ρ_u·d_u·v̄^(n−1) + λ_C·(d_u/v̄)·1[H_u > H_comf], where ρ_u = 1 + κ·H_u².
  - Pruning, not a penalty: an arc is kept iff H_u ≤ H_max and W_u ≤ W_max.
  - The defaults are H_max = `h_safe_m` = 5 m and W_max = `w_safe_kn` = 45 kn. A lower H_max is the ε₃ comfort cap of spec §6.
- **Weather:**
  - Wind is `wind_speed_10m` (sustained), not gusts.
  - Hours are counted from T0 (UTC), with the rounding of `index_at`: floor(offset + 0.5).
- **Missing data:** missing weather never reads as safe. An arc with no value is kept, so a data gap cannot cut a port off. Its nm are reported as `nm_unknown`, and every maximum ignores NaN without turning it into 0.
- **Units:** nm, kn, h, t, €. Fuel prices are converted from USD with the ECB reference rate of 26 October 2026, printed as USD 1.1188 per EUR. It was read from `https://www.ecb.europa.eu/stats/exchange/eurofxref/shared/pdf/2026/10/20261026.pdf` on 2026-11-28.
- **Fuel:** ECA everywhere (MEPC.361(79)) and the ship has scrubbers (`egcs: true`), so the base fuel is HSFO, at `price_ifo380_usd` and `cf_hfo`.
  - Inside an open-loop-ban zone, the `open_loop` scrubber variant must burn MGO (`price_mgo_usd`, `cf_mgo`).
  - `hybrid` is the default (spec §15.9). It switches to closed loop, whose operating cost is not modelled. This is an assumption, recorded in config.
- **Parameters:** every new value is a row of `seed/parameters.csv` with `source_id` and `status`. Assumptions use `source_id = ASSUMPTION` and `status = assumed`. Every new source is a row of `seed/sources.csv`.
- **Speed v̄:** spec §4 says v̄ is "sortie de M2". M2 is P5, so P4 uses the published schedule's implied speed: Pub. 151 nm divided by the published sailing time.
  - LIV → MRS has no published arrival. Its speed is the mean of the five published legs and is flagged `speed_assumed`.
  - From P5 on, M2's speeds replace these.
- **Fixed point:** stop when the route arcs' (Hs, wind) at the estimated times equal those at the realised times (NaN-equal). This is stricter than spec §3's "< 15 min" for hourly fields, because the pruning and costs on the route are then exactly the realised ones. `max_passes = 3`. A leg that has not converged is returned with `converged = False`, never hidden.
- **Language:** user-facing strings are French (table headers, map traces, CLI messages); code, docstrings and commit messages are English. Public functions get type hints and docstrings. ruff line length is 100.
- **Commits:**
  - Work on branch `p4-m1-routing`.
  - Use conventional prefixes and no AI attribution lines.
  - Run `make lint`, `make test`, `make test-int` and `make check-clean` before declaring the plan done.
- **Test code in this plan:** it pins names, values and assertions, not layout. Write it out under ruff's `E, F, I, UP` rules: no `;` chains, no assigned lambdas, no variable named `l`. Then run `make format`.
- **Tests:** tests share `BBOX` and `LEGS` from `tests/constants.py`. Add `ETS_2026 = {1: 1.0, 2: 0.5, 3: 0.5, 4: 1.0, 5: 1.0, 6: 1.0}` there; it matches Q2 for 2026 (LGO is not EU).

## Review Focus

1. **A route whose passage time leaves the frozen weather window** (late departure, long detour) → `SnapshotError` naming the hour. A value is never clamped on the route. Only exploration arcs off the route may read clipped hours (Task 5).
2. **Missing weather** (NaN fields, or no lattice point within 40 nm) → the arc stays usable, its nm go to `nm_unknown`, and the maxima are NaN when every route arc is unknown (Tasks 2 and 5).
3. **Every route blocked** (storm everywhere, or an ε₃ cap below the sea state) → `NoRoute` naming the two ports, the scenario and the limits (Task 5).
4. **A leg without a published arrival or without a published distance** → an explicit, flagged assumed speed, or `SeedError`; never a NaN or inf speed (Task 6).
5. **A KG rule naming a zone Python does not have, or an unknown rule** → `SeedError`, never dropped silently. This is the P3 deferred "applies_to typo" risk (Task 4).

---

### Task 1: Bellman-Ford (course Ch8) and the Dijkstra inner loop

**Files:**
- Create: `src/cruise/models/bellman_ford.py`, `tests/unit/test_bellman_ford.py`
- Modify: `src/cruise/models/dijkstra.py`

**Interfaces:**
- Produces:
  - `NegativeCycle(ValueError)`.
  - `bellman_ford(n: int, arcs: Sequence[tuple[int, int, float]], source: int) -> tuple[np.ndarray, np.ndarray]`. It returns (π, pred) like `moore_dijkstra`: inf and -1 for unreached nodes, -1 for the source. It raises `NegativeCycle` naming a node of an absorbing circuit reachable from `source`.
- `moore_dijkstra` keeps its signature and behaviour.

- [ ] **Step 1: Write the failing tests**

```python
def _random_arcs(rng, n, shift=None):
    return [(i, j, float(rng.uniform(1, 50) + (0 if shift is None else shift[i] - shift[j])))
            for i in range(n) for j in range(n) if i != j and rng.random() < 0.3]

@pytest.mark.unit
def test_bellman_ford_matches_networkx_with_negative_arcs():
    rng, negatives = np.random.default_rng(2), 0
    for _ in range(50):
        n = int(rng.integers(3, 30))
        arcs = _random_arcs(rng, n, shift=rng.uniform(0, 30, n))  # potentials: no negative cycle
        negatives += sum(w < 0 for *_, w in arcs)
        pi, _ = bellman_ford(n, arcs, 0)
        g = nx.DiGraph(); g.add_nodes_from(range(n)); g.add_weighted_edges_from(arcs)
        ref = nx.single_source_bellman_ford_path_length(g, 0)
        assert all(pi[v] == pytest.approx(ref.get(v, np.inf)) for v in range(n))
    assert negatives > 0

@pytest.mark.unit
def test_bellman_ford_equals_moore_dijkstra_on_non_negative_graphs():   # spec §4 M1 oracle
    rng = np.random.default_rng(3)
    for _ in range(50):
        n = int(rng.integers(3, 30)); arcs = _random_arcs(rng, n)
        adj = [[] for _ in range(n)]
        for i, j, w in arcs: adj[i].append((j, w))
        assert moore_dijkstra(adj, 0)[0] == pytest.approx(bellman_ford(n, arcs, 0)[0])

@pytest.mark.unit
def test_absorbing_circuit_is_detected_only_when_reachable():
    with pytest.raises(NegativeCycle, match="cycle"):
        bellman_ford(4, [(0, 1, 1.0), (1, 2, -2.0), (2, 3, 1.0), (3, 1, -1.0)], 0)
    pi, _ = bellman_ford(3, [(1, 2, -1.0), (2, 1, -1.0)], 0)
    assert pi[0] == 0 and np.isinf(pi[1:]).all()

@pytest.mark.unit
def test_bellman_ford_predecessors_and_unreached():
    pi, pred = bellman_ford(3, [(0, 1, 2.0), (1, 2, -1.0), (0, 2, 3.0)], 0)
    assert pi.tolist() == [0.0, 2.0, 1.0] and pred.tolist() == [-1, 0, 1]
    pi, pred = bellman_ford(2, [], 0)
    assert np.isinf(pi[1]) and pred[1] == -1
```

- [ ] **Step 2: Run** `tests/unit/test_bellman_ford.py` → FAIL (module missing).
- [ ] **Step 3: Implement `bellman_ford`** as the course's dynamic programme:
  - OPT(i, v) = min(OPT(i−1, v), min over arcs (u, v) of OPT(i−1, u) + w), computed from the previous round's array.
  - Stop early when a round changes nothing.
  - If round n still improves a node, raise `NegativeCycle` with a message containing "cycle" and that node.
  - The docstring cites Ch8 and says P7 reuses it on the time graph.
- [ ] **Step 4: P3 deferred items in `moore_dijkstra`:**
  - Run the inner loop on Python lists (`pi`, `settled`) and convert to numpy arrays at return.
  - Fix the docstring: a negative weight raises only on arcs the search actually scans.
  - The existing `tests/unit/test_dijkstra.py` stays green unchanged.
- [ ] **Step 5: Run** both test files → PASS. Commit `feat: hand-written Bellman-Ford (Ch8) as the shortest-path oracle; Dijkstra loop on lists`.

---

### Task 2: Vector haversine and weather on the sea graph

**Files:**
- Create: `src/cruise/weather/sampling.py`, `tests/synthetic.py`, `tests/unit/test_sampling.py`
- Modify:
  - `src/cruise/data/geo.py` (add `haversine_nm_vec`)
  - `src/cruise/data/sea_graph.py` (import it, delete `_haversine_nm_vec`)
  - `tests/unit/test_geo_helpers.py`

**Interfaces:**
- Consumes: `SeaGraph`, `WeatherSnapshot`, `index_at`, `SnapshotError`.
- Produces:
  - `haversine_nm_vec(lat1, lon1, lat2, lon2) -> np.ndarray`: degrees, numpy broadcasting, R = 3440.065.
  - `@dataclass(frozen=True) GraphWeather(snap: WeatherSnapshot, point: np.ndarray)`: `point[node]` is the nearest lattice point index, or -1 when none lies within `max_nm`.
  - `graph_weather(graph: SeaGraph, snap: WeatherSnapshot, max_nm: float) -> GraphWeather`.
  - `time_indices(snap: WeatherSnapshot, hours: np.ndarray) -> tuple[np.ndarray, np.ndarray]`: (index clipped to [0, len(times) − 1], outside mask). It uses the same rounding as `index_at` and raises `SnapshotError` on a non-finite hour.
  - `arc_weather(gw: GraphWeather, tails: np.ndarray, heads: np.ndarray, hours: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]`: (hs, wind, outside). Each value is the NaN-ignoring max (`np.fmax`) over the two end nodes at `time_indices(hours)`. It is NaN when neither end has a value.
- Test helpers in `tests/synthetic.py`, used by Tasks 5–7:
  - `snapshot(lat, lon, hs, wind, t0="2026-07-20T17") -> WeatherSnapshot`: kind "synthetic"; hs and wind have shape (t, p); the other `UNITS` fields are zeros; `replay_t0 = times[0] = t0`.
  - `with_storm(snap, lat, lon, radius_nm, hs=7.0, hours=None) -> WeatherSnapshot`: a copy (`dataclasses.replace`) with `wave_height = hs` at the points within `radius_nm` of (lat, lon), for the hours from `replay_t0` in `hours` (all hours when None).
  - `line_graph(lats, lons) -> SeaGraph`: a chain of grid nodes "n0", "n1", … with lane edges between neighbours and haversine nm.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_haversine_vec_matches_scalar():
    rng = np.random.default_rng(4)
    a, b = rng.uniform([35, -1], [45, 17], (20, 2)), rng.uniform([35, -1], [45, 17], (20, 2))
    got = haversine_nm_vec(a[:, 0], a[:, 1], b[:, 0], b[:, 1])
    assert got == pytest.approx([haversine_nm(*p, *q) for p, q in zip(a, b)])
    assert haversine_nm_vec(40.0, 5.0, np.array([40.0, 41.0]), 5.0).shape == (2,)

@pytest.mark.unit
def test_time_indices_match_index_at(scen):
    s = scen["mistral_2025_03"]
    hours = np.arange(-12.0, 179.0, 0.25)
    idx, out = time_indices(s, hours)
    assert not out.any() and idx.tolist() == [index_at(s, h) for h in hours]

@pytest.mark.unit
def test_time_indices_clip_and_flag_outside(scen):
    idx, out = time_indices(scen["calm"], np.array([-1.0, 0.0, 191.0, 200.0]))
    assert idx.tolist() == [0, 0, 191, 191] and out.tolist() == [True, False, False, True]
    with pytest.raises(SnapshotError):
        time_indices(scen["calm"], np.array([np.nan]))

@pytest.mark.unit
def test_every_graph_node_has_weather_within_40_nm(sea_graph, scen):   # measured max 31.5 nm
    for s in scen.values():
        assert (graph_weather(sea_graph, s, 40.0).point >= 0).all()

@pytest.mark.unit
def test_arc_weather_takes_the_worse_end_and_keeps_missing_as_nan():
    g = line_graph([42.0, 42.0, 42.0], [3.0, 3.5, 30.0])          # n2 is far from every point
    snap = snapshot([42.0, 42.0], [3.0, 3.5],
                    hs=np.array([[1.0, 4.0], [np.nan, np.nan]]), wind=np.full((2, 2), 10.0))
    gw = graph_weather(g, snap, 40.0)
    assert gw.point.tolist() == [0, 1, -1]
    hs, wind, out = arc_weather(gw, np.array([0, 0, 0]), np.array([1, 2, 1]), np.array([0.0, 0.0, 1.0]))
    assert hs[0] == 4.0 and hs[1] == 1.0 and np.isnan(hs[2])
    assert wind.tolist() == [10.0, 10.0, 10.0] and not out.any()
```

- [ ] **Step 2: Run** `tests/unit/test_sampling.py tests/unit/test_geo_helpers.py` → FAIL.
- [ ] **Step 3: Implement.**
  - Nearest point: a (nodes × points) haversine matrix (2,403 × 414) and an argmin.
  - Move the vector haversine to `geo.py`. `build_sea_graph` must produce the same graph, so `tests/unit/test_sea_graph.py` stays green.
- [ ] **Step 4: Run** `make test` → PASS. Commit `feat: weather on the sea graph (nearest lattice point, arc max at passage hour)`.

---

### Task 3: Cost parameters and the arc cost model

**Files:**
- Create: `src/cruise/models/arc_cost.py`, `tests/unit/test_arc_cost.py`
- Modify: `seed/parameters.csv`, `seed/sources.csv`, `conf/config.yaml`, `tests/unit/test_seed_sources.py`

**Interfaces:**
- Consumes: `load_parameters() -> dict[str, Param]` (`.value`).
- Produces:
  - `EGCS_MODES = ("hybrid", "open_loop")`.
  - `@dataclass(frozen=True) CostModel` with the fields `sfoc_t_per_mwh, k_prop, n_exp, kappa_per_m2, lambda_comf_eur_per_h, h_comf_m, eua_eur, fuel_eur_per_t, cf_fuel, compliant_eur_per_t, cf_compliant`.
  - `cost_model(params: dict[str, Param], egcs_mode: str = "hybrid") -> CostModel`: raises `ValueError` for an unknown mode.
  - `fuel_t(cm, nm, v_kn, hs) -> np.ndarray`: SFOC·k·ρ·nm·v^(n−1), with ρ = 1 + κ·hs² and ρ = 1 where hs is NaN.
  - `co2_t(cm, fuel, compliant) -> np.ndarray`.
  - `arc_cost_eur(cm, nm, v_kn, hs, ets_factor: float, compliant: np.ndarray) -> np.ndarray`.
  - The mode-dependent fields: under `hybrid`, `compliant_eur_per_t = fuel_eur_per_t` and `cf_compliant = cf_fuel`; under `open_loop` they are MGO's.

- [ ] **Step 1: Seed rows.**
  - `seed/parameters.csv` (reference date 2026-11-28 unless stated):
    - `kappa_wave_per_m2,0.02,1/m^2,ASSUMPTION,2026-11-28,assumed,"sweep {0; 0.04}; rho(5 m) = 1.5, no ship data"`
    - `lambda_comf_eur_per_h,0,EUR/h,ASSUMPTION,2026-11-28,assumed,"sweep 0-20000; 0 = comfort by the epsilon-constraint (spec §6)"`
    - `usd_per_eur,1.1188,USD/EUR,ECB_EURFXREF_20261026,2026-10-26,verified,`
  - `seed/sources.csv`: `ECB_EURFXREF_20261026,"Euro foreign exchange reference rates, 26 October 2026 (USD 1.1188)",European Central Bank,https://www.ecb.europa.eu/stats/exchange/eurofxref/shared/pdf/2026/10/20261026.pdf,2026-11-28,"ECB statistics, reuse with source acknowledged"`
  - `conf/config.yaml`:

```yaml
routing:
  egcs_mode: hybrid    # scrubber type not public (spec §14); closed-loop cost not modelled (assumed)
  max_passes: 3        # fixed-point passes per leg (spec §3)
  weather_max_nm: 40   # a node takes the nearest weather point within this (measured max 31.5 nm)
```

- [ ] **Step 2: Write the failing tests**

```python
CM = CostModel(sfoc_t_per_mwh=0.21, k_prop=0.003283, n_exp=3.0, kappa_per_m2=0.02,
               lambda_comf_eur_per_h=0.0, h_comf_m=2.5, eua_eur=90.0, fuel_eur_per_t=700.0,
               cf_fuel=3.114, compliant_eur_per_t=1400.0, cf_compliant=3.206)

@pytest.mark.unit
def test_cost_model_from_parameters():
    p = load_parameters()
    h, o = cost_model(p), cost_model(p, "open_loop")
    assert h.fuel_eur_per_t == pytest.approx(836.5 / 1.1188) and h.cf_fuel == 3.114
    assert (h.compliant_eur_per_t, h.cf_compliant) == (h.fuel_eur_per_t, h.cf_fuel)
    assert o.compliant_eur_per_t == pytest.approx(1559.5 / 1.1188) and o.cf_compliant == 3.206
    with pytest.raises(ValueError, match="scrubber"):
        cost_model(p, "scrubber")

@pytest.mark.unit
def test_fuel_follows_the_spec_formula():
    calm = 0.21 * 0.003283 * 100 * 15.0 ** 2
    assert fuel_t(CM, np.array([100.0]), 15.0, np.array([0.0]))[0] == pytest.approx(calm)
    assert fuel_t(CM, np.array([100.0]), 15.0, np.array([5.0]))[0] == pytest.approx(1.5 * calm)
    assert fuel_t(CM, np.array([100.0]), 15.0, np.array([np.nan]))[0] == pytest.approx(calm)

@pytest.mark.unit
def test_arc_cost_parts():
    nm, hs, no = np.array([100.0]), np.array([0.0]), np.array([False])
    f = fuel_t(CM, nm, 15.0, hs)[0]
    assert arc_cost_eur(CM, nm, 15.0, hs, 0.5, no)[0] == pytest.approx((700 + 3.114 * 90 * 0.5) * f)
    assert arc_cost_eur(CM, nm, 15.0, hs, 1.0, np.array([True]))[0] == pytest.approx((1400 + 3.206 * 90) * f)
    lam = replace(CM, lambda_comf_eur_per_h=1000.0)

    def comfort_part(h):
        hs_h = np.array([h])
        return arc_cost_eur(lam, nm, 15.0, hs_h, 1.0, no)[0] - arc_cost_eur(CM, nm, 15.0, hs_h, 1.0, no)[0]

    assert comfort_part(2.5) == 0 and comfort_part(2.6) == pytest.approx(1000 * 100 / 15)   # strict H > H_comf
    assert co2_t(CM, np.array([2.0, 2.0]), np.array([False, True])).tolist() == pytest.approx([6.228, 6.412])

@pytest.mark.unit
def test_arc_costs_are_never_negative():   # Moore-Dijkstra precondition (Ch7)
    rng = np.random.default_rng(5)
    c = arc_cost_eur(replace(CM, lambda_comf_eur_per_h=5000.0), rng.uniform(0.1, 30, 500), 12.0,
                     np.where(rng.random(500) < 0.1, np.nan, rng.uniform(0, 7, 500)), 0.5, rng.random(500) < 0.2)
    assert (c > 0).all()
```

  In `tests/unit/test_seed_sources.py`, add `test_usd_per_eur_is_the_ecb_rate` (value 1.1188, status verified, source `ECB_EURFXREF_20261026`).
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement** `arc_cost.py`; everything is vectorised over arcs. **Step 5: Run** `make test` → PASS. Commit `feat: M1 arc cost model (fuel + ETS + comfort) with sourced USD/EUR and assumed wave factor`.

---

### Task 4: Routing context and the directed leg router

**Files:**
- Create: `src/cruise/models/routing.py` (this task: `RoutingContext`, `routing_context`, `LegRouter`), `tests/unit/test_router.py`
- Modify:
  - `src/cruise/data/sea_graph.py`
  - `tests/constants.py`: add `KG_RULES`, a DataFrame of the two rows Q8 returns. Its columns are `zone_id, regulation_id, rule`; its rows are `IT_MPA, IT_MPA_2NM, no_go` and `FR_3NM, FR_OPENLOOP_3NM, open_loop_ban`. Tasks 5–7 reuse it.

**Interfaces:**
- Consumes: `SeaGraph`, `Zone`, `SeedError`.
- Produces in `sea_graph.py`. These replace the private `_lane_keep` and `_route_adjacency`. `_segments` stays for the build. `route_geometry` and `reachable_without` keep their signatures and results.
  - `edge_lines(graph: SeaGraph) -> np.ndarray`: shapely LineStrings, one per edge row.
  - `lane_mask(graph: SeaGraph, avoid: Sequence[Zone] = ()) -> np.ndarray`: lanes that intersect none of `avoid`; access links are False.
  - `route_edge_mask(graph: SeaGraph, lane_keep: np.ndarray, endpoints: Sequence[int]) -> np.ndarray`: kept lanes plus the access links of `endpoints` only.
- Produces in `routing.py`:
  - `RULES = ("no_go", "open_loop_ban")`.
  - `@dataclass(frozen=True) RoutingContext(no_go: tuple[Zone, ...] = (), open_loop_ban: tuple[Zone, ...] = ())`.
  - `routing_context(rules: pd.DataFrame, zones: dict[str, Zone]) -> RoutingContext`: `rules` has the Q8 columns `zone_id, regulation_id, rule`. A zone id missing from `zones`, or a rule not in `RULES`, raises `SeedError` naming it.
  - `class LegRouter`, built by `LegRouter(graph: SeaGraph, ctx: RoutingContext)`. Its attributes:
    - `graph`, `ctx`.
    - `tails`, `heads`, `arc_edge`, `arc_nm`: arrays of length 2·m, with arc j < m equal to edge j forward and arc m + j equal to edge j backward.
    - `compliant`: the arc's edge intersects an `open_loop_ban` zone.
    - `lane_keep`: `lane_mask(graph, ctx.no_go)`, computed once.
    - `arc_id: dict[tuple[int, int], int]`.
  - `LegRouter.arc_mask(self, a: str, b: str) -> np.ndarray`: the arcs a route from port `a` to port `b` may use.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_routing_context_from_rules(zones):
    ctx = routing_context(KG_RULES, zones)
    assert [z.id for z in ctx.no_go] == ["IT_MPA"] and [z.id for z in ctx.open_loop_ban] == ["FR_3NM"]

@pytest.mark.unit
@pytest.mark.parametrize("col, bad", [("zone_id", "NOPE"), ("rule", "maybe")])
def test_routing_context_rejects_unknown_zone_or_rule(zones, col, bad):
    df = KG_RULES.copy()
    df.loc[0, col] = bad
    with pytest.raises(SeedError, match=bad):
        routing_context(df, zones)

@pytest.mark.unit
def test_lane_mask_of_two_zones_is_both_masks(sea_graph, zones):
    it, fr = zones["IT_MPA"], zones["FR_3NM"]
    assert (lane_mask(sea_graph, (it, fr)) == (lane_mask(sea_graph, (it,)) & lane_mask(sea_graph, (fr,)))).all()

@pytest.mark.unit
def test_router_arcs_and_masks(sea_graph, zones):
    g = sea_graph
    r = LegRouter(g, routing_context(KG_RULES, zones))
    assert len(r.tails) == 2 * len(g.edges) and r.arc_id[(int(r.tails[7]), int(r.heads[7]))] == 7
    m = r.arc_mask("MRS", "BCN")
    acc = m & (g.edge_kind[r.arc_edge] == "access")
    ports = {g.ids[i] for i in np.r_[r.tails[acc], r.heads[acc]] if g.kind[i] == "port"}
    assert ports == {"MRS", "BCN"}
    lanes = edge_lines(g)[r.arc_edge[m & ~acc]]
    assert not shapely.intersects(zones["IT_MPA"].geometry, lanes).any()
    assert r.compliant.any() and shapely.intersects(zones["FR_3NM"].geometry, edge_lines(g)[r.arc_edge[r.compliant]]).all()
```

- [ ] **Step 2: Run** `tests/unit/test_router.py` → FAIL. **Step 3: Implement.** `route_geometry(…, avoid=z)` calls `lane_mask(graph, (z,))`, so the existing sea-graph tests stay green.
- [ ] **Step 4: Run** `make test` → PASS. Commit `feat: directed leg router over the sea graph with KG-driven no-go and open-loop zones`.

---

### Task 5: M1 — fixed-point weather routing of one leg

**Files:**
- Modify: `src/cruise/models/routing.py` (add `LegRoute`, `route_leg`)
- Create: `tests/unit/test_route_leg.py`

**Interfaces:**
- Consumes: Tasks 1–4 (`moore_dijkstra`, `NoRoute`, `GraphWeather`, `arc_weather`, `time_indices`, `CostModel`, `fuel_t`, `co2_t`, `arc_cost_eur`, `LegRouter`, `haversine_nm_vec`).
- Produces:
  - `@dataclass(frozen=True) LegRoute` with the fields:
    - `a: str`, `b: str`
    - `path: tuple[int, ...]`, `line: LineString` (lon, lat)
    - `nm: float`, `t_dep_h: float`, `v_kn: float`
    - `node_hours: np.ndarray` (realised hour at each path node), `eta_h: float`
    - `fuel_t: float`, `co2_t: float`, `cost_eur: float`
    - `max_hs_m: float`, `max_wind_kn: float` (NaN-ignoring, NaN if every route arc is unknown)
    - `exposure_h: float` (sailing hours on route arcs with Hs > `h_comf_m`)
    - `nm_unknown: float`
    - `passes: int`, `converged: bool`
  - `route_leg(router: LegRouter, gw: GraphWeather, cm: CostModel, a: str, b: str, *, t_dep_h: float, v_kn: float, ets_factor: float, h_max_m: float, w_max_kn: float, max_passes: int = 3) -> LegRoute`.
  - It raises:
    - `ValueError`: `a == b`, a non-finite `t_dep_h`, a `v_kn` that is not finite and > 0, or `max_passes < 1`.
    - `NoRoute`: the message is exactly `f"no route {a} -> {b} in scenario {sid} with Hs <= {h_max_m} m and wind <= {w_max_kn} kn (pass {p})"`.
    - `SnapshotError`: a route arc's realised hour is outside the window.
  - Every route quantity (`fuel_t`, `co2_t`, `cost_eur`, the maxima, `exposure_h`, `nm_unknown`) comes from the route arcs evaluated at the realised hours.
  - When the fixed point stops without converging, the last pass's route is returned with `converged=False`.

- [ ] **Step 1: Write the failing tests.**
  - Session fixtures in `tests/conftest.py`, reused by Tasks 6–7:
    - `router = LegRouter(sea_graph, routing_context(KG_RULES, zones))`.
    - `cm = cost_model(params)`.
    - `calm_gw = graph_weather(sea_graph, scen["calm"], 40.0)`.
  - Module fixtures in the test file:
    - `KW = dict(t_dep_h=0.0, v_kn=14.54, ets_factor=1.0, h_max_m=5.0, w_max_kn=45.0)`.
    - `calm = route_leg(router, calm_gw, cm, "MRS", "BCN", **KW)`.
    - `mid = calm.path[i]` and `h_mid = calm.node_hours[i]`, with `i = np.searchsorted(calm.node_hours * calm.v_kn, calm.nm / 2)`.

```python
@pytest.mark.unit
def test_calm_routes_are_the_shortest_sea_routes(router, calm_gw, cm, sea_graph, zones):   # E0
    dm = load_distance_matrix()
    for a, b in LEGS:
        r = route_leg(router, calm_gw, cm, a, b, **KW)
        assert r.nm == pytest.approx(route_geometry(sea_graph, a, b, avoid=zones["IT_MPA"])[0], rel=1e-9)
        assert 0.92 <= r.nm / dm.nm[dm.ids.index(a), dm.ids.index(b)] <= 1.08
        assert (r.passes, r.converged, r.max_hs_m, r.exposure_h, r.nm_unknown) == (1, True, 0.0, 0.0, 0.0)

@pytest.mark.unit
def test_calm_route_totals_follow_the_formula(calm, cm):
    fuel = cm.sfoc_t_per_mwh * cm.k_prop * calm.nm * 14.54 ** (cm.n_exp - 1)
    assert calm.fuel_t == pytest.approx(fuel) and calm.co2_t == pytest.approx(cm.cf_fuel * fuel)
    assert calm.cost_eur == pytest.approx((cm.fuel_eur_per_t + cm.cf_fuel * cm.eua_eur) * fuel)
    assert calm.node_hours[0] == 0 and calm.eta_h == pytest.approx(calm.nm / 14.54)

@pytest.mark.unit
def test_storm_cell_forces_a_detour(router, cm, scen, sea_graph, calm, mid):   # E3, synthetic
    storm = with_storm(scen["calm"], sea_graph.lat[mid], sea_graph.lon[mid], radius_nm=30.0)
    d = route_leg(router, graph_weather(sea_graph, storm, 40.0), cm, "MRS", "BCN", **KW)
    assert d.nm > calm.nm and d.max_hs_m <= 5.0 and d.converged

@pytest.mark.unit
def test_weather_is_read_at_passage_time(router, cm, scen, sea_graph, calm, mid, h_mid):
    lat, lon = sea_graph.lat[mid], sea_graph.lon[mid]
    during = with_storm(scen["calm"], lat, lon, 30.0, hours=range(int(h_mid) - 3, int(h_mid) + 4))
    gone = with_storm(scen["calm"], lat, lon, 30.0, hours=range(0, 2))   # ship ~94 nm away then
    assert route_leg(router, graph_weather(sea_graph, during, 40.0), cm, "MRS", "BCN", **KW).nm > calm.nm
    assert route_leg(router, graph_weather(sea_graph, gone, 40.0), cm, "MRS", "BCN", **KW).nm == pytest.approx(calm.nm)

@pytest.mark.unit
def test_storm_everywhere_raises_no_route(router, cm, scen, sea_graph):
    wall = with_storm(scen["calm"], 40.0, 8.0, radius_nm=1e5)
    with pytest.raises(NoRoute, match=r"MRS.*BCN.*calm.*5\.0.*45"):
        route_leg(router, graph_weather(sea_graph, wall, 40.0), cm, "MRS", "BCN", **KW)

@pytest.mark.unit
def test_missing_weather_is_kept_and_reported(router, cm, scen, sea_graph, calm):
    s = scen["calm"]
    blank = replace(s, fields={k: np.full_like(v, np.nan) for k, v in s.fields.items()})
    r = route_leg(router, graph_weather(sea_graph, blank, 40.0), cm, "MRS", "BCN", **KW)
    assert r.nm == pytest.approx(calm.nm) and r.nm_unknown == pytest.approx(r.nm)
    assert np.isnan(r.max_hs_m) and np.isnan(r.max_wind_kn) and r.exposure_h == 0

@pytest.mark.unit
def test_route_past_the_weather_window_raises(router, calm_gw, cm):   # calm ends at hour 191
    with pytest.raises(SnapshotError):
        route_leg(router, calm_gw, cm, "MRS", "BCN", **{**KW, "t_dep_h": 185.0})

@pytest.mark.unit
@pytest.mark.parametrize("change", [{"v_kn": 0.0}, {"v_kn": np.nan}, {"t_dep_h": np.nan},
                                    {"max_passes": 0}, {"b": "MRS"}])
def test_bad_inputs_raise(router, calm_gw, cm, change):
    args = {"a": "MRS", "b": "BCN", **KW, **change}
    with pytest.raises(ValueError):
        route_leg(router, calm_gw, cm, args.pop("a"), args.pop("b"), **args)

@pytest.mark.unit
def test_open_loop_scrubber_pays_mgo_inside_the_french_3_nm(router, calm_gw, cm, params, calm):
    ol = route_leg(router, calm_gw, cost_model(params, "open_loop"), "MRS", "BCN", **KW)
    assert ol.cost_eur > calm.cost_eur
```

- [ ] **Step 2: Run** `tests/unit/test_route_leg.py` → FAIL (`route_leg` missing).
- [ ] **Step 3: Implement `route_leg`**. Every pass is a static-weight Moore-Dijkstra over the arcs of `router.arc_mask(a, b)`, so the Ch7 proof applies to each pass:

```
tau = t_dep + haversine_nm_vec(lat[a], lon[a], lat, lon) / v        # pass-1 estimate, every node
for p in 1..max_passes:
    hs, wind, _ = arc_weather(gw, T, H, tau[T])                   # off-route hours may be clipped
    keep = ~(hs > h_max) & ~(wind > w_max)                        # NaN kept, reported later
    pi, pred = moore_dijkstra(adjacency(T[keep], H[keep], arc_cost_eur(...)), ia)   # full tree
    pi[ib] infinite -> NoRoute
    s = nm along the pred tree for every reached node; path = pred chain ia -> ib
    real = t_dep + s / v
    if (hs, wind) on the path arcs at tau[tails] == at real[tails] (NaN-equal): converged, stop
    tau = where(s finite, real, tau)
evaluate the path arcs at real[tails]: any outside -> SnapshotError; sum fuel, CO2, cost, exposure, unknown nm
```

- [ ] **Step 4: Run** `make test` → PASS. Commit `feat: M1 weather routing of a leg (Moore-Dijkstra passes to a passage-time fixed point)`.

---

### Task 6: Itinerary legs, Q8 routing rules, whole-cruise routing

**Files:**
- Create: `src/cruise/models/legs.py`, `tests/unit/test_legs.py`, `tests/integration/test_routing_rules.py`
- Modify: `src/cruise/kg/queries.py` (Q8), `src/cruise/models/routing.py` (`route_itinerary`), `tests/constants.py` (`ETS_2026`)

**Interfaces:**
- Consumes: `load_itinerary() -> list[PortCall]`, `DistanceMatrix` (`ids`, `nm`, `kind`), `route_leg`, `routing_context`.
- Produces:
  - `@dataclass(frozen=True) LegSpec(seq: int, a: str, b: str, t_dep_h: float, v_kn: float, arr_h: float | None, speed_assumed: bool)`.
  - `itinerary_legs(calls: list[PortCall], dm: DistanceMatrix) -> list[LegSpec]`:
    - The speed is the `pub151` nm divided by (`arr_h` − previous `dep_h`).
    - A leg without a published arrival takes the mean speed of the other legs, with `speed_assumed=True`.
    - A leg whose distance is not `pub151`, or whose departure is missing, raises `SeedError` naming it.
  - `route_itinerary(router, gw, cm, legs: list[LegSpec], ets: dict[int, float], *, h_max_m: float, w_max_kn: float, max_passes: int = 3) -> list[LegRoute]`: raises `ValueError(f"no ETS factor for leg {seq}")` when `ets` lacks a leg.
  - Q8, `routing_rules(driver: Driver, imo: int) -> pd.DataFrame`, with the columns `zone_id, regulation_id, rule`, ordered by rule then zone_id. The Cypher:

```cypher
MATCH (s:Ship {imo: $imo})-[:SUBJECT_TO]->(g:Regulation {binding: true})-[:APPLIES_TO]->(z:RegulatoryZone)
WITH z, g, CASE WHEN g.kind = 'access' THEN 'no_go'
                WHEN g.open_loop_banned_within_nm IS NOT NULL THEN 'open_loop_ban' END AS rule
WHERE rule IS NOT NULL
RETURN z.id AS zone_id, g.id AS regulation_id, rule ORDER BY rule, zone_id
```

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_itinerary_legs_use_published_times_and_distances():
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    assert [(leg.a, leg.b) for leg in legs] == LEGS and [leg.seq for leg in legs] == [1, 2, 3, 4, 5, 6]
    assert [leg.t_dep_h for leg in legs] == [0.0, 23.0, 72.0, 95.0, 117.5, 144.0]
    assert [leg.v_kn for leg in legs] == pytest.approx(
        [189 / 13, 487 / 39, 188 / 14, 170 / 12.5, 267 / 16.5, 14.0472], abs=1e-3)   # last = mean of 5
    assert [leg.speed_assumed for leg in legs] == [False] * 5 + [True] and legs[-1].arr_h is None

@pytest.mark.unit
def test_leg_without_published_distance_raises():
    dm = load_distance_matrix(); kind = dm.kind.copy()
    i, j = dm.ids.index("LIV"), dm.ids.index("MRS"); kind[i, j] = kind[j, i] = "gc"
    with pytest.raises(SeedError, match="LIV"):
        itinerary_legs(load_itinerary(), replace(dm, kind=kind))

@pytest.mark.unit
def test_missing_ets_factor_names_the_leg(router, calm_gw, cm):
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    with pytest.raises(ValueError, match="leg 6"):
        route_itinerary(router, calm_gw, cm, legs, {k: v for k, v in ETS_2026.items() if k != 6}, h_max_m=5.0, w_max_kn=45.0)

@pytest.mark.unit
@pytest.mark.parametrize("sid", ["jul_2025", "mistral_2025_03"])
def test_replay_routes_have_weather_and_converged_ones_respect_the_limits(sid, router, cm, scen, sea_graph):
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    routes = route_itinerary(router, graph_weather(sea_graph, scen[sid], 40.0), cm, legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0)
    assert len(routes) == 6
    for r in routes:
        assert r.nm_unknown == 0
        if r.converged:
            assert r.max_hs_m <= 5.0 and r.max_wind_kn <= 45.0

@pytest.mark.integration
def test_routing_rules_from_the_graph(seeded, zones):      # tests/integration/test_routing_rules.py
    rules = routing_rules(seeded, 9760512)
    assert rules.to_dict("records") == [
        {"zone_id": "IT_MPA", "regulation_id": "IT_MPA_2NM", "rule": "no_go"},
        {"zone_id": "FR_3NM", "regulation_id": "FR_OPENLOOP_3NM", "rule": "open_loop_ban"}]
    ctx = routing_context(rules, zones)
    assert [z.id for z in ctx.no_go] == ["IT_MPA"] and [z.id for z in ctx.open_loop_ban] == ["FR_3NM"]
```

  The `router`, `cm` and `calm_gw` fixtures are Task 5's session fixtures.
- [ ] **Step 2: Run** `make test` and `make test-int` → FAIL. **Step 3: Implement.** **Step 4: Run** both → PASS. Commit `feat: itinerary legs at published speeds, Q8 routing rules, whole-cruise M1`.

---

### Task 7: CLI, route map, measured results

**Files:**
- Create: `src/cruise/models/m1.py` (CLI `python -m cruise.models.m1`), `tests/unit/test_m1_table.py`
- Modify:
  - `src/cruise/viz/maps.py` (`routes` argument)
  - `src/cruise/data/zones.py`, `src/cruise/kg/seed_geo.py` (move `zone_crossings` and `NOGO_ZONE` to `zones.py`, a P3 deferred layering item)
  - `tests/unit/test_leg_crossings.py` (import path), `tests/unit/test_maps.py`
  - `Makefile` (`route` target), `README.md`, `docs/data-quality.md`

**Interfaces:**
- Consumes: Tasks 3–6, `leg_ets_factors(driver, route_id, year)` (Q2), `routing_rules` (Q8), `load_config()["itinerary"]` (`id`, `year`), `load_config()["routing"]`.
- Produces:
  - `m1_table(legs: list[LegSpec], routes: list[LegRoute], dm: DistanceMatrix, zones: dict[str, Zone]) -> pd.DataFrame`, with one row per leg and the columns of the module constant `COLUMNS`, in order: `["Leg", "De", "À", "nm", "nm / Pub. 151", "Départ (h)", "Arrivée M1 (h)", "Arrivée publiée (h)", "Vitesse (kn)", "Vitesse supposée", "Hs max (m)", "Vent max (kn)", "Heures Hs > confort", "nm sans météo", "Carburant (t)", "CO₂ (t)", "Coût carburant + ETS (€)", "Zones traversées", "Passes", "Convergé"]`. "Zones traversées" joins with ", " the regulatory zone ids from `zone_crossings`, MED excepted.
  - `hs_map(snap, hour_from_t0, legs, zones=None, routes: list[LineString] | None = None) -> go.Figure`: route traces "M1 leg 1".."M1 leg n" (dashed) come after the "Leg k" traces and before the zones.
  - `main(argv: list[str] | None = None) -> None`, using argparse:
    - Arguments: `scenario` (one of the frozen scenarios), `--h-max` (default `h_safe_m`), `--egcs` (choices `EGCS_MODES`, default config), `--map-hour` (optional float).
    - It prints the table, writes `outputs/m1_<scenario>.csv`, and with `--map-hour` writes `outputs/m1_<scenario>_h<hour>.html` (Hs field, published legs, M1 routes).
    - It reads ETS from Q2 and rules from Q8, so Neo4j must be seeded. A missing Route makes `route_itinerary` raise its `ValueError`.
  - Makefile: `route: ## M1 routes: make route SCENARIO=mistral_2025_03 ARGS="--map-hour 9"` → `$(RUN) dev uv run python -m cruise.models.m1 $(SCENARIO) $(ARGS)`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_m1_table_rows_and_columns(router, calm_gw, cm, zones):
    dm = load_distance_matrix(); legs = itinerary_legs(load_itinerary(), dm)
    df = m1_table(legs, route_itinerary(router, calm_gw, cm, legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0), dm, zones)
    assert list(df.columns) == COLUMNS and len(df) == 6
    assert df.loc[0, "nm / Pub. 151"] == pytest.approx(df.loc[0, "nm"] / 189, rel=1e-3)
    crossed = df.loc[0, "Zones traversées"].split(", ")
    assert "FR_3NM" in crossed and "MED" not in crossed
    assert df["Vitesse supposée"].tolist() == [False] * 5 + [True]

@pytest.mark.unit
def test_hs_map_draws_m1_routes_after_the_legs(scen, legs):
    fig = hs_map(scen["calm"], 0, legs, routes=legs[:2])
    assert [t.name for t in fig.data] == ["Hs (m)", *[f"Leg {k}" for k in range(1, 7)], "M1 leg 1", "M1 leg 2"]
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `make lint`, `make test`, `make test-int` → PASS.
- [ ] **Step 5: Measure and record.** Run `make seed`, then:
  - `make route SCENARIO=calm`
  - `make route SCENARIO=jul_2025`
  - `make route SCENARIO=mistral_2025_03 ARGS="--map-hour 9"`
  - `make route SCENARIO=mistral_2025_03 ARGS="--h-max 3.5 --map-hour 9"` (an ε₃ cap)

  Under `docs/data-quality.md` → "2026-11-28 — M1 weather routes (P4, E0 and E3 preview)", record:
  - the measured nm and ratio to Pub. 151 per leg;
  - Hs and wind maxima, exposure hours, passes, convergence and € per scenario;
  - what the ε₃ cap does (detour, or `NoRoute` with its message).

  Fact from the planning probe, to check against the M1 output: at published times the shortest MRS → BCN track meets 4.1 m and 36.6 kn in the Mistral replay, while 6.9 m occurs at 40.0N 5.0E at hour 9. H_safe = 5 m may therefore prune nothing on that track.

  A leg that does not converge in 3 passes is a finding to record, not a reason to raise `max_passes`. The replay is labelled a replay. Add a "Routage météo (M1)" usage line to `README.md`.
- [ ] **Step 6: Commit** `feat: M1 CLI, route map and measured E0/E3 preview`. Then run `make check-clean` → PASS.

---

## Not in P4

- **Pipeline and models:**
  - M2 speeds feeding v̄ back into M1, which is the pipeline-level fixed point (P5/P7).
  - The ε-constraint Pareto sweep (P6); P4 only provides `h_max_m`.
  - Writing optimised Route/Leg nodes back to the KG (P6).
- **Out of M1's scope:**
  - Port-level open-loop bans (BCN, PMI are berth rules, P5).
  - CH₄/N₂O in ETS (the spec formula uses CO₂ only).
- **P3 carry-overs still on the before-P10 list:** the `write_snapshot` `--force` guard and the `_requested_lattice` shim rebuild.
