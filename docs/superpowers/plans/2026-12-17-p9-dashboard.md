# cruise-kg-or — P9 Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A French Streamlit dashboard with the six pages of spec §7 (Fiche navire · Carte & itinéraire · Optimisation & Pareto · Scénarios comparés · Alertes & conformité · Méthode & sources). It runs offline in Docker with `make app`, shows a status badge on every KPI, and carries the spec §12 demo from the ship card to the Pareto front.

**Architecture:**
- Streamlit is a new runtime dependency. The `app` Docker service (profile `app`) serves `src/cruise/app/main.py` on `127.0.0.1:8501`.
- `main.py` sets the page config, draws a shared sidebar (scenario, H_max, scrubber mode) and routes the six pages with `st.navigation`. The page scripts live in `src/cruise/app/views/`, so Streamlit's `pages/` auto-discovery stays out of the way.
- Thin pages, tested logic:
  - `texts.py`: French labels and reference text.
  - `badges.py`: KPI status rules.
  - `model.py`: pure view transforms (hour window, LP re-solve, fronts, French run tables).
  - These are pure and unit-tested.
  - `data.py` is the only module that touches Neo4j or the models. It wraps them in `st.cache_resource` / `st.cache_data`.
  - `ui.py` holds the shared Streamlit widgets.
- Each page is tested with `streamlit.testing.v1.AppTest`, with the `data.*` functions monkeypatched.
- The pages compute live with the same functions the CLIs use:
  - `m2_context` and `plan_with` for M1 ↔ M2;
  - a new `recover_run`, extracted from `recover.main`, for M3.
  - They read saved runs from the graph for the Pareto front and the comparisons.
- The map stays offline. Land comes from the seed polygon, and Plotly's topojson layers (fetched from a CDN) are switched off.

**Tech Stack:** Python 3.12 in Docker, Streamlit ≥ 1.57 (new), Plotly 7.2 `Scattergeo` (existing), Neo4j 5 (existing), pandas, shapely, pytest with Streamlit `AppTest`, ruff.

**Spec:** `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`. Relevant sections:
- **§6:**
  - The dashboard has a clickable Pareto front. Each point is a saved scenario (parameters + `Route` in the KG).
  - Runs are compared side by side: KPIs, map, speed differences, dual prices.
  - The weighted sum stays available through sliders for exploration, with the Das & Dennis warning.
- **§5.2 Q7:** "provenance d'un paramètre ou d'un KPI (chemin vers `Source`) → panneau « Hypothèses & sources »".
- **§7:**
  - The six pages, in that order.
  - Streamlit + Plotly (`Scattergeo` hors ligne, sans tuiles).
  - Docker Compose (app + neo4j).
  - `tests/{unit,integration,e2e}`.
- **§8:** "aucune valeur simulée présentée comme observée"; "l'application fonctionne **hors ligne** (snapshot)".
- **§9.2:** "Bout-en-bout : … tableau de bord testé dans le navigateur (captures)". "Solveur : statut, temps (< 2 s pour la démo)."
- **§11:** P9 Tableau de bord, 3 days, MUST, "6 pages FR, panneau sources", output "démo complète". "Jamais coupé : … carte, KPI, comparaison de scénarios".
- **§12:**
  - 6 pages, a "badge « hypothèse / vérifié » sur chaque KPI", and a "Méthode" page with the equations (`st.latex`) and the course chapter.
  - Demo: fiche navire → requête « ports compatibles » (conflit La Goulette) → plan publié vs optimisé → déplacer le curseur EUA → injecter le Mistral → mesure de reprise → front de Pareto.
  - Limits to show: pas d'optimum global (décomposition) ; modèle carburant calibré sans donnée constructeur ; météo rejouée ; seuils de confort/sécurité = politique supposée ; gains attendus modestes.

**Not in P9:**
- **Pages for the hand simplex and for M2-DAG schedules.** Their CLIs (`make simplex`, `make dag`) stay the place to see them. The duals shown are HiGHS's, and the page says so (p5b follow-up).
- **Saving DAG or recovery runs in the graph.** This decides p7-followups:10 and p8-followups:7. The dashboard recomputes M3 on demand and caches it; `RUN_KINDS` stays `("optimised", "pareto")`.
- **A live Pareto front.** The front is read from saved runs (spec §6), and `make pareto … --save` produces it.
- **Poster exports with kaleido (P11), the E0–E6 figures (P10), live forecast mode (COULD), authentication, an English UI.**
- **Partial itineraries on NoRoute** (p4 follow-up, an E3/P10 item). The dashboard shows the French NoRoute message, and the map still draws the weather and the published legs.

## Decisions

- **D1 Runtime:**
  - `streamlit>=1.57` is added to `[project].dependencies`.
  - The `app` service bind-mounts the repo (`..:/app`, like `dev`), so it reads `seed/`, `scenarios/`, `data/cache/` and the code as they are.
  - It publishes `127.0.0.1:8501:8501` and has a healthcheck on `/_stcore/health`.
  - `.streamlit/config.toml` sets headless mode, address `0.0.0.0`, port 8501, `browser.gatherUsageStats = false` (no telemetry: offline and private) and `client.toolbarMode = "minimal"`.
  - New target `make app`; `make down` also stops the `app` profile.
- **D2 Layout:**
  - `src/cruise/app/` holds `__init__.py`, `main.py`, `ui.py`, `data.py`, `model.py`, `badges.py`, `texts.py` and `views/{ship,map,optimise,compare,alerts,method}.py`.
  - `st.Page("views/<name>.py", title=…, icon=…)`, with `ship` as the default page.
- **D3 Shared choice:**
  - The sidebar holds `selectbox` key `scenario` (`calm` default), `number_input` key `h_max_m` (default `h_safe_m` = 5.0, min 1.0, max 8.0, step 0.1) and `selectbox` key `egcs` (default `routing.egcs_mode` = `hybrid`).
  - Pages read them through `ui.choice()`, which falls back to `DEFAULT_CHOICE` when a key is missing. That happens when one page runs alone under `AppTest`.
- **D4 Data:**
  - Live results:
    - `data.context(scenario, egcs)` is `m2_context([scenario, "--egcs", egcs], "cruise-app", "")`.
    - `data.plan(scenario, egcs, h_max_m)` is `plan_with(context, h_max_m)`.
    - `data.recovery(...)` is `recover_run` on `dataclasses.replace(context, h_max_m=h_max_m)`.
    - All three use `st.cache_resource` keyed on their arguments.
  - Saved runs come from `list_runs` / `load_run`.
  - Nothing reads `outputs/`.
- **D5 Sliders (spec §6 weighted sum, §12 EUA):**
  - `model.resolve_lp` re-solves only the M2 LP of the current plan. It does `dataclasses.replace(plan.problem, eua_eur=…, shore_value_eur_per_h=np.full(m-1, w))` and solves with `taus=plan.schedule.taus`.
  - The page says the routes stay fixed.
  - The ranges:
    - EUA: 0–150 €/tCO₂, step 5; the default is `eua_eur` = 90.
    - w: 0–10 000 €/h, step 250; the default is `shore_value_eur_per_h` = 0.
- **D6 Pareto:**
  - The page reads the saved `pareto` runs of the scenario, grouped by `params_hash`. This solves the p6 "a front has no identity" display problem; a selectbox picks the front when there are several.
  - A point is chosen by clicking the chart (`on_select="rerun"`) or with the `selectbox` key `pareto_point`. A click wins. The selectbox defaults to the cheapest point.
  - The chosen run's KPIs, its leg table and its dual slope are shown. The slope is `rec.duals.get("ashore")`, labelled "Pente duale (€/h)".
- **D7 Badges:**
  - A KPI's status is the weakest of `"calculated"` and the statuses of the parameters it depends on (`badges.KPI_PARAMS`). The order is verified < calculated < assumed.
  - Labels and colours: `vérifié` / `calculé` / `hypothèse`, green / blue / orange, drawn with `st.badge`.
  - The ship's facts (seed `ship.yaml`, spec §2.2 [F]) are `vérifié`.
- **D8 Offline map:**
  - `hs_map(..., land=…)` and the new `routes_map` draw land as one filled `Scattergeo` trace "Terre". The trace is built from the exterior rings of `load_land().simplify(0.01, preserve_topology=True)` (display only).
  - They set `showland/showocean/showcoastlines/showcountries/showlakes/showrivers = False` and `geo.bgcolor = "rgb(225, 238, 248)"`.
  - The Hs colourbar moves to the left (`x = -0.02, xanchor = "right"`), which fixes p3-followups:49.
  - The CLI maps keep their current look; `land=None` is the default.
- **D9 Graph problems:**
  - `data.kg_problem()` returns None, or a French message:
    - when Neo4j is unreachable: the `get_driver` text, then " — lancez `make up` puis `make seed`.";
    - when the graph has no ship: `KG_EMPTY`.
  - Pages show it with `st.error`. They still render what does not need the graph: the ship facts, the parameters, the method page and the sources.
- **D10 M3 in the dashboard:**
  - Nothing runs until the button `m3_run` "Évaluer les options" is clicked, because the CLI took 8.5–13.4 s.
  - The click stores the inputs in `st.session_state["m3_request"]`. Results show only while the current inputs equal that request; otherwise the page shows `M3_PROMPT`.
- **D11 Runs:**
  - `list_runs` gains `params_hash`, appended to `RUN_LIST_COLUMNS`.
  - The dashboard relabels the run list in French (p6-followups:11) with an 8-character "Empreinte".
  - It hides the `lp_gap` total row (p6/P10 noise item).
- **D12 Numbers:** metrics use `texts.fr_num(x, decimals)`. It uses a narrow no-break space (U+202F) for thousands and a comma for decimals; NaN is shown as "—". Tables keep pandas' default rendering.

## Global Constraints

- **Python and tools:**
  - Python only in Docker. Use `make <target>` or `docker compose -f docker/docker-compose.yml --env-file .env run --rm --no-deps dev uv run …`.
  - Never run host `python`, `uv` or `pytest`: App Control blocks venvs.
  - make is `/c/Users/bacem/AppData/Local/Microsoft/WinGet/Packages/ezwinports.make_Microsoft.Winget.Source_8wekyb3d8bbwe/bin/make.exe`.
- **Downloads:** Task 1's `make lock` and image builds download Streamlit. Bacem approves that download before Task 1 runs; no other download is allowed.
- **New dependency:** `streamlit` is the only one. It gets one line in `d:/mainy/claude/knowledge/stack-decisions.md`. kaleido stays out (P11).
- **Language:**
  - Every user-facing string is French.
  - Docstrings, comments, `ValueError` texts and identifiers are English.
  - Minimal comments.
  - Type hints and docstrings on public functions.
- **Network and privacy:**
  - The dashboard makes no request outside localhost: no CDN topojson, no usage statistics.
  - Ports stay on 127.0.0.1.
  - No secret in `.streamlit/` (`.streamlit/secrets.toml` is git-ignored).
- **Data honesty:**
  - No figure in docs or UI text that was not measured, or derived and labelled [C].
  - Replayed weather is never presented as observed (spec §8).
  - The limits of spec §12 are shown.
- **No AI attribution** in commits, docs or code. `.claude/` is never committed.
- **`make test-int`** wipes the 28 saved runs. Run it once in this phase (Task 4), then regenerate with `make pareto SCENARIO=calm ARGS="--comfort --save"` and `make pareto SCENARIO=mistral_2025_03 ARGS="--comfort --save"`; `make compare ARGS="--list"` must list 28 runs again.
- **Before each commit:** `make lint` and `make test` pass. Unit and AppTest tests carry `pytestmark = pytest.mark.unit`.
- **Streamlit's bundled reference docs** are in the container under `/opt/venv/lib/python3.12/site-packages/streamlit/.agents/skills/developing-with-streamlit/` (`SKILL.md` + `references/`). Read the parts you need (navigation, AppTest, caching, Plotly selections) with `docker compose -f docker/docker-compose.yml --env-file .env run --rm --no-deps dev cat <path>`. Do not use APIs that this version marks deprecated.
- **Page tests:** in `tests/unit/test_app_pages.py`, run a page with `AppTest.from_file(str(APP / "views" / f"{name}.py"), default_timeout=60).run()`. An autouse fixture clears `st.cache_data` and `st.cache_resource` before each test. `data.*` functions are patched by module attribute, so `data.py` and the pages call `data.<fn>` and `queries.<fn>` at call time and never bind them with `from … import`.

## Review Focus

1. **No internet at the demo:**
   - The map must still draw land, and no page may request a host other than localhost.
   - Tested by the Task 2 map tests (topojson layers off, a "Terre" trace) and by the Task 7 browser check of the network log.
2. **Neo4j stopped, or running but not seeded:**
   - Every page renders a French message naming `make up` / `make seed`, never a traceback.
   - Ship facts, parameters, equations and sources still show.
   - Tested by the Task 1 shell test, the Task 4 `kg_problem` tests and the "without the graph" page tests of Tasks 4–6.
3. **A choice where M1 finds no route or the windows are infeasible** (e.g. `mistral_2025_03` with H_max 3.0):
   - The French NoRoute / ScheduleInfeasible message shows.
   - The map still shows Hs and the published legs.
   - The alerts page still lists zone alerts.
   - Tested in Tasks 5 and 6.
4. **Saved runs that do not make one clean front or pair:**
   - none for the scenario: an info message naming the `make` command;
   - two fronts with different `params_hash`: one front at a time, never mixed;
   - two runs with different legs: the French error.
   - Tested in Tasks 5 and 6.
5. **Stale or slow M3:**
   - M3 runs only on the button.
   - Changing the scenario or H_max after a click hides the old results until the next click, and they are never shown under the new inputs.
   - A weather window error shows "Météo hors de la fenêtre du scénario : …".
   - Tested in Task 6.

---

### Task 1: Streamlit runtime, `make app`, app shell with six pages

**Files:**
- Modify:
  - `pyproject.toml`
  - `uv.lock` (via `make lock`)
  - `docker/Dockerfile` (stage `app`)
  - `docker/docker-compose.yml` (service `app`)
  - `Makefile` (`app`, `down`)
  - `.gitignore` (`.streamlit/secrets.toml`)
  - `README.md` (one Quickstart line: `make app` → http://localhost:8501)
  - `d:/mainy/claude/knowledge/stack-decisions.md` (one entry)
- Create:
  - `.streamlit/config.toml`
  - `src/cruise/app/__init__.py`
  - `src/cruise/app/main.py`
  - `src/cruise/app/ui.py`
  - `src/cruise/app/texts.py`
  - `src/cruise/app/views/{ship,map,optimise,compare,alerts,method}.py`
- Test: `tests/unit/test_app_shell.py`

**Interfaces:**
- **Produces:**
  - `texts.PageSpec(NamedTuple)` with fields `path: str, title: str, icon: str`.
  - `texts.PAGES: tuple[PageSpec, ...]`, in spec order:

    | path | title | icon |
    |---|---|---|
    | `views/ship.py` | "Fiche navire" | `:material/directions_boat:` |
    | `views/map.py` | "Carte & itinéraire" | `:material/map:` |
    | `views/optimise.py` | "Optimisation & Pareto" | `:material/tune:` |
    | `views/compare.py` | "Scénarios comparés" | `:material/compare_arrows:` |
    | `views/alerts.py` | "Alertes & conformité" | `:material/warning:` |
    | `views/method.py` | "Méthode & sources" | `:material/menu_book:` |

  - `texts.SCENARIO_LABELS: dict[str, str]`:
    - `"calm"`: "Calme (synthétique)"
    - `"jul_2025"`: "Juillet 2025 (rejeu)"
    - `"mistral_2025_03"`: "Mistral 28–31/03/2025 (rejeu)"
  - `texts.EGCS_LABELS = {"hybrid": "Hybride", "open_loop": "Boucle ouverte"}`.
  - `texts.SIDEBAR_NOTE = "Résultats de modèle sous hypothèses : voir « Méthode & sources »."`
  - `ui.Choice(NamedTuple)` with fields `scenario: str, h_max_m: float, egcs: str`; `ui.DEFAULT_CHOICE = Choice("calm", 5.0, "hybrid")`.
  - `ui.sidebar() -> Choice`: draws the D3 widgets with their keys and `SIDEBAR_NOTE` as a caption.
  - `ui.choice() -> Choice`: reads `st.session_state`, with defaults.

- [ ] **Step 1: Get the download approved, then lock and build.** Add `"streamlit>=1.57"` to `dependencies` and run `make lock`, then `make build`. Expected: `uv.lock` gains `streamlit`. Record the resolved version in the report. If the lock cannot resolve against pandas 3.1 / numpy 2.5, stop and report BLOCKED with the resolver output.

- [ ] **Step 2: Write the failing tests** in `tests/unit/test_app_shell.py`:

```python
MAIN = Path(__file__).resolve().parents[2] / "src/cruise/app/main.py"

def test_scenario_labels_cover_the_frozen_scenarios():
    assert set(SCENARIO_LABELS) == set(load_scenarios())

def test_default_choice():
    assert DEFAULT_CHOICE.scenario == "calm"
    assert DEFAULT_CHOICE.h_max_m == load_parameters()["h_safe_m"].value
    assert DEFAULT_CHOICE.egcs == load_config()["routing"]["egcs_mode"]
    assert set(EGCS_LABELS) == {"hybrid", "open_loop"}

def test_six_pages_in_spec_order():
    assert [p.title for p in PAGES] == [
        "Fiche navire", "Carte & itinéraire", "Optimisation & Pareto",
        "Scénarios comparés", "Alertes & conformité", "Méthode & sources",
    ]
    assert all((MAIN.parent / p.path).is_file() for p in PAGES)

def test_app_starts_on_the_ship_page_even_without_neo4j(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("Neo4j injoignable")
    monkeypatch.setattr("cruise.kg.driver.get_driver", down)
    at = AppTest.from_file(str(MAIN), default_timeout=60).run()
    assert not at.exception
    assert at.title[0].value == "Fiche navire"
    assert at.sidebar.selectbox(key="scenario").value == "calm"
    assert at.sidebar.number_input(key="h_max_m").value == 5.0
    assert at.sidebar.selectbox(key="egcs").value == "hybrid"
```

- [ ] **Step 3: Run them to verify they fail.** Run `docker compose -f docker/docker-compose.yml --env-file .env run --rm --no-deps dev uv run pytest tests/unit/test_app_shell.py -v`. Expected: FAIL (`cruise.app` missing).

- [ ] **Step 4: Implement the shell.**
  - `main.py`: `st.set_page_config(page_title="Aide à la décision — MSC Meraviglia", page_icon=":material/sailing:", layout="wide")`, then `ui.sidebar()`, then `st.navigation([st.Page(p.path, title=p.title, icon=p.icon, default=(i == 0)) for i, p in enumerate(PAGES)]).run()`.
  - Each view at this stage is `st.title(<its title>)` plus `st.caption("Page en construction.")`; later tasks replace them.
  - Selectbox `format_func`s use `SCENARIO_LABELS` / `EGCS_LABELS`.

- [ ] **Step 5: Docker and Make.**
  - Dockerfile `app` stage: add `COPY scenarios/ ./scenarios/` and `COPY .streamlit/ ./.streamlit/`, `EXPOSE 8501`, and `CMD ["uv", "run", "--no-sync", "streamlit", "run", "src/cruise/app/main.py"]`.
  - Compose `app` service: add `ports: ["127.0.0.1:8501:8501"]`, `volumes: [..:/app]`, `working_dir: /app` and a healthcheck: `["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"]`, interval 10s, timeout 5s, retries 6, start_period 20s.
  - Makefile:
    - `app:  ## dashboard on http://localhost:8501 (after make up and make seed)` runs `$(DC) --profile app up -d --build --wait app`, then echoes the URL.
    - `down` becomes `$(DC) --profile app down`.
  - `.streamlit/config.toml` holds the D1 keys.

- [ ] **Step 6: Run the tests and the server.**
  - Run `make test`. Expected: all unit tests pass (494 + 4).
  - Run `make up`, then `make app`, then `curl -s http://localhost:8501/_stcore/health`. Expected: `ok`.
  - Then `make down`.

- [ ] **Step 7: Housekeeping and commit.**
  - Add a stack-decisions entry. Title: `## Streamlit for the cruise-kg-or dashboard — 2026-12-17`. Body: Source: cruise-kg-or; spec §7 choice; multipage French UI with `AppTest` for page tests; runs in Docker on 127.0.0.1:8501 with usage stats off; Dash/Shiny rejected (more code).
  - Run `make lint`.
  - `git commit -m "feat: Streamlit dashboard shell — make app, six French pages, shared sidebar"`.

---

### Task 2: Offline maps — land from the seed polygon, routes map, colourbar on the left

**Files:**
- Modify: `src/cruise/viz/maps.py`
- Test: `tests/unit/test_maps.py`

**Interfaces:**
- **Consumes:** the conftest fixtures `scen`, `published_legs`, `land`, `zones`.
- **Produces:**
  - `hs_map(snap, hour_from_t0, legs, zones=None, routes=None, land: BaseGeometry | None = None) -> go.Figure`:
    - With `land`, the first trace is "Terre", followed by the existing order.
    - Without it, the traces and geos are unchanged except the colourbar position.
  - `routes_map(series: dict[str, list[LineString]], ports: pd.DataFrame, land: BaseGeometry) -> go.Figure`:
    - Traces in order: "Terre", one `lines` trace per series key (legs joined with `None`, colours cycling through `("black", "darkorange", "royalblue", "seagreen")`), then "Ports" (`markers+text`, `text` = `ports["id"]`, hover = `ports["name"]`).
    - `ports` has the columns `id, name, lat, lon` of `load_ports()`.
    - Geos as in D8, with the bbox from `sea_graph.bbox`.
  - Private `_land_trace(land) -> go.Scattergeo` and `_offline_geos(fig) -> None`, shared by both.

- [ ] **Step 1: Write the failing tests**:

```python
def test_land_is_drawn_from_the_seed_polygon(scen, published_legs, land):
    fig = hs_map(scen["calm"], 9, published_legs, land=land)
    assert fig.data[0].name == "Terre" and fig.data[0].fill == "toself"
    assert None in list(fig.data[0].lon)          # several polygons in one trace
    geo = fig.layout.geo
    assert not any([geo.showland, geo.showocean, geo.showcoastlines,
                    geo.showcountries, geo.showlakes, geo.showrivers])

def test_without_land_the_cli_map_keeps_its_layers(scen, published_legs):
    fig = hs_map(scen["calm"], 9, published_legs)
    assert fig.data[0].name == "Hs (m)" and fig.layout.geo.showland is True

def test_colourbar_sits_left_of_the_map(scen, published_legs):
    assert hs_map(scen["calm"], 9, published_legs).data[0].marker.colorbar.x < 0

def test_routes_map_one_trace_per_series(published_legs, land):
    ports = load_ports()
    fig = routes_map({"Publié": published_legs, "Optimisé": published_legs}, ports, land)
    assert [t.name for t in fig.data] == ["Terre", "Publié", "Optimisé", "Ports"]
    assert list(fig.data[-1].text) == ports["id"].tolist()
    assert fig.layout.geo.showland is False
```

- [ ] **Step 2: Run them to verify they fail.** Run `… uv run pytest tests/unit/test_maps.py -v`. Expected: the 4 new tests FAIL (`land` keyword, `routes_map` missing, colourbar x None).

- [ ] **Step 3: Implement it** following D8. Existing `test_maps.py` tests keep passing; update an existing assertion only if it pinned the colourbar position.

- [ ] **Step 4: Verify.** Run `make test` and `make lint`. Expected: all pass.

- [ ] **Step 5: Commit.** `git commit -m "feat: offline map land from the seed polygon, routes map, colourbar left of the map"`.

---

### Task 3: M3 recovery callable without the CLI

**Files:**
- Modify: `src/cruise/models/recover.py`
- Create: `tests/recovery_fakes.py`
- Test: `tests/unit/test_recover.py`

**Interfaces:**
- **Consumes:** `m2_context`, `EvalEnv`, `storm_situations`, `closure_situations`, `conflict_situations`, `generate_options`, `substitute_candidates`, `evaluate_option`, `choose` (P8). `Driver` from neo4j.
- **Produces:**
  - `SolvedSituation(NamedTuple)` with fields `situation: Situation, port: str, others_closed: list[str], results: list[OptionResult], chosen: OptionResult | None`.
  - `RecoveryRun(NamedTuple)` with fields `calls: list[PortCall], found: list[Situation], solved: list[SolvedSituation]`. Here `calls` are the base calls (`base_calls`) that the situations index.
  - `recover_run(c: M2Context, driver: Driver, *, closed: Sequence[str], situations: Sequence[str], step_min: float | None = None, w_eur_per_h: float | None = None) -> RecoveryRun`:
    - It covers everything `main` does between building the env and printing: storm detection only when `"STORM_LEG"` is requested, then closures, then conflicts, then options and evaluation for each requested situation.
    - `step_min` defaults to `cfg["dag"]["step_min"]`; `w_eur_per_h` defaults to the `shore_value_eur_per_h` parameter.
    - It raises `SnapshotError` from storm detection.
    - It never closes `driver`.
    - Queries are imported inside the function, as `main` does.
  - `situation_table(run: RecoveryRun, requested: Sequence[str]) -> pd.DataFrame`, with columns `SITUATION_COLUMNS` and "Traitée" = "oui"/"non".
  - `option_table(results, chosen) -> pd.DataFrame` and `schedule_table(result) -> pd.DataFrame` are the public renames of `_option_table` / `_schedule_table`.
  - Constants `NOTHING_WITH_STORMS = "Aucune situation à traiter : le plan publié reste faisable sous ces hypothèses."` and `NOTHING_REQUESTED = "Aucune des situations demandées n'est détectée."`.
  - `main` keeps its validation (exit 2), its notes and its printed output byte for byte, and calls `recover_run`.
  - `tests/recovery_fakes.py` holds `fake_result(option, status, total=math.nan, flags=()) -> OptionResult`, moved from `test_recover.py`'s `_result` (with `_dag` and `_routes`). Its six routes gain `line=LineString([(5.36, 43.30), (2.17, 41.37)])` next to `nm=100.0`, so pages can draw them.

- [ ] **Step 1: Move the fakes and write the failing tests.** `test_recover.py` imports `fake_result` and reuses `_setup`. New tests:

```python
def _ctx():
    return m2_context(["calm"], "t", "t")

def test_recover_run_solves_the_requested_closure(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, feasible={"skip_call": 500.0, "substitute_call": 400.0})
    from cruise.kg.driver import get_driver
    run = recover_run(_ctx(), get_driver(), closed=["BCN"], situations=["PORT_CLOSED"])
    assert [s.rule_id for s in run.found] == ["PORT_CLOSED", "DRAFT_CONFLICT"]
    assert [s.situation.rule_id for s in run.solved] == ["PORT_CLOSED"]
    solved = run.solved[0]
    assert solved.port == "BCN" and solved.others_closed == []
    assert {"skip_call", "substitute_call"} <= {r.option.model_edit for r in solved.results}
    assert solved.chosen.option.model_edit == "substitute_call"
    assert situation_table(run, ["PORT_CLOSED"])["Traitée"].tolist() == ["oui", "non"]

def test_recover_run_notes_the_other_closed_ports(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    from cruise.kg.driver import get_driver
    run = recover_run(_ctx(), get_driver(), closed=["BCN", "NAP"], situations=["PORT_CLOSED"])
    assert [s.others_closed for s in run.solved] == [["NAP"], ["BCN"]]

def test_recover_run_lets_snapshot_errors_through(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    def boom(*a):
        raise SnapshotError("hour 200 outside the snapshot window")
    monkeypatch.setattr("cruise.models.recover.storm_situations", boom)
    from cruise.kg.driver import get_driver
    with pytest.raises(SnapshotError):
        recover_run(_ctx(), get_driver(), closed=[], situations=["STORM_LEG"])
```

- [ ] **Step 2: Run them to verify they fail.** Run `… uv run pytest tests/unit/test_recover.py -v`. Expected: the 3 new tests FAIL (`recover_run` missing); the existing ones pass.

- [ ] **Step 3: Implement the extraction.** `main` prints exactly what it printed before and writes the same CSVs.

- [ ] **Step 4: Verify.** Run `make test` and `make lint`. Expected: all pass, with every existing `test_recover.py` test unchanged apart from its imports.

- [ ] **Step 5: Commit.** `git commit -m "refactor: recover_run — M3 recovery callable without the CLI"`.

---

### Task 4: Data layer, badges, Fiche navire and Méthode & sources

**Files:**
- Modify:
  - `src/cruise/kg/queries.py` (`is_seeded`)
  - `src/cruise/kg/runs.py` (`list_runs` + `params_hash`)
  - `src/cruise/app/texts.py`
  - `src/cruise/app/ui.py`
  - `src/cruise/app/views/ship.py`
  - `src/cruise/app/views/method.py`
  - `tests/unit/test_compare_cli.py` (only if it builds a run list without the new column)
- Create:
  - `src/cruise/app/data.py`
  - `src/cruise/app/badges.py`
- Test:
  - `tests/unit/test_app_badges.py`
  - `tests/unit/test_app_texts.py`
  - `tests/unit/test_app_data.py`
  - `tests/unit/test_app_pages.py`
  - `tests/integration/test_queries.py`
  - `tests/integration/test_runs.py`

**Interfaces:**
- **Consumes:**
  - `load_parameters`, `Param`, `load_sources`, `load_ship`, `Ship`;
  - `compatible_ports`, `provenance`, `PROVENANCE_KEYS`, `TOTAL_KEYS`, `TOTAL_LABELS`;
  - `ATTRIBUTION` (`weather.snapshot`);
  - `COMPAT_2026` (`tests/constants.py`).
- **Produces:**
  - **`queries.is_seeded(driver: Driver, imo: int) -> bool`**: true when a `Ship {imo}` node exists.
  - **`runs.RUN_LIST_COLUMNS`** ends with `"params_hash"`, and `list_runs` returns it.
  - **`badges`:**
    - `STATUS_ORDER = ("verified", "calculated", "assumed")`
    - `STATUS_LABELS = {"verified": "vérifié", "calculated": "calculé", "assumed": "hypothèse"}`
    - `STATUS_COLORS = {"verified": "green", "calculated": "blue", "assumed": "orange"}`
    - `weakest(statuses: Iterable[str]) -> str` (ValueError on an unknown status)
    - `KPI_PARAMS: dict[str, tuple[str, ...]]`:
      - `"nm": ()`
      - `"fuel_t": ("k_prop", "n_exp", "p_hotel_mw", "sfoc_t_per_mwh")`
      - `"co2_t"`: fuel_t's + `("cf_hfo", "cf_lfo", "cf_mgo")`
      - `"fuel_eur"`: fuel_t's + `("price_ifo380_usd", "price_vlsfo_usd", "price_mgo_usd", "usd_per_eur")`
      - `"ets_eur"`: co2_t's + `("eua_eur",)`
      - `"total_eur"`: the union of fuel_eur's and ets_eur's + `("shore_value_eur_per_h",)`, without duplicates, in first-seen order
      - `"ashore_h": ("window_tol_h", "v_min_kn")`
      - `"exposure_h": ("h_comf_m",)`
      - `"max_hs_m": ("h_safe_m", "w_safe_kn")`
    - `kpi_status(kpi: str, params: dict[str, Param]) -> str`
    - `PARAMETER_COLUMNS = ["Paramètre", "Valeur", "Unité", "Statut", "Incertitude", "Source", "Date de référence"]`
    - `parameter_table(params, sources: pd.DataFrame) -> pd.DataFrame`: Statut is the French label; Source is the source's `title`.
    - `KPI_PROVENANCE_COLUMNS = ["Indicateur", "Statut", "Paramètre", "Valeur", "Unité", "Statut du paramètre", "Source"]`
    - `kpi_provenance(params, sources) -> pd.DataFrame`: one row per (KPI, parameter); Indicateur = `TOTAL_LABELS[kpi]`.
  - **`texts`:**
    - `fr_num(x: float, decimals: int = 0) -> str` (D12).
    - `LIMITS`: the 5 spec §12 limits, one sentence each, in that order, ending with a period.
    - `LEADS`: the 4 spec §12 "Pistes".
    - `METHOD_COLUMNS = ["Composant", "Chapitre", "Méthode enseignée", "Extension externe", "Justification"]`.
    - `METHOD_ROWS`: the 14 rows of the spec §10 table, verbatim, with `$…$` math kept.
    - `Equation(NamedTuple)` with fields `title, chapter, latex`.
    - `EQUATIONS`: 9 entries, LaTeX copied from spec §4/§6:
      1. M1 coût d'arc (Ch7)
      2. carburant de propulsion f_k(t) (Ch1)
      3. coupe tangente (Ch1)
      4. objectif M2-PL (Ch1)
      5. contraintes M2-PL (Ch1, Ch6)
      6. sensibilité z*(b+t) (Ch5)
      7. ε-contrainte (Ch5)
      8. arcs de M2-DAG (Ch7)
      9. M3 choix lexicographique, `\text{sécurité} \succ \text{conformité} \succ \text{escales perdues} \succ \text{escales changées} \succ \text{coût}`
    - `SHIP_FACTS: dict[str, str]`:
      - `loa_m`: "Longueur hors-tout (m)"
      - `beam_m`: "Largeur (m)"
      - `draft_m`: "Tirant d'eau (m)"
      - `gt`: "Jauge brute (GT)"
      - `pax_double`: "Passagers (occupation double)"
      - `pax_max`: "Passagers (maximum)"
      - `v_service_kn`: "Vitesse de service (kn)"
      - `v_max_kn`: "Vitesse maximale (kn)"
    - `ENERGY_PARAMS = ("k_prop", "n_exp", "p_hotel_mw", "sfoc_t_per_mwh")`.
    - `COMPAT_LABELS: dict[str, str]`, keyed by the Q1 columns:
      - `port_id`: "Port"
      - `name`: "Nom"
      - `ok_conservative`: "Compatible (prudent)"
      - `ok_optimistic`: "Compatible (optimiste)"
      - `conflict`: "Sources contradictoires"
      - `reason`: "Motif"
      - `ships_per_day`: "Navires/jour max"
    - `PROVENANCE_LABELS`, keyed by `PROVENANCE_KEYS`: Ship "Navire", Port "Port", PortConstraint "Contrainte portuaire", Regulation "Réglementation", Route "Route", Leg "Leg".
    - `PROVENANCE_DEFAULTS = {"Ship": "9760512", "Port": "LGO", "Regulation": "EU_ETS", "Route": "MSC-MERAVIGLIA-2026-07-20"}`.
    - `KG_HINT = " — lancez `make up` puis `make seed`."` and `KG_EMPTY = "Graphe de connaissances vide : lancez `make seed`."`.
    - `REPLAY_NOTE = "Les scénarios « rejeu » appliquent des champs météo de 2025 aux dates de la croisière : ce ne sont pas des conditions observées pendant cette croisière."`
  - **`data`** (Streamlit caches; every model or KG call goes through these):
    - `driver() -> Driver` (`cache_resource`)
    - `kg_problem() -> str | None` (D9; not cached)
    - `params() -> dict[str, Param]`
    - `sources() -> pd.DataFrame`
    - `ship() -> Ship`
    - `compatible_ports() -> pd.DataFrame` (`cache_data(ttl=60)`, Q1 with `cfg["ship"]["imo"]`, `cfg["ukc"]["min_m"]`)
    - `provenance(label: str, value: str) -> list[dict]` (converts `value` to `int` for Ship)
  - **`ui`:**
    - `kpi(label: str, value: str, status: str, delta: str | None = None) -> None`: `st.metric`, then `st.badge(STATUS_LABELS[status], color=STATUS_COLORS[status])`.
    - `stop_on_kg_problem() -> None`: shows `kg_problem()` with `st.error` and calls `st.stop()`.

- [ ] **Step 1: Write the failing unit tests.**
  - `test_app_badges.py`:
    - `weakest(["verified", "assumed", "calculated"]) == "assumed"`; `weakest(["verified"]) == "verified"`; `weakest(["guessed"])` raises ValueError.
    - `set(KPI_PARAMS) == set(TOTAL_KEYS) - {"lp_gap"}`, and every listed name is in `load_parameters()`.
    - `kpi_status`: `"nm"` → "calculated", `"fuel_t"` → "assumed", `"total_eur"` → "assumed".
    - `parameter_table`:
      - `len(df) == len(load_parameters())`;
      - `df.set_index("Paramètre").loc["k_prop", "Statut"] == "calculé"`;
      - `set(df["Statut"]) <= {"vérifié", "calculé", "hypothèse"}`;
      - `df["Source"].isin(load_sources()["title"]).all()`.
    - `kpi_provenance`: `len(df) == sum(len(v) for v in KPI_PARAMS.values())`; columns == `KPI_PROVENANCE_COLUMNS`.
  - `test_app_texts.py`:
    - `fr_num(611890.45, 2) == "611\u202f890,45"`; `fr_num(0.0) == "0"`; `fr_num(-1234.5, 1) == "-1\u202f234,5"`; `fr_num(float("nan")) == "—"`.
    - `len(LIMITS) == 5`, `len(LEADS) == 4`, `len(METHOD_ROWS) == 14` with 5 cells each; `METHOD_ROWS[0][:2] == ("Formulation de M2", "Ch1")`.
    - `len(EQUATIONS) == 9` with non-empty LaTeX.
    - `set(COMPAT_LABELS) == set(COMPAT_2026.columns)`; `set(PROVENANCE_LABELS) == set(PROVENANCE_KEYS)`.
  - `test_app_data.py` (clear `st.cache_resource` first):
    - With `cruise.kg.driver.get_driver` raising `RuntimeError("Neo4j injoignable sur bolt://neo4j:7687")`, `kg_problem()` contains that text and "make up".
    - With `get_driver` returning `object()` and `cruise.kg.queries.is_seeded` returning False, `kg_problem() == KG_EMPTY`.
    - With True, it returns None.

- [ ] **Step 2: Write the failing page tests** in `tests/unit/test_app_pages.py`:

```python
def test_ship_page_with_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: None)
    monkeypatch.setattr("cruise.app.data.compatible_ports", lambda: COMPAT_2026)
    at = run_page("ship")
    assert not at.exception and at.title[0].value == "Fiche navire"
    assert len(at.metric) == len(SHIP_FACTS) + len(ENERGY_PARAMS)
    assert any("LGO" in w.value for w in at.warning)      # La Goulette draft conflict

def test_ship_page_without_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: "Neo4j injoignable" + KG_HINT)
    at = run_page("ship")
    assert not at.exception and "make up" in at.error[0].value
    assert len(at.metric) == len(SHIP_FACTS) + len(ENERGY_PARAMS)

def test_method_page(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: None)
    monkeypatch.setattr("cruise.app.data.provenance", lambda *a: [
        {"id": "BV", "title": "Bureau Veritas", "publisher": "BV",
         "url": "https://example.org", "retrieved": "2026-11-27"}])
    at = run_page("method")
    assert not at.exception and len(at.latex) == len(EQUATIONS)

def test_method_page_without_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: "Neo4j injoignable" + KG_HINT)
    at = run_page("method")
    assert not at.exception and len(at.latex) == len(EQUATIONS)
    assert any("make up" in e.value for e in at.error)
```

- [ ] **Step 3: Write the integration tests.**
  - `test_is_seeded`: `seeded` fixture → `is_seeded(driver, 9760512)` is True.
  - `test_is_not_seeded_on_an_empty_graph`: False after a wipe. Put it in the integration module whose tests run on a wiped graph; read how `clean_db` is used to pick it.
  - In `test_runs.py`: the listed row of a saved run has `params_hash == rec.params_hash`.

- [ ] **Step 4: Run the unit tests to verify they fail.** Run `… uv run pytest tests/unit/test_app_badges.py tests/unit/test_app_texts.py tests/unit/test_app_data.py tests/unit/test_app_pages.py -v`. Expected: FAIL (modules missing).

- [ ] **Step 5: Implement.**
  - The ship page shows:
    1. title and caption "MSC Meraviglia — IMO 9760512", read from `data.ship()`;
    2. "Caractéristiques": one `ui.kpi` per `SHIP_FACTS` item, status "verified", then the EGCS and shore-power facts and the ship's source titles as text;
    3. "Modèle énergétique": one `ui.kpi` per `ENERGY_PARAMS` item, with its value, unit and own status;
    4. "Ports compatibles (Q1)": if `kg_problem()`, `st.error`; otherwise the Q1 table relabelled with `COMPAT_LABELS`, and one `st.warning(f"Sources contradictoires pour {name} ({port_id}) : {reason}")` per conflict row.
  - The method page shows, in order:
    1. "Limites", with `LIMITS` and then "Pistes" with `LEADS`;
    2. "Modèles et chapitres du cours" (`METHOD_ROWS`);
    3. "Équations": for each, a bold title with its chapter, then `st.latex`;
    4. "Indicateurs et hypothèses" (`kpi_provenance`);
    5. "Paramètres" (`parameter_table`);
    6. "Sources": the seed sources table, with `url` as a link column;
    7. "Météo": `ATTRIBUTION` and `REPLAY_NOTE`;
    8. "Provenance (Q7)": a selectbox over `PROVENANCE_LABELS` plus a text input defaulting to `PROVENANCE_DEFAULTS.get(label, "")`. If `kg_problem()`, `st.error`. Otherwise the source rows, or `st.info("Aucune source reliée à ce nœud.")`.

- [ ] **Step 6: Run the unit tests, then the one integration run of the phase.**
  - Run `make test`. Expected: all pass.
  - Run `make up`, then `make test-int`. Expected: all pass (67 + 3 new).
  - Then `make seed`, `make pareto SCENARIO=calm ARGS="--comfort --save"`, `make pareto SCENARIO=mistral_2025_03 ARGS="--comfort --save"`, `make compare ARGS="--list"`. Expected: 28 runs, with the new `params_hash` column.

- [ ] **Step 7: Commit.** `git commit -m "feat: dashboard data layer, KPI badges, ship card and method & sources pages"`.

---

### Task 5: Carte & itinéraire and Optimisation & Pareto

**Files:**
- Create: `src/cruise/app/model.py`
- Modify:
  - `src/cruise/app/data.py`
  - `src/cruise/app/texts.py`
  - `src/cruise/app/ui.py`
  - `src/cruise/app/views/map.py`
  - `src/cruise/app/views/optimise.py`
- Test: `tests/unit/test_app_model.py`, `tests/unit/test_app_pages.py`

**Interfaces:**
- **Consumes:**
  - `m2_context`, `plan_with`, `M2Context`, `CruisePlan`;
  - `m2_totals_table`, `m2_legs_table`, `m2_calls_table`, `hour_value_table`, `HOUR_LEGEND`, `m2_warnings`;
  - `solve_schedule`, `evaluate_schedule`, `Schedule`, `ScheduleCost`;
  - `published_legs`, `hs_map` (Task 2), `load_land`, `index_at`, `SnapshotError`, `NoRoute`, `ScheduleInfeasible`;
  - `list_runs`, `load_run`, `RunRecord`, `RUN_LIST_COLUMNS` (Task 4), `ui.kpi`, `badges.kpi_status`, `fr_num`.
- **Produces:**
  - **`model`:**
    - `hour_window(snap: WeatherSnapshot) -> tuple[int, int]`: the first and last integer hour from T0 that `index_at` accepts.
    - `resolve_lp(plan: CruisePlan, *, eua_eur: float, shore_value_eur_per_h: float) -> tuple[Schedule, ScheduleCost]` (D5).
    - `pareto_fronts(runs: pd.DataFrame, scenario: str) -> dict[str, pd.DataFrame]`: keyed by `params_hash[:8]`, holding the `kind == "pareto"` rows of the scenario sorted by `ashore_h`. `{}` when there are none.
    - `RUN_LEG_COLUMNS = ["Leg", "De", "À", "Distance (nm)", "Départ (h)", "Arrivée (h)", "Vitesse (kn)", "Carburant (t)", "CO₂ (t)", "Coût (€)", "Part ETS", "Hs max (m)", "Dans les limites"]`.
    - `run_legs_table(rec: RunRecord) -> pd.DataFrame`.
  - **`data`:**
    - `context(scenario: str, egcs: str) -> M2Context`
    - `plan(scenario: str, egcs: str, h_max_m: float) -> CruisePlan`
    - `published_lines(scenario: str, egcs: str) -> list[LineString]`, which is `published_legs(c.router.graph, c.calls, c.zones)`
    - `land() -> BaseGeometry` (simplified, D8)
    - `runs() -> pd.DataFrame` (`cache_data(ttl=30)`)
    - `run(run_id: str) -> RunRecord`
  - **`ui.plan_or_error(choice: Choice) -> CruisePlan | None`:** returns `data.plan(choice.scenario, choice.egcs, choice.h_max_m)`. Otherwise it shows `st.error` with `NO_ROUTE.format(exc)` or `INFEASIBLE.format(exc)` and returns None.
  - **`texts`:**
    - `NO_ROUTE = "Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : {}"`
    - `INFEASIBLE = "M2 : aucun horaire ne respecte les fenêtres : {}"`
    - `NO_FRONT = "Aucun front enregistré pour ce scénario : lancez `make pareto SCENARIO={} ARGS=\"--save\"`."`
    - `FIXED_ROUTES = "Routes M1 figées au plan de base : seule la PL M2 est re-résolue."`
    - `WEIGHTED_SUM = "Somme pondérée : elle ne trouve que les points supportés du front (Das & Dennis, 1997). Le front exact est celui de l'ε-contrainte ci-dessous."`
    - `HIGHS_DUALS = "Duals de la PL résolue par HiGHS (SciPy), pas par le simplexe maison."`

- [ ] **Step 1: Write the failing model tests** in `tests/unit/test_app_model.py` (fixtures `scen`, `calm_plan`, `params`, `calm_rec`):

```python
def test_hour_window_matches_index_at(scen):
    for snap in scen.values():
        lo, hi = hour_window(snap)
        assert index_at(snap, lo) == 0 and index_at(snap, hi) == len(snap.times) - 1
        for h in (lo - 1, hi + 1):
            with pytest.raises(SnapshotError):
                index_at(snap, h)

def test_resolve_lp_reproduces_the_base_plan(calm_plan, params):
    _, cost = resolve_lp(calm_plan, eua_eur=params["eua_eur"].value,
                         shore_value_eur_per_h=params["shore_value_eur_per_h"].value)
    assert cost.total_eur == pytest.approx(calm_plan.optimised.total_eur, abs=0.01)

def test_resolve_lp_without_carbon_price(calm_plan):
    _, cost = resolve_lp(calm_plan, eua_eur=0.0, shore_value_eur_per_h=0.0)
    assert cost.ets_eur == pytest.approx(0.0, abs=1e-6)
    assert cost.total_eur < calm_plan.optimised.total_eur

def test_resolve_lp_higher_carbon_price(calm_plan):
    _, cost = resolve_lp(calm_plan, eua_eur=150.0, shore_value_eur_per_h=0.0)
    assert cost.ets_eur > calm_plan.optimised.ets_eur

def test_resolve_lp_values_time_ashore(calm_plan):
    _, cost = resolve_lp(calm_plan, eua_eur=90.0, shore_value_eur_per_h=5000.0)
    assert cost.ashore_h >= calm_plan.optimised.ashore_h - 1e-6

def test_pareto_fronts_never_mix_parameter_sets():
    runs = _runs([("pareto", "calm", "aaaa1111x", 50.0), ("pareto", "calm", "aaaa1111x", 49.0),
                  ("pareto", "calm", "bbbb2222y", 49.0), ("optimised", "calm", "aaaa1111x", 49.0),
                  ("pareto", "mistral_2025_03", "aaaa1111x", 49.0)])
    fronts = pareto_fronts(runs, "calm")
    assert sorted(fronts) == ["aaaa1111", "bbbb2222"]
    assert fronts["aaaa1111"]["ashore_h"].tolist() == [49.0, 50.0]
    assert pareto_fronts(runs, "jul_2025") == {}

def test_run_legs_table(calm_rec):
    df = run_legs_table(calm_rec)
    assert list(df.columns) == RUN_LEG_COLUMNS and len(df) == len(calm_rec.legs)
```

  `_runs(rows)` is a local helper that builds a `RUN_LIST_COLUMNS` frame, with unique run ids and the other columns filled.

  If `test_resolve_lp_reproduces_the_base_plan` fails, report the gap. Do not loosen the tolerance: it would mean the plan's schedule was not solved on `plan.problem` with `plan.schedule.taus`.

- [ ] **Step 2: Write the failing page tests.**
  - Add a module fixture `calm_ctx`. It runs `with pytest.MonkeyPatch.context() as mp: fake_kg(mp); yield m2_context(["calm"], "t", "t")`.
  - A helper patches `data.kg_problem` → None, `data.context` → `calm_ctx`, `data.plan` → `calm_plan`, `data.published_lines` → `published_legs`, `data.land` → `land` and `data.runs` → the given frame (empty `RUN_LIST_COLUMNS` by default).
  - Tests:
    - `test_map_page`: no exception; one `plotly_chart`; `at.slider(key="hour")` exists.
    - `test_map_page_when_m1_finds_no_route`: `data.plan` raises `NoRoute("leg 1 (MRS → BCN)")`. Then `at.error[0].value.startswith("Aucune route trouvée par M1")`, and there is still one `plotly_chart`.
    - `test_optimise_page`: no exception; `any("HiGHS" in c.value for c in at.caption)`; `any("make pareto SCENARIO=calm" in i.value for i in at.info)`.
    - `test_optimise_eua_slider_moves_the_ets_cost`: the value of the metric labelled "Coût ETS au curseur (€)" changes after `at.slider(key="eua").set_value(0).run()`.
    - `test_optimise_page_shows_a_saved_front_point`: two pareto runs of `calm` share one hash, and `data.run` returns `calm_rec`. Then `at.selectbox(key="pareto_point")` exists, a metric labelled "Pente duale (€/h)" exists, and there is no exception.

- [ ] **Step 3: Run them to verify they fail.** Expected: FAIL (`cruise.app.model` missing, placeholder pages).

- [ ] **Step 4: Implement.**
  - **Map page:**
    - `ui.stop_on_kg_problem()`.
    - Caption: scenario label · `H_max = … m` · EGCS label.
    - Hour slider key `hour`, bounds from `hour_window`, default `min(max(9, lo), hi)`.
    - Checkboxes key `zones_reg` (default True) and `zones_met` (default False). They choose between `c.zones` and the weather zones (`c.kg_zones` minus `c.zones`).
    - `hs_map(c.snap, hour, data.published_lines(...), zones=…, routes=[r.line for r in plan.routes] if plan else None, land=data.land())`.
    - Below the map: `m2_calls_table` and `m2_legs_table` when the plan exists.
  - **Optimise page:**
    - **"Plan publié vs optimisé (M2-PL)":** one `ui.kpi` each for `total_eur`, `fuel_t`, `co2_t`, `ets_eur`, `ashore_h`, labelled with `TOTAL_LABELS`. The value is M2's, the delta is M2 − publié, and the status is `kpi_status`. Then `m2_totals_table`, `m2_legs_table` in an expander, and one `st.warning` per `m2_warnings` line.
    - **"Valeur d'une heure":** `hour_value_table`, then captions `HOUR_LEGEND` and `HIGHS_DUALS`.
    - **"Sensibilité : prix EUA et valeur d'une heure à terre":**
      - sliders key `eua` and key `w` (D5);
      - `resolve_lp`;
      - metrics "Coût total au curseur (€)", "Coût ETS au curseur (€)", "Carburant au curseur (t)" and "Heures à terre au curseur", each with its badge and its delta vs M2;
      - a table Leg / Vitesse M2 (kn) / Vitesse au curseur (kn);
      - caption `FIXED_ROUTES`, and `st.info(WEIGHTED_SUM)` when `w > 0`.
    - **"Front de Pareto (ε-contrainte, runs enregistrés)":**
      - `pareto_fronts(data.runs(), scenario)`. Empty gives `st.info(NO_FRONT.format(scenario))`. Several give a selectbox key `pareto_front`.
      - A Plotly scatter (lines+markers): x "Heures à terre", y "Coût total (€)", `customdata` = run id, `on_select="rerun"`, `selection_mode="points"`, key `pareto_chart`.
      - The selectbox `pareto_point`, labelled `f"ε = {ashore_h:.2f} h — {fr_num(total_eur)} €"`.
      - The chosen run: `ui.kpi` for `total_eur`, `ashore_h`, `max_hs_m`, plus a metric "Pente duale (€/h)" from `rec.duals.get("ashore")` with status "calculated", and `run_legs_table`.

- [ ] **Step 5: Verify.** Run `make test` and `make lint`. Expected: all pass.

- [ ] **Step 6: Commit.** `git commit -m "feat: map & itinerary and optimisation & Pareto pages — live plan, EUA and shore-value sliders, saved fronts"`.

---

### Task 6: Scénarios comparés and Alertes & conformité (with M3)

**Files:**
- Modify:
  - `src/cruise/app/model.py`
  - `src/cruise/app/data.py`
  - `src/cruise/app/texts.py`
  - `src/cruise/app/views/compare.py`
  - `src/cruise/app/views/alerts.py`
- Test: `tests/unit/test_app_model.py`, `tests/unit/test_app_pages.py`

**Interfaces:**
- **Consumes:**
  - `compare_runs`, `TOTAL_LABELS`, `routes_map` (Task 2), `load_ports`;
  - `zone_conditions`, `zones_crossed` (Q3), `published_times`;
  - `recover_run`, `RecoveryRun`, `SolvedSituation`, `situation_table`, `option_table`, `schedule_table`, `NOTHING_WITH_STORMS`, `NOTHING_REQUESTED`, `fake_result` (Task 3);
  - `SITUATION_IDS` (`cruise.data.recovery_rules`);
  - `hour_window`, `ui.plan_or_error` (Task 5).
- **Produces:**
  - **`model`:**
    - `RUN_LIST_LABELS`:
      - `run_id`: "Run"
      - `kind`: "Type"
      - `scenario_id`: "Scénario"
      - `total_eur`: "Coût total (€)"
      - `ashore_h`: "Heures à terre"
      - `max_hs_m`: "Hs max (m)"
      - `converged`: "Convergé"
      - `params_hash`: "Empreinte"
    - `KIND_LABELS = {"optimised": "optimisé", "pareto": "Pareto"}`
    - `run_list_fr(runs) -> pd.DataFrame`: "Empreinte" holds the first 8 characters.
    - `leg_lines(rec: RunRecord) -> list[LineString]` (`shapely.wkt.loads` of each leg's `wkt`)
    - `speed_table(a: RunRecord, b: RunRecord) -> pd.DataFrame`, with columns `["Leg", "Vitesse A (kn)", "Vitesse B (kn)", "Écart (kn)"]` (B − A)
    - `drop_lp_gap(totals: pd.DataFrame) -> pd.DataFrame`: drops the row whose first cell is `TOTAL_LABELS["lp_gap"]`
    - `ZONE_ALERT_COLUMNS = ["Zone", "Hs max (m)", "Vent max (kn)", "Rafales max (kn)", "Heures Hs > H_comf", "Alerte"]`
    - `zone_alerts_table(df) -> pd.DataFrame`, built from `zone_conditions` output
    - `cruise_hours(c: M2Context) -> tuple[float, float]`: `(0.0, published final arrival)` clipped to `hour_window(c.snap)`
  - **`data`:**
    - `zones_crossed(scenario: str) -> pd.DataFrame` (Q3 on the published route `cfg["itinerary"]["id"]`)
    - `recovery(scenario: str, egcs: str, h_max_m: float, closed: tuple[str, ...], situations: tuple[str, ...]) -> RecoveryRun` (`cache_resource`; `recover_run(dataclasses.replace(context(...), h_max_m=h_max_m), driver(), …)`)
  - **`texts`:**
    - `SITUATION_LABELS = {"STORM_LEG": "Tempête sur un leg", "PORT_CLOSED": "Port fermé", "DRAFT_CONFLICT": "Conflit de tirant d'eau"}`
    - `NO_RUNS = "Aucun run enregistré : lancez `make schedule SCENARIO=<id> ARGS=\"--save\"` ou `make pareto SCENARIO=<id> ARGS=\"--save\"`."`
    - `DIFFERENT_LEGS = "Ces deux runs n'ont pas les mêmes trajets : comparaison impossible."`
    - `SAME_RUN = "Choisissez deux runs différents."`
    - `M3_PROMPT = "Choisissez les situations et les ports fermés, puis cliquez sur « Évaluer les options »."`
    - `SNAPSHOT = "Météo hors de la fenêtre du scénario : {}"`
    - `CHOICE = "Choix lexicographique (sécurité > conformité > escales > coût) : {} — {} €"`
    - `NO_FEASIBLE = "Aucune option faisable pour cette situation."`
    - `OTHERS_CLOSED = "Les autres ports fermés restent fermés dans chaque option (situations combinées non traitées) : {}"`
    - `UNKNOWN_SCENARIO = "Scénario absent du graphe : relancez `make seed`."`

- [ ] **Step 1: Write the failing model tests.**
  - `run_list_fr`: the columns equal `list(RUN_LIST_LABELS.values())`; `df["Empreinte"].str.len().max() == 8`; `set(df["Type"]) <= {"optimisé", "Pareto"}`.
  - `leg_lines(calm_rec)`: `len == len(calm_rec.legs)`, all `LineString`.
  - `speed_table(calm_rec, b)`, where `b` is `calm_rec` with every `v_kn + 1.0` (`dataclasses.replace`): `df["Écart (kn)"].tolist() == pytest.approx([1.0] * len(calm_rec.legs))`.
  - `drop_lp_gap(compare_runs(calm_rec, calm_rec)["totals"])`: one row fewer, and no `TOTAL_LABELS["lp_gap"]` left.
  - `zone_alerts_table(zone_conditions(scen["mistral_2025_03"], wzones, (0.0, 24.0), params))`: the columns equal `ZONE_ALERT_COLUMNS`.
  - `set(SITUATION_LABELS) == set(SITUATION_IDS)`.

- [ ] **Step 2: Write the failing page tests.**
  - **Compare page:** `data.runs` returns a two-row frame. `data.run` returns `calm_rec`, or `calm_rec` with `run_id` replaced by the second id.
    - `test_compare_page`: no exception; two `plotly_chart`s (map, speeds).
    - `test_compare_page_with_different_legs`: the second run's legs are reversed. Then `DIFFERENT_LEGS == at.error[0].value`.
    - `test_compare_page_without_runs`: an empty frame gives an info equal to `NO_RUNS`.
  - **Alerts page:** patch `data.context`, `data.plan`, `data.published_lines` and `data.land` as in Task 5. Patch `data.zones_crossed` → an empty Q3 frame with its columns, and `data.compatible_ports` → `COMPAT_2026`.
    - `test_alerts_page_waits_for_the_button`: `data.recovery` raises `AssertionError`. The page has no exception and shows an info equal to `M3_PROMPT`.
    - `test_alerts_page_shows_the_choice`: `data.recovery` returns a `RecoveryRun`. Its single `SolvedSituation` is BCN `PORT_CLOSED` with two `fake_result`s, and the feasible substitute is chosen. After `at.multiselect(key="m3_closed").set_value(["BCN"]).run()` and `at.button(key="m3_run").click().run()`, one `success` starts with "Choix lexicographique".
    - `test_alerts_page_reports_a_weather_window_error`: `data.recovery` raises `SnapshotError("hour 200 outside")`. After the click, `at.error` holds `SNAPSHOT.format("hour 200 outside")`.
    - `test_alerts_page_hides_results_after_the_inputs_change`: after a successful click, `at.session_state["h_max_m"] = 4.0` and `.run()`. Then no `success` remains, and the info equals `M3_PROMPT`.
    - `test_alerts_page_when_m1_finds_no_route`: `data.plan` raises NoRoute. The error starts with "Aucune route trouvée par M1", and the zone-alert table still renders (a dataframe with `ZONE_ALERT_COLUMNS`).

- [ ] **Step 3: Run them to verify they fail.** Expected: FAIL.

- [ ] **Step 4: Implement.**
  - **Compare page:**
    - `ui.stop_on_kg_problem()`, then `run_list_fr` in a dataframe.
    - Selectboxes key `run_a` / `run_b`. The defaults are `…:optimised:m2_calm` and `…:optimised:m2_mistral_2025_03` when present, else the first and second rows.
    - `SAME_RUN` info when they are equal.
    - `compare_runs` in a try block; ValueError → `st.error(DIFFERENT_LEGS)`.
    - Tabs "Indicateurs" (`drop_lp_gap(totals)`), "Paramètres", "Legs" and "Duals".
    - `routes_map({f"A : {a}": leg_lines(ra), f"B : {b}": leg_lines(rb)}, ports of the legs, data.land())`.
    - A grouped bar chart from `speed_table`, titled "Vitesse par leg (kn)".
  - **Alerts page:** `ui.stop_on_kg_problem()`, then:
    1. **"Météo par zone":** `zone_alerts_table(zone_conditions(c.snap, weather zones, cruise_hours(c), c.params))`, then one `st.error` / `st.warning` line per "rouge" / "orange" zone. Caption: `REPLAY_NOTE` for replay scenarios.
    2. **"Zones traversées par l'itinéraire publié (Q3)":** `data.zones_crossed(scenario)`; a ValueError → `st.warning(UNKNOWN_SCENARIO)`.
    3. **"Conformité portuaire (Q1)":** the conflict rows as `st.warning` lines (the same text as the ship page).
    4. **"Avertissements du plan":** `ui.plan_or_error`, then `m2_warnings` lines, or `st.success("Aucun avertissement M2.")`.
    5. **"Reprise de planning (M3)":**
       - Controls:
         - multiselect key `m3_situations`, options `SITUATION_IDS` with `SITUATION_LABELS`, default `["STORM_LEG", "PORT_CLOSED"]`;
         - multiselect key `m3_closed`, options = the intermediate call ports of `c.calls`;
         - button key `m3_run`, label "Évaluer les options", type primary.
       - The click stores `(choice, tuple(closed), tuple(situations))` in `st.session_state["m3_request"]`. When the current inputs differ from the stored request, show `st.info(M3_PROMPT)` and nothing else.
       - Otherwise call `data.recovery(...)` inside `st.spinner("Évaluation des options (M1 + M2-DAG)…")`; a `SnapshotError` → `st.error(SNAPSHOT.format(exc))`.
       - Then show `situation_table`. With nothing solved, show `NOTHING_WITH_STORMS` if `"STORM_LEG"` was requested, else `NOTHING_REQUESTED`.
       - For each solved situation:
         - a subheader `f"{SITUATION_LABELS[id]} à {port} : {detail}"`;
         - `OTHERS_CLOSED` when needed;
         - `option_table`;
         - then either `st.success(CHOICE.format(chosen.option.label, fr_num(chosen.total_eur, 2)))`, `ui.kpi` for `total_eur`, `fuel_t`, `co2_t`, `ashore_h`, `max_hs_m`, `exposure_h`, `schedule_table`, and `routes_map({"Publié": published lines, "Option choisie": [r.line for r in chosen.routes]}, …)`;
         - or `st.error(NO_FEASIBLE)`.

- [ ] **Step 5: Verify.** Run `make test` and `make lint`. Expected: all pass.

- [ ] **Step 6: Commit.** `git commit -m "feat: compared scenarios and alerts & compliance pages — run comparison, zone alerts, M3 on demand"`.

---

### Task 7: Docs, follow-ups and the browser demo check

**Files:**
- Modify:
  - `README.md` (new "Dashboard (P9)" section)
  - `docs/data-quality.md` (P9 entry)
  - `docs/superpowers/plans/2026-11-27-p3-followups.md:49`
  - `…/2026-11-29-p5-followups.md:12`
  - `…/2026-12-16-p6-followups.md:7-11`
  - `…/2026-12-17-p7-followups.md:10`
  - `…/2026-12-17-p8-followups.md:7`
- Create: `docs/superpowers/plans/2026-12-17-p9-followups.md`

- [ ] **Step 1 (controller, browser pane — not the implementer): demo walkthrough.**
  - Setup:
    - Check that `.claude/` is git-ignored; if it is not, add `/.claude/` to `.gitignore` in this task's commit.
    - Create `.claude/launch.json` with the config `dashboard`: runtime `docker`, args `compose -f docker/docker-compose.yml --env-file .env --profile app up --build app`, port 8501.
    - Run `make up`, then `preview_start` with `dashboard`.
  - Walk spec §12's demo:
    1. Fiche navire (LGO warning)
    2. Optimisation & Pareto (publié vs optimisé, EUA slider to 0 and 150)
    3. sidebar → Mistral, H_max 4.0
    4. Alertes & conformité (zone alerts, M3 STORM_LEG → choice)
    5. Optimisation & Pareto (click a front point)
    6. Scénarios comparés (calm vs mistral)
    7. Méthode & sources (Q7 for Port LGO)
  - Record in `.superpowers/sdd/2026-12-17-p9-dashboard/walkthrough.md`:
    - each step's result;
    - `read_console_messages` errors;
    - every host in `read_network_requests` other than localhost (expected: none);
    - the seconds from the action to the rendered result, for the first plan load per scenario, a cached rerun, an EUA slider move and the M3 storm evaluation. Read them from tool timestamps and quote them as such.
  - Send the user a screenshot of the map page and of the M3 result.
  - A failure found here goes back to the owning task's fix loop before Step 2.
- [ ] **Step 2: Write the README "Dashboard (P9)" section.**
  - Run line: `make up && make seed && make app` → http://localhost:8501; `make down`.
  - The six pages, one line each.
  - The demo path (the walkthrough order, with control names).
  - What is live vs read from saved runs; the EUA/w sliders hold routes fixed.
  - Offline (no CDN, no telemetry).
  - The badge rule.
  - The measured times from `walkthrough.md`, quoted with how they were measured.
  - The limits, as a pointer to the Méthode page.
- [ ] **Step 3: Write the data-quality P9 entry.**
  - Measured on 2026-12-.. with commit …, from the walkthrough.
  - The badge rule, and why every KPI is at least "calculé" [C].
  - The slider approximation (routes fixed).
  - The front grouping by `params_hash`.
  - The network check result.
  - The times.
  - What was not checked (e.g. other browsers, `--window-tol` variants).
- [ ] **Step 4: Follow-ups.**
  - Mark these done in P9:
    - p3:49 (colourbar left);
    - p5:12 (`nm publié` / `nm M2` read via `m2_legs_table`);
    - p6:11 (French run list);
    - p6:7-10 (display grouped by `params_hash`; the id collision itself stays open);
    - p7:10 and p8:7 (decided: not saved; M3 recomputed on demand).
  - Create `2026-12-17-p9-followups.md` with the final review's deferred minors and anything the walkthrough found that was not fixed.
- [ ] **Step 5: Verify.** Run `make lint`, `make test` and `make check-clean`. Expected: all pass.
- [ ] **Step 6: Commit.** `git commit -m "docs: dashboard — README section, measured demo walkthrough, P9 follow-ups"`.
