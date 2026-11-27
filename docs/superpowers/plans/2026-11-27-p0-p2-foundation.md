# cruise-kg-or — P0–P2 Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A containerised repo where verified, source-tracked seed data (ship, ports, port constraints, real itinerary, NGA Pub. 151 distances, regulations) loads idempotently into Neo4j, and the first decision queries (compatible ports, ETS factor per leg, port windows, provenance) run under tests.

**Architecture:** Python package `cruise` run only inside Docker (`dev` service for tests/lint, `app` service later for Streamlit) next to a `neo4j:5-community` service. Curated reference data lives in `seed/` as CSV/YAML with a `source_id` on every row; Python loaders validate it, `cruise.kg.seed` MERGEs it into the graph, and `cruise.kg.queries` exposes typed query functions returning DataFrames. Floyd-Warshall (M0) completes and checks the port distance matrix.

**Tech Stack:** Python 3.12, uv, Docker Compose, Neo4j 5 Community + `neo4j` driver, pandas, numpy, PyYAML, pytest, ruff; NetworkX in tests only.

**Spec:** `docs/superpowers/specs/2026-11-27-cruise-dss-design.md` (sections 2.1–2.3, 4 M0, 5, 7, 8, 11 P0–P2).

## Global Constraints

- Repo root: `d:/mainy/projects/project personel/cruise-kg-or`; package `src/cruise/`; started from `d:/mainy/claude/templates/base-python/`.
- **All Python (tests, lint, scripts) runs inside Docker** — host `.venv` Python is blocked by Windows App Control (os error 4551). Never `uv run` on the host.
- Python 3.12 image (`python:3.12-slim`), ruff `line-length = 100`, `target-version = "py312"`, `select = ["E","F","I","UP"]`; pytest markers `unit`, `integration`, `slow`.
- Type hints + docstrings on public functions; absolute imports from `cruise`.
- Secrets only in `.env` (`NEO4J_PASSWORD`); commit `.env.example` only.
- Every seed row carries `source_id` that exists in `seed/sources.csv`; every parameter has `status ∈ {verified, calculated, assumed}`. Never present an assumed value as observed.
- `seed/` is committed (hand-curated reference data) even though the template `.gitignore` ignores `*.csv` and `data/`.
- Neo4j: `neo4j:5-community`, `NEO4J_server_memory_heap_max__size=512m`, `NEO4J_server_memory_pagecache_size=256m`, ports bound to `127.0.0.1` only.
- Commit messages: conventional prefix (`feat:`, `chore:`, `test:`, `docs:`), **no AI attribution / Co-Authored-By lines** (user rule).
- New heavy dependencies (neo4j, scipy, shapely, streamlit, plotly, networkx) get one line each in `d:/mainy/claude/knowledge/stack-decisions.md`.
- Downloading Docker images (`python:3.12-slim`, `ghcr.io/astral-sh/uv`, `neo4j:5-community`) needs Bacem's go-ahead the first time.

## Review Focus

1. **Seeding twice** must not duplicate nodes or relationships → idempotency test in Task 7.
2. **Neo4j not ready / unreachable** when integration tests start → compose healthcheck + `depends_on: service_healthy`, and integration tests fail with a clear message naming `make up` (Task 6).
3. **Conflicting sources for one port limit** (La Goulette max draft 8.4 m vs 9.0 m) must keep both values and surface `conflict=True`, never silently pick one (Tasks 3 and 8).
4. **A distance known only as great-circle** must stay flagged `kind="gc"` (lower bound) through the matrix and Floyd closure, never shown as a published distance (Task 4).
5. **Itinerary times crossing midnight / multi-day** must convert to strictly increasing absolute hours from departure (`T0`) (Task 3).

---

### Task 1: Repository scaffold, containers and design doc

**Files:**
- Create (copied from template, then edited): `pyproject.toml`, `Makefile`, `docker/Dockerfile`, `docker/docker-compose.yml`, `conf/config.yaml`, `.env.example`, `.gitignore`, `.pre-commit-config.yaml`, `README.md`, `src/cruise/__init__.py`, `src/cruise/config.py`, `tests/conftest.py`, `tests/unit/test_config.py`
- Already present: `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`, this plan
- Modify: `C:\Users\bacem\.claude\CLAUDE.md` (Active projects row), `d:/mainy/claude/knowledge/stack-decisions.md`

**Interfaces:**
- Produces: `cruise.config.load_config(path: Path = Path("conf/config.yaml")) -> dict`; `cruise.config.Neo4jSettings` (frozen dataclass: `uri: str`, `user: str`, `password: str`) and `cruise.config.neo4j_settings() -> Neo4jSettings` reading `NEO4J_URI` (default `bolt://neo4j:7687`), `NEO4J_USER` (default `neo4j`), `NEO4J_PASSWORD` (required → `RuntimeError` naming `.env` if missing).
- Make targets used by every later task: `build`, `up`, `down`, `lock`, `lint`, `format`, `test` (unit), `test-int`, `seed`, `shell`.

- [ ] **Step 1: Copy the template and rename the package**
  Copy `d:/mainy/claude/templates/base-python/*` (incl. dotfiles) into the repo root; rename `src/app` → `src/cruise`; pyproject `name = "cruise-kg-or"`, `requires-python = ">=3.12"`, ruff `target-version = "py312"`; deps: `neo4j>=5.27`, `pandas>=2.2`, `numpy>=1.26`, `pyyaml>=6`; dev group adds `networkx>=3.3`. `conf/config.yaml` `app.name: cruise-kg-or` plus sections `ship: {imo: 9760512}`, `itinerary: {id: "MSC-MERAVIGLIA-2026-07-20", year: 2026}`, `ukc: {min_m: 0.5}`.
- [ ] **Step 2: `.gitignore` whitelist** — after the `*.csv` line add `!seed/` and `!seed/**`; keep `.env` ignored; `.env.example` gets `NEO4J_URI=bolt://neo4j:7687`, `NEO4J_USER=neo4j`, `NEO4J_PASSWORD=change-me`.
- [ ] **Step 3: Dockerfile (multi-stage)** — `FROM python:3.12-slim AS base`; copy `uv` from `ghcr.io/astral-sh/uv:latest`; `ENV UV_PROJECT_ENVIRONMENT=/opt/venv PYTHONPATH=/app/src`; copy `pyproject.toml uv.lock*`; `RUN uv sync --frozen --no-dev || uv sync --no-dev`. Stage `dev` from `base`: `RUN uv sync --frozen || uv sync` (dev group). Stage `app` from `base`: copy `src/ conf/ seed/`; CMD placeholder printing `cruise.__version__` (Streamlit arrives in P9).
- [ ] **Step 4: Compose** — services: `neo4j` (image above, `NEO4J_AUTH=neo4j/${NEO4J_PASSWORD}`, memory env from Global Constraints, ports `127.0.0.1:7474:7474` and `127.0.0.1:7687:7687`, volume `neo4j_data:/data`, healthcheck `cypher-shell -u neo4j -p "$${NEO4J_PASSWORD}" "RETURN 1"` interval 5s, retries 20); `dev` (build target `dev`, `env_file: ../.env`, volume `..:/app`, `working_dir: /app`, `depends_on: {neo4j: {condition: service_healthy}}`); `app` (target `app`, `env_file`, `profiles: [app]`).
- [ ] **Step 5: Makefile** — `DC = docker compose -f docker/docker-compose.yml --env-file .env`; `build: $(DC) build`; `up: $(DC) up -d neo4j`; `down: $(DC) down`; `lock: $(DC) run --rm --no-deps dev uv lock`; `lint: $(DC) run --rm --no-deps dev uv run ruff check src tests && $(DC) run --rm --no-deps dev uv run ruff format --check src tests`; `format`; `test: $(DC) run --rm --no-deps dev uv run pytest -m unit`; `test-int: $(DC) run --rm dev uv run pytest -m integration`; `seed: $(DC) run --rm dev uv run python -m cruise.kg.seed`; `shell: $(DC) run --rm dev bash`. Pre-commit: replace the ruff repo with a `local` hook, `language: system`, `entry: make lint`.
- [ ] **Step 6: Write the failing test** `tests/unit/test_config.py`

```python
@pytest.mark.unit
def test_load_config_reads_ship_imo():
    cfg = load_config(Path("conf/config.yaml"))
    assert cfg["ship"]["imo"] == 9760512

@pytest.mark.unit
def test_neo4j_settings_requires_password(monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match=".env"):
        neo4j_settings()
```

- [ ] **Step 7: Build and run it** — `cp .env.example .env` (set a local password), `git init`, `make build`, `make lock`, `make test`. Expected: FAIL (`cruise.config` missing).
- [ ] **Step 8: Implement `cruise/config.py`** (PyYAML `safe_load`; settings from `os.environ`).
- [ ] **Step 9: Verify** — `make test` → 2 passed; `make lint` → clean; `make up` then `docker compose -f docker/docker-compose.yml ps` shows `neo4j` healthy.
- [ ] **Step 10: Housekeeping** — CLAUDE.md Active projects row: `| cruise-kg-or | ESSAI RO project: Neo4j KG + OR + Streamlit (Docker) | d:/mainy/projects/project personel/cruise-kg-or | P0 done · due 2026-12-30 |`; stack-decisions lines for neo4j, networkx (test-only).
- [ ] **Step 11: Commit**

```bash
git add -A && git commit -m "chore: scaffold cruise-kg-or (Docker, Neo4j, containerised make targets, design doc)"
```

---

### Task 2: Source registry and parameter table

**Files:**
- Create: `seed/sources.csv`, `seed/parameters.csv`, `src/cruise/data/__init__.py`, `src/cruise/data/seed_files.py`, `tests/unit/test_seed_sources.py`

**Interfaces:**
- Consumes: none.
- Produces: `load_sources(seed_dir: Path = Path("seed")) -> pd.DataFrame` (columns `id,title,publisher,url,retrieved,licence`); `Param` (frozen dataclass: `name, value: float, unit, source_id, reference_date, status, uncertainty`); `load_parameters(seed_dir: Path = Path("seed")) -> dict[str, Param]`; `SeedError(ValueError)`.

- [ ] **Step 1: Fill the seed files from spec §2.2, §2.3, §8** — `sources.csv` ids at least: `BV_MERAVIGLIA`, `WIKI_MERAVIGLIA`, `CRUISEBOUND_92987`, `NGA_PUB151`, `MEDCRUISE`, `GPH_LAGOULETTE`, `IMO_MEPC361`, `IMO_MEPC364`, `IMO_MEPC380`, `EU_2023_959`, `EU_FAQ_ETS`, `EU_2023_1805`, `RADONJA_2019`, `MAN_PROPULSION`, `SHIPBUNKER_G20_20261026`, `ICE_EUA_202611`, `ASSUMPTION`. `parameters.csv` rows: `k_prop=0.003283 MW/kn^3 calculated`, `n_exp=3 assumed`, `p_hotel_mw=12 assumed ±30%`, `sfoc_t_per_mwh=0.21 assumed ±5%`, `cf_hfo=3.114 verified`, `cf_lfo=3.151 verified`, `cf_mgo=3.206 verified`, `price_ifo380_usd=836.5 verified`, `price_vlsfo_usd=935.5 verified`, `price_mgo_usd=1559.5 verified`, `eua_eur=90 verified`, `h_safe_m=5 assumed`, `h_comf_m=2.5 assumed`, `w_safe_kn=45 assumed`.
- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.unit
def test_every_parameter_cites_a_known_source():
    params, sources = load_parameters(), load_sources()
    assert {p.source_id for p in params.values()} <= set(sources["id"])

@pytest.mark.unit
def test_status_values_are_restricted():
    assert {p.status for p in load_parameters().values()} <= {"verified", "calculated", "assumed"}

@pytest.mark.unit
def test_unknown_source_raises(tmp_path):
    # copy sources.csv, write a parameters.csv row with source_id="NOPE"
    with pytest.raises(SeedError, match="NOPE"):
        load_parameters(tmp_path)

@pytest.mark.unit
def test_cf_hfo_value():
    assert load_parameters()["cf_hfo"].value == pytest.approx(3.114)
```

- [ ] **Step 3: Run** — `make test` → FAIL (module missing).
- [ ] **Step 4: Implement `seed_files.py`** (pandas `read_csv(..., encoding="utf-8")`; validation raises `SeedError` listing offending rows).
- [ ] **Step 5: Run** — `make test` → PASS; `make lint` clean.
- [ ] **Step 6: Commit** — `git add seed src tests && git commit -m "feat: source registry and parameter table with validation"`

---

### Task 3: Ship, ports, port constraints and the real itinerary

**Files:**
- Create: `seed/ship.yaml`, `seed/ports.csv`, `seed/port_constraints.csv`, `seed/itinerary_meraviglia_2026-07-20.csv`, `src/cruise/data/fleet.py`, `tests/unit/test_fleet.py`

**Interfaces:**
- Consumes: `load_sources`, `SeedError` (Task 2).
- Produces: `Ship` dataclass (`imo:int, name, loa_m, beam_m, draft_m, gt, pax_double, pax_max, v_service_kn, v_max_kn, egcs:bool, shore_power:bool, source_id`), `load_ship(seed_dir) -> Ship`; `load_ports(seed_dir) -> pd.DataFrame` (`id,name,country,eu:bool,lat,lon,tender_only:bool,source_id`); `load_port_constraints(seed_dir) -> pd.DataFrame` (`port_id,type,value,unit,source_id,status`; `type ∈ {max_loa_m, max_draft_m, depth_m, max_pax, ships_per_day}` — `max_draft_m` is a **maximum vessel draft** compared to the ship draft directly; `depth_m` is water depth compared to draft + UKC); `PortCall` dataclass (`seq:int, port_id, arr_h: float|None, dep_h: float|None`); `load_itinerary(seed_dir, name="itinerary_meraviglia_2026-07-20.csv") -> list[PortCall]` with hours from T0 = day-1 departure.

- [ ] **Step 1: Fill seed files from spec §2.2–2.3** — ship values from the BV/Wikipedia table (draft 8.75, LOA 315.83, beam 43, GT 171598, pax 4488/5700, 21.8/22.7 kn, `egcs: true`, `shore_power: true`). Port ids: `MRS, BCN, LGO, PMO, NAP, LIV, GOA, PMI, CIV, MSN, VLT, CAG, AJA, SPE, PRF, BON, VFR, CEQ` with Pub. 151 coordinates (La Goulette: terminal 36.811, 10.305). Constraints include **two** `max_draft_m` rows for `LGO` (9.0 `MEDCRUISE`, 8.4 `GPH_LAGOULETTE`), `BON` `max_loa_m=130`, `PRF/VFR/CEQ tender_only=true`, `CEQ max_pax=1000`. Itinerary CSV columns `seq,port_id,day,arr,dep,source_id` exactly as spec §2.3 (sea day omitted; final MRS arrival blank).
- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.unit
def test_itinerary_is_round_trip_from_marseille():
    calls = load_itinerary(Path("seed"))
    assert [c.port_id for c in calls] == ["MRS", "BCN", "LGO", "PMO", "NAP", "LIV", "MRS"]

@pytest.mark.unit
def test_itinerary_hours_strictly_increase():
    calls = load_itinerary(Path("seed"))
    times = [t for c in calls for t in (c.arr_h, c.dep_h) if t is not None]
    assert times == sorted(times) and len(set(times)) == len(times)
    assert calls[0].dep_h == 0.0 and calls[1].arr_h == pytest.approx(13.0)  # 19:00 → 08:00

@pytest.mark.unit
def test_la_goulette_keeps_both_draft_sources():
    rows = load_port_constraints(Path("seed")).query("port_id == 'LGO' and type == 'max_draft_m'")
    assert sorted(rows["value"]) == [8.4, 9.0]

@pytest.mark.unit
def test_ship_dimensions():
    s = load_ship(Path("seed"))
    assert (s.imo, s.loa_m, s.draft_m) == (9760512, 315.83, 8.75)
```

- [ ] **Step 3: Run** — `make test` → FAIL.
- [ ] **Step 4: Implement `fleet.py`** — `day`/`HH:MM` → hours: `(day - 1) * 24 + hh + mm/60 - dep_day1`; validate every `source_id` via `load_sources`.
- [ ] **Step 5: Run** — PASS, lint clean.
- [ ] **Step 6: Commit** — `git commit -m "feat: ship, ports, multi-source port constraints and real itinerary"`

---

### Task 4: Distances, haversine and Floyd-Warshall (M0)

**Files:**
- Create: `seed/distances_pub151.csv` (`a,b,nm,kind,source_id`, `kind ∈ {pub151,gc}`), `src/cruise/data/geo.py`, `src/cruise/models/__init__.py`, `src/cruise/models/floyd.py`, `src/cruise/data/distances.py`, `tests/unit/test_floyd.py`, `tests/unit/test_distances.py`

**Interfaces:**
- Consumes: `load_ports` (Task 3).
- Produces: `haversine_nm(lat1, lon1, lat2, lon2) -> float` (R = 3440.065 nm); `floyd_warshall(n: int, edges: list[tuple[int,int,float]]) -> tuple[np.ndarray, np.ndarray]` (distance matrix with `inf` for unreachable, successor matrix with `-1`); `DistanceMatrix` dataclass (`ids: list[str], nm: np.ndarray, kind: np.ndarray[str]`); `load_distance_matrix(seed_dir) -> DistanceMatrix` (symmetric); `triangle_violations(dm: DistanceMatrix, tol: float = 0.0) -> list[tuple[str,str,str,float]]` (pairs where published `a–b` > `a–c–b` + tol).

- [ ] **Step 1: Fill `distances_pub151.csv`** from spec §2.3 / research table (e.g. `MRS,BCN,189,pub151,NGA_PUB151`; La Goulette rows = Tunis value − 5 with `kind=pub151` and a `note`-free comment in sources; pairs absent from Pub. 151 computed with `haversine_nm` and `kind=gc`).
- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.unit
def test_floyd_matches_networkx_on_random_graphs():
    rng = np.random.default_rng(0)
    for _ in range(50):
        n = int(rng.integers(3, 12))
        edges = [(i, j, float(rng.uniform(1, 50))) for i in range(n) for j in range(n)
                 if i != j and rng.random() < 0.4]
        d, _ = floyd_warshall(n, edges)
        g = nx.DiGraph(); g.add_nodes_from(range(n)); g.add_weighted_edges_from(edges)
        ref = nx.floyd_warshall_numpy(g, nodelist=range(n))
        np.testing.assert_allclose(d, ref)

@pytest.mark.unit
def test_haversine_marseille_barcelona_is_lower_bound():
    assert haversine_nm(43.3194, 5.3547, 41.3667, 2.1833) < 189

@pytest.mark.unit
def test_gc_pairs_keep_their_kind():
    dm = load_distance_matrix(Path("seed"))
    i, j = dm.ids.index("BCN"), dm.ids.index("CIV")
    assert dm.kind[i, j] == "gc"

@pytest.mark.unit
def test_itinerary_legs_are_published():
    dm = load_distance_matrix(Path("seed"))
    for a, b in [("MRS","BCN"), ("BCN","LGO"), ("LGO","PMO"), ("PMO","NAP"), ("NAP","LIV"), ("LIV","MRS")]:
        assert dm.kind[dm.ids.index(a), dm.ids.index(b)] == "pub151"
```

- [ ] **Step 3: Run** — FAIL.
- [ ] **Step 4: Implement** `floyd_warshall` (numpy, triple loop over `k` vectorised: `d = np.minimum(d, d[:, k, None] + d[None, k, :])`, update successors where improved), `haversine_nm`, `load_distance_matrix`, `triangle_violations`.
- [ ] **Step 5: Run** — PASS; print `triangle_violations` once in `make shell` and record any hit in `docs/data-quality.md` (expected: none on published pairs; a hit is a data finding, not a test failure).
- [ ] **Step 6: Commit** — `git commit -m "feat: Pub.151 distance matrix, haversine and Floyd-Warshall (M0)"`

---

### Task 5: Regulations and ETS coverage factors

**Files:**
- Create: `seed/regulations.yaml`, `src/cruise/data/regulations.py`, `tests/unit/test_regulations.py`

**Interfaces:**
- Consumes: `load_sources` (Task 2).
- Produces: `Regulation` dataclass (`id, instrument, kind, binding: bool, min_gt: int|None, applies_to: list[str], source_id`, plus optional `coverage_intra, coverage_extra, coverage_berth_eu, coverage_berth_non_eu: float`, `phase_in: dict[int,float]`); `load_regulations(seed_dir) -> list[Regulation]`; `ets_leg_factor(dep_eu: bool, arr_eu: bool, year: int, reg: Regulation) -> float`; `ets_berth_factor(port_eu: bool, year: int, reg: Regulation) -> float`.

- [ ] **Step 1: Fill `regulations.yaml`** from spec §2.1 — ids `MED_SOX_ECA` (binding, sulphur 0.10, from 2025-05-01, `IMO_MEPC361`), `EU_ETS` (binding, min_gt 5000, intra 1.0, extra 0.5, berth EU 1.0, berth non-EU 0.0, phase_in {2024: 0.4, 2025: 0.7, 2026: 1.0}, `EU_2023_959`), `FUELEU` (binding, annual, min_gt 5000, target_2025 89.34), `NWMED_PSSA` (binding **false**, speed_advice_kn [10, 13], `IMO_MEPC380`), `FR_OPENLOOP_3NM`, `ES_BCN_OPENLOOP`, `IT_MPA_2NM` (binding, min_gt 500), `BCN_CRUISE_TAX` (status medium, `applies_to: [BCN]`).
- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.unit
@pytest.mark.parametrize("dep_eu,arr_eu,year,expected", [
    (True, True, 2026, 1.0), (True, False, 2026, 0.5), (False, True, 2026, 0.5),
    (True, True, 2024, 0.4), (True, False, 2025, 0.35),
])
def test_ets_leg_factor(dep_eu, arr_eu, year, expected):
    ets = {r.id: r for r in load_regulations(Path("seed"))}["EU_ETS"]
    assert ets_leg_factor(dep_eu, arr_eu, year, ets) == pytest.approx(expected)

@pytest.mark.unit
def test_berth_in_la_goulette_not_covered():
    ets = {r.id: r for r in load_regulations(Path("seed"))}["EU_ETS"]
    assert ets_berth_factor(False, 2026, ets) == 0.0

@pytest.mark.unit
def test_pssa_is_not_binding():
    assert {r.id: r for r in load_regulations(Path("seed"))}["NWMED_PSSA"].binding is False
```

- [ ] **Step 3: Run** — FAIL. **Step 4: Implement** (factor = coverage × phase_in[year]; year beyond table → last value). **Step 5: Run** — PASS, lint clean.
- [ ] **Step 6: Commit** — `git commit -m "feat: regulation registry and EU ETS coverage factors"`

---

### Task 6: Neo4j driver, Cypher runner and schema

**Files:**
- Create: `src/cruise/kg/__init__.py`, `src/cruise/kg/driver.py`, `src/cruise/kg/schema.cypher`, `tests/integration/conftest.py`, `tests/integration/test_schema.py`

**Interfaces:**
- Consumes: `neo4j_settings` (Task 1).
- Produces: `get_driver(settings: Neo4jSettings | None = None) -> neo4j.Driver` (calls `verify_connectivity()`; on failure raises `RuntimeError` mentioning `make up`); `run_cypher_file(driver, path: Path) -> int` (splits on `;`, ignores blank statements and `//` comment lines, returns statements executed); `apply_schema(driver) -> None`; integration fixture `driver` (session-scoped) and `clean_db` (function-scoped, `MATCH (n) DETACH DELETE n`).

- [ ] **Step 1: Write `schema.cypher`** — `CREATE CONSTRAINT … IF NOT EXISTS … REQUIRE … IS UNIQUE` for `Ship.imo`, `Port.id`, `PortConstraint.id`, `Regulation.id`, `RegulatoryZone.id`, `WeatherZone.id`, `Route.id`, `Leg.id`, `Waypoint.id`, `Source.id`, `Scenario.id`, `Situation.id`, `Measure.id`; `CREATE POINT INDEX … IF NOT EXISTS FOR (p:Port) ON (p.location)` and same for `Waypoint`.
- [ ] **Step 2: Write the failing test**

```python
@pytest.mark.integration
def test_schema_creates_all_constraints(driver):
    apply_schema(driver)
    rows, _, _ = driver.execute_query("SHOW CONSTRAINTS YIELD labelsOrTypes RETURN labelsOrTypes")
    labels = {r["labelsOrTypes"][0] for r in rows}
    assert {"Ship", "Port", "Regulation", "Route", "Leg", "Source"} <= labels

@pytest.mark.integration
def test_apply_schema_is_repeatable(driver):
    apply_schema(driver); apply_schema(driver)  # IF NOT EXISTS → no error
```

- [ ] **Step 3: Run** — `make up && make test-int` → FAIL (module missing).
- [ ] **Step 4: Implement `driver.py`**. **Step 5: Run** — PASS.
- [ ] **Step 6: Commit** — `git commit -m "feat: Neo4j driver, Cypher file runner and graph schema"`

---

### Task 7: Idempotent graph seeding

**Files:**
- Create: `src/cruise/kg/seed.py` (with `if __name__ == "__main__":` CLI), `tests/integration/test_seed.py`

**Interfaces:**
- Consumes: Tasks 2–6 loaders and `get_driver`, `apply_schema`.
- Produces: `seed_graph(driver, seed_dir: Path = Path("seed"), year: int = 2026) -> dict[str, int]` (node counts per label after seeding). Graph content: `Source`; `Ship` (+`SOURCED_FROM`); `Port` (`location = point({latitude, longitude})`, `eu`, `tender_only`); `PortConstraint` (`id = port_id|type|source_id`) via `(Port)-[:HAS_CONSTRAINT]->`; `Regulation`; `(Ship)-[:SUBJECT_TO]->(Regulation)` when `ship.gt >= min_gt` or `min_gt` is null; `(Regulation)-[:APPLIES_TO]->(Port)` for ids in `applies_to`; published `Route {id: itinerary id, kind:"published"}`, `Leg {id: route|seq, seq, nm, dist_kind, dep_h, arr_h}` (hours from T0, `arr_h` null for the unpublished final arrival) with `DEPARTS_FROM`/`ARRIVES_AT`, `(Route)-[:HAS_LEG {seq}]->(Leg)`; `(Ship)-[:ASSIGNED_TO]->(Route)`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.integration
def test_seed_counts(driver, clean_db):
    counts = seed_graph(driver)
    assert counts["Ship"] == 1 and counts["Leg"] == 6 and counts["Port"] >= 18

@pytest.mark.integration
def test_seed_is_idempotent(driver, clean_db):
    first = seed_graph(driver); second = seed_graph(driver)
    assert first == second
    rels, _, _ = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS c")
    seed_graph(driver)
    rels2, _, _ = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS c")
    assert rels[0]["c"] == rels2[0]["c"]

@pytest.mark.integration
def test_ship_subject_to_ets_not_to_unknown(driver, clean_db):
    seed_graph(driver)
    rows, _, _ = driver.execute_query(
        "MATCH (:Ship {imo:9760512})-[:SUBJECT_TO]->(r:Regulation) RETURN collect(r.id) AS ids")
    assert {"EU_ETS", "MED_SOX_ECA", "FUELEU"} <= set(rows[0]["ids"])
```

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** with `MERGE` on unique keys + `SET` for properties, one `UNWIND $rows` query per label. **Step 4: Run** — PASS; `make seed` prints counts; open `http://localhost:7474` and run `MATCH p=(:Route)-[:HAS_LEG]->(:Leg)-[:ARRIVES_AT]->(:Port) RETURN p` (screenshot for the README later).
- [ ] **Step 5: Commit** — `git commit -m "feat: idempotent seeding of ship, ports, regulations and published route"`

---

### Task 8: First decision queries (Q1, Q2-ETS, Q5, Q7)

**Files:**
- Create: `src/cruise/kg/queries.py`, `tests/integration/test_queries.py`

**Interfaces:**
- Consumes: seeded graph (Task 7), `ets_leg_factor` logic mirrored in Cypher.
- Produces:
  - `compatible_ports(driver, imo: int, ukc_m: float) -> pd.DataFrame` — columns `port_id, name, ok_conservative: bool, ok_optimistic: bool, conflict: bool, reason: str|None`. Checks: `loa ≤ max_loa_m`, `draft ≤ max_draft_m`, `draft + ukc_m ≤ depth_m`, `pax_max ≤ max_pax`, not `tender_only`. Conservative uses the **minimum** of each limit type across sources, optimistic the **maximum**; a port with no row for a limit type is unrestricted on it; `conflict = ok_conservative != ok_optimistic`; `reason` = first failing check of the conservative evaluation in the order `"longueur"`, `"tirant d'eau"`, `"profondeur"`, `"plafond passagers"`, `"mouillage seulement"`, else `None`.
  - `leg_ets_factors(driver, route_id: str, year: int) -> pd.DataFrame` — `seq, dep, arr, ets_factor`.
  - `port_windows(driver, route_id: str) -> pd.DataFrame` — `seq, port_id, arr_h, dep_h` (from the seeded legs/itinerary).
  - `provenance(driver, label: str, key: str, value) -> list[dict]` — `{"title","publisher","url","retrieved"}` of every `Source` reachable by `SOURCED_FROM` from that node or its `PortConstraint`s.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.integration
def test_la_goulette_flagged_as_conflict(seeded):
    df = compatible_ports(seeded, 9760512, ukc_m=0.5).set_index("port_id")
    assert df.loc["LGO", "conflict"] and not df.loc["LGO", "ok_conservative"]

@pytest.mark.integration
def test_bonifacio_too_short(seeded):
    df = compatible_ports(seeded, 9760512, ukc_m=0.5).set_index("port_id")
    assert not df.loc["BON", "ok_optimistic"] and df.loc["BON", "reason"] == "longueur"

@pytest.mark.integration
def test_marseille_barcelona_compatible(seeded):
    df = compatible_ports(seeded, 9760512, ukc_m=0.5).set_index("port_id")
    assert df.loc["MRS", "ok_conservative"] and df.loc["BCN", "ok_conservative"]

@pytest.mark.integration
def test_tunisia_legs_half_covered(seeded):
    df = leg_ets_factors(seeded, "MSC-MERAVIGLIA-2026-07-20", 2026).set_index("seq")
    assert df.loc[2, "ets_factor"] == 0.5 and df.loc[3, "ets_factor"] == 0.5
    assert df.loc[1, "ets_factor"] == 1.0

@pytest.mark.integration
def test_provenance_of_la_goulette_lists_both_sources(seeded):
    pubs = {s["publisher"] for s in provenance(seeded, "Port", "id", "LGO")}
    assert len(pubs) >= 2
```
(`seeded` fixture = `clean_db` + `seed_graph`, added to `tests/integration/conftest.py`.)

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** parameterised Cypher (no string formatting of values; label/key whitelisted in `provenance`). **Step 4: Run** — `make test-int` PASS, `make test` PASS, `make lint` clean.
- [ ] **Step 5: Commit** — `git commit -m "feat: compatible-ports, ETS-per-leg, port-window and provenance queries"`

---

## After this plan

P3 (sea graph + weather snapshots + Q3/Q4), P4 (Moore-Dijkstra M1), P5 (LP + duals) and later phases get their own plans once P0–P2 is merged and reviewed, so each plan argues from code that exists.
