# P10 Experiments Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the validation experiments E0–E6 of the spec from one command, `make experiments`, which regenerates every table (CSV + Markdown) and every poster figure (offline HTML) under `outputs/experiments/`, then record the measured results in `docs/experiments.md`.

**Architecture:** A new package `cruise.experiments` holds one module per experiment (`e0` … `e6`), each exposing `run(env) -> ExperimentResult`, plus a shared `common` module (result type, writers, the cached model environment, context rebuilders) and a CLI `python -m cruise.experiments [E0 …]`. Experiments only call the existing models (M1, M2-PL, M2-DAG, ε-constraint, M3) through their public functions; the only model changes are two small hooks (`recover_run(..., compat=)` for the E5 ablation, `recovery.ranked` for the E6 ranking). Figure builders live in a new `cruise.viz.figures` module next to `maps`.

**Tech Stack:** Python 3.12, pandas, numpy, scipy (`stats.kendalltau`), plotly (offline HTML), Neo4j via the existing queries; pytest; Docker Compose; no new dependency.

**Spec:** `docs/superpowers/specs/2026-11-27-cruise-dss-design.md` — §9.1 (E0–E6 table), §9.2 (`make experiments` régénère tableaux et figures), §11 (P10 row: E0–E6, figures, tableaux → figures poster; E1/E3/E5 never cut), §12 (poster figures: carte, Pareto avec pente duale, encadrement PL/DAG, ablation; README results), §8 (parameter ranges, `make experiments`).

## Decisions

- **D1 Package.** `src/cruise/experiments/{__init__,__main__,common,e0,e1,e2,e3,e4,e5,e6}.py`; experiment names are the strings `"E0"` … `"E6"`; module `cruise.experiments.e<N>` exposes `run(env: Env) -> ExperimentResult`.
- **D2 Figures are offline HTML in P10.** `fig.write_html(path, include_plotlyjs=True)`. Static PNG/SVG export (kaleido, which needs a Chromium in the image) is a P11 poster step and a download that needs Bacem's approval; P10 adds no dependency.
- **D3 Outputs.** `outputs/experiments/` (git-ignored by `/outputs/`): `e<N>_<key>.csv` per table, `e<N>_<key>.html` per figure, `e<N>.md` (title, duration, notes, every table as Markdown). Running a subset rewrites only that subset's files. Nothing is committed from `outputs/`; `docs/experiments.md` quotes the measured tables.
- **D4 Environment.** `ExperimentEnv` builds each `M2Context` once per `(scenario, h_max_m)` with `m2.m2_context([scenario, "--h-max", str(h)], …)` and each plan once with `m2.plan_with(c, h)`. Experiments never save runs to Neo4j (`--save` paths untouched), so the `params_hash` follow-up (p6-followups:12) does not apply.
- **D5 Failures are rows.** `NoRoute` and `ScheduleInfeasible` inside an experiment become a table row with a `Statut` column holding the French message; the batch goes on. Any other exception aborts with its traceback, after the experiments already finished have been written.
- **D6 E0** = sea-graph vs Pub. 151 over every published pair, the six itinerary legs (unconstrained graph and M1 calm route), and calm fuel burn at 15 and 21.8 kn against spec §2.2 (≈ 116 and ≈ 232 t/j).
- **D7 E1** = published vs optimised on `calm`, `jul_2025`, `mistral_2025_03` at H_max = `h_safe_m` (5 m): totals, per-leg speeds and sailing hours, LP solve time, and the published baseline re-checked at the published hours (closes p5-followups:11). The calm ε-front with its dual slope is E1's Pareto figure.
- **D8 E2** = the existing `m2_dag.bracket` on `calm` and `mistral_2025_03` with the config grids (`dag.bracket_tangents`, `dag.bracket_steps_min`), plus a figure of the gap to OPT.
- **D9 E3** = `recover_run` on `mistral_2025_03` at H_max = 4.0 m [H] (the only measured value where the storm situation exists, README "M3"), the M1/M2 status over the H_max sweep `[5.0, 4.5, 4.2, 4.0, 3.8, 3.5]`, and a map of the published route against the chosen option's route.
- **D10 E4** = EUA sweep 0–150 €/t step 15 with the routes fixed (LP re-solved with the plan's tangent points, as the dashboard slider does), per-leg speeds with their ETS factor φ, active duals (`active_duals`, the dual not a one-sided slope: p5-followups:18), and full plans for the phase-in years 2024 and 2026. Scrubber mode stays `hybrid`: the Q9 `in_force_from` bug (p5-followups:7) only bites `open_loop` in 2024, which E4 does not run.
- **D11 E5** = three ablations of the KG context on the same pipeline: (a) port filter off — every port compatible — in M3 for a closure of each intermediate call; (b) ETS factor φ uniform at 1.0 on legs and berths; (c) zones off — empty `RoutingContext`. Metrics defined in Task 6.
- **D12 E6** = one-at-a-time perturbations: `k_prop`, `sfoc_t_per_mwh`, `p_hotel_mw` × 0.8 and × 1.2 (spec E6 "±20 %"), `n_exp` ∈ {2.4, 3.5} (its own range in spec §8 and the seed) with `k_prop` recalibrated so the propulsion power at `ship.v_max_kn` (22.7 kn) is unchanged [C]. Metrics: calm published and M2 cost, gain %, and the M3 storm option ranking with Kendall's τ against the base ranking.
- **D13 Sweep values live in config**, under a new `experiments:` block of `conf/config.yaml` (values in Task 1).
- **D14 Results doc.** `docs/experiments.md` (English prose, the French tables as produced) holds, per experiment: conditions, the spec's hypothesis, the measured table, the legitimate conclusion, limits. README gets a short "Experiments (P10)" section and a Commands row.

## Global Constraints

- Python runs only in Docker: `make <target>` or `docker compose -f docker/docker-compose.yml --env-file .env run --rm --no-deps dev uv run …` (below: `$PYTEST` = that prefix + `pytest`). Never run `python`, `python3`, `uv` or `pytest` on the host (App Control blocks host venvs). In Git Bash, prefix docker commands that take container paths with `MSYS_NO_PATHCONV=1`. make: `/c/Users/bacem/AppData/Local/Microsoft/WinGet/Packages/ezwinports.make_Microsoft.Winget.Source_8wekyb3d8bbwe/bin/make.exe`.
- Never run `make test-int` (it wipes the 28 saved runs in Neo4j). `make experiments` needs `make up` and a seeded graph; it does not write to Neo4j.
- No new dependency, no download, no `make lock`.
- Every task ends with `make lint` and `make test` green (unit suite; 575 passed at the start of P10).
- Commit messages: conventional prefix, English, no AI attribution, no `Co-Authored-By` line.
- User-facing strings (table headers, figure titles and axes, CLI messages, notes) are French, as in the existing CLIs; code, docstrings and docs are English.
- No invented numbers: tests pin only values already measured in the repo (E0 fuel 116.32 / 231.90 t/j, `bracket_ok` on calm) or derived from the test's own inputs; docs quote only values printed by `make experiments`. Expectations are written as the spec's hypotheses.
- Assumed values keep their label: H_max = 4.0 m for E3 is a sensitivity value [H]; perturbations in E6 are [H]; the recalibrated `k` is [C].
- Outputs are deterministic: the same seed, snapshots and config give byte-identical CSV files. No wall-clock time goes into a CSV (drop any timing column a reused table carries); solve and run times go into the notes of `e<N>.md`.
- Type hints and docstrings on public functions; imports absolute from `cruise`.
- `outputs/`, `.superpowers/` and `.claude/` are never committed; `*.csv` is git-ignored globally.

## Review Focus

1. **A model failure inside an experiment** (`NoRoute` in the E3 H_max sweep, `ScheduleInfeasible` under an E6 perturbation): the person expects a row saying which value failed and why, and the other rows and experiments still produced. Tests: Task 4 `test_e3_sweep_records_failures`, Task 7 `test_e6_failed_perturbation_is_a_row`.
2. **Neo4j down or graph not seeded** when `make experiments` starts: one French line saying what to run, exit 1, before any experiment, no traceback. Tests: Task 1 `test_main_neo4j_down_exits_1`, `test_main_empty_graph_exits_1`.
3. **Running a subset, or a misspelt name** (`make experiments EXP=E3`, `EXP=E9`): only E3 runs and only its files change; an unknown name exits 2 listing the valid names. Tests: Task 1 `test_main_runs_only_the_named_experiments`, `test_main_unknown_name_exits_2`.
4. **Re-running** overwrites the same files with the same bytes, leaving no stale file of the same experiment. Test: Task 1 `test_write_result_twice_is_identical`.
5. **Empty or undefined values** (no feasible M3 option, Kendall's τ over fewer than two common options, NaN cells): "—" in Markdown, NaN in CSV, no crash. Tests: Task 1 `test_md_table_nan_is_a_dash`, Task 7 `test_kendall_with_fewer_than_two_common_options_is_nan`.

---

### Task 1: Experiment framework, CLI and `make experiments`

**Files:**
- Create: `src/cruise/experiments/__init__.py`, `src/cruise/experiments/common.py`, `src/cruise/experiments/__main__.py`
- Create: `tests/experiment_fakes.py`, `tests/unit/test_experiments_common.py`
- Modify: `tests/conftest.py` (session fixture `calm_ctx`, moved from `tests/unit/test_app_pages.py:79`; that module then uses the shared fixture), `conf/config.yaml`, `Makefile`

**Interfaces:**
- Consumes: `m2.m2_context`, `m2.plan_with`, `M2Context`, `CruisePlan`, `NoRoute` (`models/dijkstra.py`), `ScheduleInfeasible` (`models/m2_lp.py`), `kg.driver.get_driver`, `kg.queries.is_seeded(driver, imo)`, `config.load_config`.
- Produces:
  - `EXPERIMENTS: tuple[str, ...] = ("E0", "E1", "E2", "E3", "E4", "E5", "E6")` in `__init__.py`; `runner(name: str) -> Callable[[Env], ExperimentResult]` importing `cruise.experiments.e<N>` lazily and returning its `run`.
  - `@dataclass(frozen=True) class ExperimentResult: name: str; title: str; tables: dict[str, pd.DataFrame]; figures: dict[str, go.Figure] = {}; notes: tuple[str, ...] = ()` (use `field(default_factory=dict)`).
  - `class Env(Protocol): cfg: dict; driver: Driver; def context(self, scenario: str, h_max_m: float | None = None) -> M2Context: ...; def plan(self, scenario: str, h_max_m: float | None = None) -> CruisePlan: ...` — `cfg` is the whole config; `h_max_m=None` means `h_safe_m`.
  - `class ExperimentEnv` implementing `Env` (constructor `ExperimentEnv(cfg: dict, driver: Driver)`), caching contexts and plans by `(scenario, h)`; a failed plan is cached as its exception and re-raised.
  - `safe(fn: Callable[[], T]) -> tuple[T | None, str]` → `(value, "")`, or `(None, str(exc))` for `NoRoute` / `ScheduleInfeasible` only.
  - `md_table(df: pd.DataFrame, digits: int = 2) -> str` (GitHub table; floats with `digits` decimals; NaN/None → `—`).
  - `write_result(res: ExperimentResult, out_dir: Path, elapsed_s: float) -> list[Path]` — removes `e<N>_*` and `e<N>.md` of this experiment first, then writes CSVs (`index=False`), HTML figures, and `e<N>.md`; returns the written paths.
  - `main(argv: list[str] | None = None) -> int` in `__main__.py`; `KG_DOWN`, `KG_EMPTY` message constants.
  - `tests/experiment_fakes.py`: `FakeEnv(cfg, contexts: dict, plans: dict, driver=None)` implementing `Env` (keys `(scenario, h)`; a stored exception is raised by `plan`).

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_experiments_common.py` (`pytestmark = pytest.mark.unit`):

```python
def test_md_table_formats_floats_and_header():
    df = pd.DataFrame({"Leg": ["MRS → BCN"], "Coût (€)": [1234.5678]})
    assert md_table(df).splitlines() == ["| Leg | Coût (€) |", "|---|---|", "| MRS → BCN | 1234.57 |"]

def test_md_table_nan_is_a_dash():
    assert md_table(pd.DataFrame({"τ": [float("nan")]})).splitlines()[-1] == "| — |"

def test_write_result_writes_csv_html_and_md(tmp_path):
    res = ExperimentResult("E9", "Essai", {"t": pd.DataFrame({"a": [1.0]})},
                           {"f": go.Figure()}, ("Hypothèse : aucune.",))
    paths = write_result(res, tmp_path, elapsed_s=1.25)
    assert {p.name for p in paths} == {"e9_t.csv", "e9_f.html", "e9.md"}
    md = (tmp_path / "e9.md").read_text(encoding="utf-8")
    assert md.startswith("# E9 — Essai") and "Durée : 1.2 s" in md and "Hypothèse : aucune." in md

def test_write_result_twice_is_identical(tmp_path):
    res = ExperimentResult("E9", "Essai", {"t": pd.DataFrame({"a": [1.0, 2.0]})})
    write_result(res, tmp_path, 1.0)
    first = (tmp_path / "e9_t.csv").read_bytes()
    (tmp_path / "e9_old.csv").write_text("stale")
    write_result(res, tmp_path, 1.0)
    assert (tmp_path / "e9_t.csv").read_bytes() == first
    assert not (tmp_path / "e9_old.csv").exists()

def test_safe_turns_model_failures_into_messages():
    def boom(): raise NoRoute("aucune route MRS → BCN")
    assert safe(boom) == (None, "aucune route MRS → BCN")
    assert safe(lambda: 3) == (3, "")

def test_safe_lets_other_errors_through():
    with pytest.raises(KeyError):
        safe(lambda: {}["x"])

def test_env_caches_contexts_and_plans(monkeypatch, calm_ctx, calm_plan):
    calls = []
    monkeypatch.setattr("cruise.models.m2.m2_context", lambda argv, *a, **k: calls.append(argv) or calm_ctx)
    monkeypatch.setattr("cruise.models.m2.plan_with", lambda c, h: calls.append(h) or calm_plan)
    env = ExperimentEnv(load_config(), driver=None)
    assert env.plan("calm") is env.plan("calm", 5.0)
    assert calls == [["calm", "--h-max", "5.0"], 5.0]

def test_main_runs_only_the_named_experiments(monkeypatch, tmp_path, capsys):
    ran = []
    _patch_main(monkeypatch, seeded=True, runner=lambda name: (lambda env: ran.append(name) or ExperimentResult(name, "x", {})))
    assert main(["E3", "--out", str(tmp_path)]) == 0
    assert ran == ["E3"] and {p.name for p in tmp_path.iterdir()} == {"e3.md"}
    assert "E3 :" in capsys.readouterr().out

def test_main_unknown_name_exits_2(capsys):
    with pytest.raises(SystemExit) as e:
        main(["E9"])
    assert e.value.code == 2 and "E0" in capsys.readouterr().err

def test_main_neo4j_down_exits_1(monkeypatch, capsys):
    _patch_main(monkeypatch, down=True)
    assert main([]) == 1 and capsys.readouterr().out.strip() == KG_DOWN

def test_main_empty_graph_exits_1(monkeypatch, capsys):
    _patch_main(monkeypatch, seeded=False)
    assert main([]) == 1 and capsys.readouterr().out.strip() == KG_EMPTY
```

`_patch_main(monkeypatch, *, down=False, seeded=True, runner=None)` is a test helper patching `cruise.kg.driver.get_driver` (a fake whose `verify_connectivity()` raises `neo4j.exceptions.ServiceUnavailable` when `down`), `cruise.kg.queries.is_seeded`, `cruise.experiments.runner` (when given) and `ExperimentEnv` (to a `FakeEnv`).

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_common.py -v`. Expected: FAIL (ImportError: `cruise.experiments`).

- [ ] **Step 3: Implement** `__init__.py`, `common.py`, `__main__.py` per the Interfaces.
  - `e<N>.md` layout: `# E<N> — <title>`, blank line, `Durée : <elapsed:.1f> s`, notes one per line, then for each table `## <key>` and `md_table(df)`, in insertion order.
  - `main`: argparse `prog="python -m cruise.experiments"`, positional `names` (`nargs="*"`; empty → all, in `EXPERIMENTS` order; an unknown name → `parser.error(f"expérience inconnue : {name} (choix : {', '.join(EXPERIMENTS)})")`, exit 2 — not `choices=`, which rejects an empty `nargs="*"` list on some Python versions), `--out` (default `outputs/experiments`). Before any experiment: `driver = get_driver()`, `driver.verify_connectivity()`; on `neo4j.exceptions.ServiceUnavailable` or `OSError` print `KG_DOWN` and return 1; if not `is_seeded(driver, cfg["ship"]["imo"])` print `KG_EMPTY` and return 1. Then, per name: time `runner(name)(env)`, `write_result`, print `f"{name} : {elapsed:.1f} s"`. Close the driver in `finally`. `if __name__ == "__main__": sys.exit(main())`.
  - Call patched collaborators through their modules so tests can replace them: `experiments.runner`, `m2.m2_context`, `m2.plan_with`, `driver.get_driver`, `queries.is_seeded` (module imports, not `from … import name`).
  - `ExperimentEnv` reads `h_safe_m` from `load_parameters()` at construction; the context argv is `[scenario, "--h-max", str(h)]` with `h` a float (`"5.0"`).
  - Messages (backquotes are literal):

```python
KG_DOWN = "Neo4j injoignable : lancez `make up`, puis relancez `make experiments`."
KG_EMPTY = "Le graphe est vide : lancez `make seed`, puis relancez `make experiments`."
```
  - `conf/config.yaml`, new block:

```yaml
experiments:
  scenarios: [calm, jul_2025, mistral_2025_03]
  storm_scenario: mistral_2025_03
  storm_h_max_m: 4.0
  h_max_sweep_m: [5.0, 4.5, 4.2, 4.0, 3.8, 3.5]
  eua_sweep_eur: [0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150]
  phase_in_years: [2024, 2026]
  perturbation: 0.2
  perturbed: [k_prop, sfoc_t_per_mwh, p_hotel_mw]
  n_exp_values: [2.4, 3.5]
  closures: [BCN, LGO, PMO, NAP, LIV]
```

  - `Makefile`: add `experiments` to `.PHONY`; target `experiments:` → `$(RUN) dev uv run python -m cruise.experiments $(EXP)`; add `EXP ?=` near the other variables; one comment line `# make experiments [EXP="E1 E3"] — E0–E6 tables and figures in outputs/experiments/`.

- [ ] **Step 4: Run the tests.** Run: `$PYTEST tests/unit/test_experiments_common.py tests/unit/test_app_pages.py -v`. Expected: PASS.

- [ ] **Step 5: Lint and unit suite.** Run: `make lint` and `make test`. Expected: "All checks passed!", all unit tests pass.

- [ ] **Step 6: Commit.**

```bash
git add src/cruise/experiments tests/experiment_fakes.py tests/unit/test_experiments_common.py tests/conftest.py tests/unit/test_app_pages.py conf/config.yaml Makefile
git commit -m "feat: experiment framework — make experiments, result writer, cached model environment"
```

---

### Task 2: E0 calibration and E2 bracketing, first figures

**Files:**
- Create: `src/cruise/experiments/e0.py`, `src/cruise/experiments/e2.py`, `src/cruise/viz/figures.py`
- Test: `tests/unit/test_experiments_e0_e2.py`, `tests/unit/test_figures.py`

**Interfaces:**
- Consumes: Task 1 `Env`, `ExperimentResult`, `FakeEnv`; `validation.sea_distances.sea_vs_pub151(graph, dm) -> DataFrame[a, b, pub151_nm, sea_nm, ratio]`; `economics.fuel_t_per_h(cm, p_hotel_mw, v_kn)`; `m2_dag.bracket(prob, *, tangents, steps_h) -> DataFrame[BRACKET_COLUMNS]`, `m2_dag.bracket_ok(df)`; `c.router.graph`, `c.dm`, `c.cm`, `c.settings.p_hotel_mw`, `plan.routes[i].nm`, `plan.legs`.
- Produces:
  - `e0.SPEC_FUEL_T_PER_DAY: dict[float, float] = {15.0: 116.0, 21.8: 232.0}` (spec §2.2).
  - `e0.distance_tables(c: M2Context, plan: CruisePlan) -> dict[str, pd.DataFrame]` with keys `"legs"` (columns `["Paire", "Pub. 151 (nm)", "Graphe (nm)", "Ratio graphe", "M1 calme (nm)", "Ratio M1", "Dans ±8 %"]`, the six itinerary legs), `"pairs"` (one row: `["Paires", "Médiane", "Min", "Max", "Hors ±8 %"]` over every published pair), `"all_pairs"` (the `sea_vs_pub151` frame renamed to `["De", "À", "Pub. 151 (nm)", "Graphe (nm)", "Ratio"]`).
  - `e0.fuel_table(cm: CostModel, p_hotel_mw: float) -> pd.DataFrame` with columns `["Vitesse (kn)", "Puissance (MW)", "Modèle (t/j)", "Spec §2.2 (t/j)", "Écart (%)"]`, power `p_hotel_mw + cm.k_prop * v**cm.n_exp`, model `24 * fuel_t_per_h`, `Écart (%) = 100 * (model − spec) / spec`. In `"legs"`, `Dans ±8 %` is true when both ratios lie in [0.92, 1.08].
  - `e2.bracket_tables(plans: Mapping[str, CruisePlan], tangents: Sequence[int], steps_min: Sequence[float]) -> pd.DataFrame` — `bracket` per scenario on the same problem `dag_check.main` brackets, with a first column `"Scénario"` and a last column `"Encadrement vérifié"` (`bracket_ok` of that scenario's rows).
  - `figures.distance_ratio_figure(all_pairs: pd.DataFrame, legs: pd.DataFrame) -> go.Figure` — one bar per pair sorted by ratio, in two traces: `"Autres paires"` and `"Legs de l'itinéraire"` (second colour), a shaded band 0.92–1.08, y title `"Graphe / Pub. 151"`.
  - `figures.bracket_figure(df: pd.DataFrame, scenario: str) -> go.Figure` — two traces `"PL tangentes"` and `"DAG"`, x = the `Paramètre` labels in table order, y = `Écart à OPT (€)`, a zero line, title naming the scenario.
  - `e0.run(env)` → `ExperimentResult("E0", "Calibration", {"legs", "pairs", "fuel"}, {"ratios"}, notes)`; `e2.run(env)` → `ExperimentResult("E2", "Encadrement PL ≤ OPT ≤ DAG", {"bracket"}, {"bracket_calm", "bracket_mistral_2025_03"}, notes)`. Notes carry the spec hypothesis and conclusion lines of §9.1, prefixed `Hypothèse : ` and `Conclusion légitime : `.

- [ ] **Step 1: Write the failing tests.**

```python
def test_e0_fuel_matches_spec_order_of_magnitude(cm, params):
    df = fuel_table(cm, params["p_hotel_mw"].value)
    assert list(df["Modèle (t/j)"].round(2)) == [116.32, 231.90]
    assert (df["Écart (%)"].abs() < 1.0).all()

def test_e0_distance_tables_cover_the_six_legs(calm_ctx, calm_plan):
    t = distance_tables(calm_ctx, calm_plan)
    assert list(t["legs"]["Paire"]) == ["MRS → BCN", "BCN → LGO", "LGO → PMO", "PMO → NAP", "NAP → LIV", "LIV → MRS"]
    assert t["legs"]["Dans ±8 %"].all()
    assert t["pairs"].loc[0, "Paires"] == len(t["all_pairs"])

def test_e2_bracket_holds_on_calm(calm_plan):
    df = bracket_tables({"calm": calm_plan}, tangents=[3, 9], steps_min=[30, 15])
    assert set(df["Scénario"]) == {"calm"} and df["Encadrement vérifié"].all()

def test_distance_ratio_figure_has_band_and_two_series(calm_ctx, calm_plan):
    t = distance_tables(calm_ctx, calm_plan)
    fig = distance_ratio_figure(t["all_pairs"], t["legs"])
    assert len(fig.data) == 2 and fig.layout.yaxis.title.text == "Graphe / Pub. 151"
    assert any(s.y0 == 0.92 and s.y1 == 1.08 for s in fig.layout.shapes)

def test_bracket_figure_traces(calm_plan):
    df = bracket_tables({"calm": calm_plan}, tangents=[3, 9], steps_min=[30, 15])
    fig = bracket_figure(df[df["Scénario"] == "calm"], "calm")
    assert [t.name for t in fig.data] == ["PL tangentes", "DAG"]
```

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_e0_e2.py tests/unit/test_figures.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `e0.py`, `e2.py`, `viz/figures.py` per the Interfaces. E0 `run` uses `env.context("calm")` and `env.plan("calm")`; E2 `run` uses `env.plan(s)` for `calm` and `mistral_2025_03` and the config grids (`steps_min` in minutes, divided by 60 for `bracket`).
- [ ] **Step 4: Run the tests.** Same command. Expected: PASS.
- [ ] **Step 5: Lint and unit suite.** `make lint`, `make test`. Expected: green.
- [ ] **Step 6: Commit** — `git commit -m "feat: E0 calibration and E2 bracketing experiments with their figures"` (add the five files).

---

### Task 3: E1 published vs optimised, with the dual-slope Pareto figure

**Files:**
- Create: `src/cruise/experiments/e1.py`
- Modify: `src/cruise/viz/figures.py`
- Test: `tests/unit/test_experiments_e1.py`, `tests/unit/test_figures.py`

**Interfaces:**
- Consumes: Task 1 `Env`, `safe`; `CruisePlan.{legs, routes, published, optimised, published_routes, pub_dep_h, schedule, problem}`; `ScheduleCost` fields; `Schedule.solve_s`; `routing.retime_route(router, gw, cm, route, *, t_dep_h, v_kn, ets_factor, h_max_m, w_max_kn) -> LegRoute` (`.within_limits`, `.max_hs_m`); `pareto.pareto_front(prob, base, points=…)`, `pareto.pareto_table(points, routes)`; config `pareto.points`.
- Produces:
  - `e1.totals_table(plans: Mapping[str, CruisePlan | str]) -> pd.DataFrame` — one row per scenario and `Plan` (`"Publié"`, `"M2"`): `["Scénario", "Plan", "Carburant (t)", "CO₂ (t)", "Coût carburant (€)", "Coût ETS (€)", "Coût total (€)", "Heures à terre", "Écart total (%)", "Statut"]`; a `str` value is a failure message → one row with NaNs and that `Statut`; `Écart total (%)` is `100 * (M2 − Publié) / Publié` on the M2 row, NaN on the published row. The LP solve time (`plan.schedule.solve_s`, spec §9.2 "< 2 s") goes in a note line per scenario, not in the table.
  - `e1.legs_table(plans: Mapping[str, CruisePlan]) -> pd.DataFrame` — `["Scénario", "Leg", "φ ETS", "Vitesse publiée (kn)", "Vitesse M2 (kn)", "Heures de mer publiées", "Heures de mer M2"]`.
  - `e1.published_safety(c: M2Context, plan: CruisePlan) -> pd.DataFrame` — each published route retimed at its published departure hour and speed: `["Scénario", "Leg", "Départ publié (h)", "Hs max (m)", "Dans les limites"]`.
  - `figures.speeds_figure(legs: pd.DataFrame, scenario: str) -> go.Figure` — grouped bars `"Publié"` / `"M2"` per leg, y `"Vitesse (kn)"`.
  - `figures.pareto_figure(table: pd.DataFrame) -> go.Figure` — x `"Heures à terre"`, y `"Coût total (€)"`, lines+markers, the dual slope (€/h, `pareto_table`'s slope column) in the hover text and as a text label on each point.
  - `e1.run(env)` → `ExperimentResult("E1", "Plan publié vs optimisé", {"totals", "legs", "published_safety", "pareto_calm"}, {"speeds_calm", "speeds_jul_2025", "speeds_mistral_2025_03", "pareto_calm"}, notes)`; scenarios from `cfg["experiments"]["scenarios"]`; a failed plan (via `safe`) is a totals row and is skipped elsewhere.

- [ ] **Step 1: Write the failing tests.**

```python
def test_e1_totals_rows_and_gap(calm_plan):
    df = totals_table({"calm": calm_plan})
    assert list(df["Plan"]) == ["Publié", "M2"]
    pub, m2 = df["Coût total (€)"]
    assert df.loc[1, "Écart total (%)"] == pytest.approx(100 * (m2 - pub) / pub)
    assert df.loc[0, "Coût total (€)"] == pytest.approx(calm_plan.published.total_eur)

def test_e1_failed_scenario_is_a_row(calm_plan):
    df = totals_table({"calm": calm_plan, "mistral_2025_03": "aucune route MRS → BCN"})
    row = df[df["Scénario"] == "mistral_2025_03"].iloc[0]
    assert row["Statut"] == "aucune route MRS → BCN" and np.isnan(row["Coût total (€)"])

def test_e1_legs_table_has_six_legs_and_ets(calm_plan):
    df = legs_table({"calm": calm_plan})
    assert len(df) == 6 and list(df["φ ETS"]) == [1.0, 0.5, 0.5, 1.0, 1.0, 1.0]

def test_e1_published_safety_at_published_hours(calm_ctx, calm_plan):
    df = published_safety(calm_ctx, calm_plan)
    assert len(df) == 6 and df["Dans les limites"].all()
    assert list(df["Départ publié (h)"]) == pytest.approx(list(calm_plan.pub_dep_h[:6]))

def test_pareto_figure_labels_the_dual_slope(calm_plan):
    table = pareto_table(pareto_front(calm_plan.problem, calm_plan.schedule, points=3), calm_plan.routes)
    fig = pareto_figure(table)
    assert fig.layout.xaxis.title.text == "Heures à terre" and len(fig.data[0].x) == 3
```

(`ETS_2026` in `tests/constants.py` is the φ list used above. If `pub_dep_h` holds one value per call rather than per leg, compare with the departures of legs 1–6.)

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_e1.py tests/unit/test_figures.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `e1.py` and the two figure builders per the Interfaces.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Lint and unit suite.** Expected: green.
- [ ] **Step 6: Commit** — `git commit -m "feat: E1 published vs optimised — totals, leg speeds, published-hour safety, dual-slope Pareto figure"`.

---

### Task 4: E3 storm (Mistral replay)

**Files:**
- Create: `src/cruise/experiments/e3.py`
- Test: `tests/unit/test_experiments_e3.py`

**Interfaces:**
- Consumes: Task 1 `Env`, `safe`; `recover.recover_run(c, driver, *, closed, situations, step_min=None, w_eur_per_h=None) -> RecoveryRun(calls, found, solved)`; `SolvedSituation(situation, port, others_closed, results, chosen)`; `recover.option_table(results, chosen)`; `OptionResult.routes`; `pareto.comfort_front(plan_at, h_values) -> list[ComfortPoint(h_max_m, plan, failure)]`, `pareto.comfort_table(points)`; `viz.maps.routes_map(series, ports, land)`; `data.zones.load_land()`; `c.ports`; config `experiments.storm_scenario`, `storm_h_max_m`, `h_max_sweep_m`.
- Produces:
  - `e3.sweep_table(points: Sequence[ComfortPoint]) -> pd.DataFrame` — `comfort_table(points)` plus a `"Statut"` column (`"faisable"` or the point's `failure`).
  - `e3.storm_tables(run: RecoveryRun) -> dict[str, pd.DataFrame]` — `"options"`: `option_table` of each solved situation with a first column `"Situation"`; `"choice"`: one row per solved situation `["Situation", "Port", "Mesure choisie", "Coût total (€)", "Hs max (m)", "Exposition (h)", "Retard max (h)"]` (NaNs and `"aucune option faisable"` when `chosen is None`).
  - `e3.run(env)` → `ExperimentResult("E3", "Tempête — rejeu Mistral 28–31/03/2025", {"options", "choice", "h_max_sweep"}, {"routes"}, notes)`. The sweep is `comfort_front(lambda h: m2.plan_with(env.context(storm), h), cfg h_max_sweep_m)` (one context, one plan per H_max). The storm run is `recover_run(env.context(storm, 4.0), env.driver, closed=[], situations=["STORM_LEG"])`. The map series are `"Publié"` (the published routes of `env.plan(storm)` at H_max 5.0, as in `app/views/alerts.py`) and `"Option choisie"` (the chosen option's routes). Notes state that 4.0 m is a sensitivity value [H] and that the weather is a replay, not observed during this cruise.

- [ ] **Step 1: Write the failing tests** (patch `recover_run` with a stub returning a `RecoveryRun` built from `tests/recovery_fakes.fake_result`):

```python
def test_e3_choice_row_from_chosen_option():
    chosen = fake_result("SHORTEN_STAY 4 h", FEASIBLE, total=640913.66)
    run = RecoveryRun(calls=[], found=[], solved=[SolvedSituation("STORM_LEG", "BCN", (), [chosen], chosen)])
    t = storm_tables(run)
    assert t["choice"].loc[0, "Mesure choisie"].startswith("SHORTEN_STAY")
    assert t["choice"].loc[0, "Coût total (€)"] == pytest.approx(640913.66)

def test_e3_no_feasible_option_is_a_row():
    bad = fake_result("KEEP", INFEASIBLE)
    run = RecoveryRun(calls=[], found=[], solved=[SolvedSituation("STORM_LEG", "BCN", (), [bad], None)])
    row = storm_tables(run)["choice"].iloc[0]
    assert row["Mesure choisie"] == "aucune option faisable" and np.isnan(row["Coût total (€)"])

def test_e3_sweep_records_failures(calm_plan):
    pts = [ComfortPoint(5.0, calm_plan, ""), ComfortPoint(3.5, None, "aucune route MRS → BCN")]
    df = sweep_table(pts)
    assert list(df["Statut"]) == ["faisable", "aucune route MRS → BCN"]
```

(Match `fake_result`'s option argument and `SolvedSituation`/`ComfortPoint` field types to their definitions; the assertions stay.)

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_e3.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `e3.py` per the Interfaces.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Lint and unit suite.** Expected: green.
- [ ] **Step 6: Commit** — `git commit -m "feat: E3 storm experiment — M3 options and choice, H_max sweep, published vs chosen route map"`.

---

### Task 5: E4 regulation — EUA sweep, φ by leg, phase-in years

**Files:**
- Create: `src/cruise/experiments/e4.py`
- Modify: `src/cruise/experiments/common.py` (add `rebuild_context`), `src/cruise/viz/figures.py`
- Test: `tests/unit/test_experiments_e4.py`

**Interfaces:**
- Consumes: Task 1 `Env`, `safe`; `m2_lp.solve_schedule(prob, taus=None)`, `evaluate_schedule(prob, *, dep_h, arr_h)`, `active_duals(prob, sched) -> list[HourValue(row, dual_eur_per_h, …)]`; `ScheduleProblem.eua_eur`; `plan.schedule.taus`; `kg.queries.leg_ets_factors(driver, route_id, year)`, `kg.queries.berth_rules(driver, route_id, year)`; `models.legs.ets_by_leg(ets_df, legs)`; `economics.call_economics(cm, berths, calls, p_hotel_mw, shore_power_ports)`; `arc_cost.cost_model(params, egcs_mode)`; `schedule.m2_settings(params, cfg, ship)`; `data.fleet.load_ship()`.
- Produces:
  - `common.rebuild_context(c: M2Context, driver: Driver, *, overrides: Mapping[str, float] | None = None, year: int | None = None) -> M2Context` — parameters with `overrides` applied (`dataclasses.replace(param, value=…)`), then `cm`, `settings`, `ets` (Q2 for `year`, default `cfg["itinerary"]["year"]`) and `stays` (Q9 for that year) rebuilt exactly as `m2_context` builds them; everything else kept. Queries are called through the `cruise.kg.queries` module attributes so tests can patch them.
  - `e4.eua_sweep(plan: CruisePlan, eua_values: Sequence[float]) -> dict[str, pd.DataFrame]` — per EUA value, `replace(plan.problem, eua_eur=x)` re-solved with `taus=plan.schedule.taus` (routes fixed): `"speeds"` `["EUA (€/t)", "Leg", "φ ETS", "Vitesse (kn)"]`, `"totals"` `["EUA (€/t)", "Carburant (t)", "Coût ETS (€)", "Coût total (€)", "Heures à terre"]`, `"duals"` `["EUA (€/t)", "Contrainte", "Dual (€/h)"]` from `active_duals`.
  - `e4.phase_in_table(plans: Mapping[int, CruisePlan | str]) -> pd.DataFrame` — `["Année", "φ par leg", "Coût ETS (€)", "Coût total (€)", "Carburant (t)", "Statut"]` (`φ par leg` as `"1.0 / 0.5 / …"`).
  - `figures.eua_figure(speeds: pd.DataFrame) -> go.Figure` — one line per leg (x EUA, y speed), dashed when the leg's φ is below 1, legend `"<leg> (φ = <φ>)"`.
  - `e4.run(env)` → `ExperimentResult("E4", "Réglementation — prix EUA, φ, phase-in", {"speeds_calm", "totals_calm", "duals_calm", "speeds_mistral_2025_03", "totals_mistral_2025_03", "phase_in"}, {"eua_calm", "eua_mistral_2025_03"}, notes)`. Phase-in plans: `m2.plan_with(rebuild_context(env.context("calm"), env.driver, year=y), h)` for `experiments.phase_in_years`. Notes: routes fixed in the sweep; `hybrid` scrubbers only (Q9 `in_force_from` follow-up).

- [ ] **Step 1: Write the failing tests.**

```python
def test_eua_sweep_zero_has_no_ets_cost(calm_plan):
    t = eua_sweep(calm_plan, [0.0, 90.0])
    totals = t["totals"].set_index("EUA (€/t)")
    assert totals.loc[0.0, "Coût ETS (€)"] == pytest.approx(0.0)
    assert totals.loc[90.0, "Coût total (€)"] == pytest.approx(calm_plan.optimised.total_eur, rel=1e-6)
    assert len(t["speeds"]) == 12

def test_eua_sweep_ets_cost_grows_with_price(calm_plan):
    ets = eua_sweep(calm_plan, [0.0, 60.0, 150.0])["totals"]["Coût ETS (€)"]
    assert ets.is_monotonic_increasing

def test_rebuild_context_passes_the_year(monkeypatch, calm_ctx):
    years = []
    real_ets, real_berths = queries.leg_ets_factors, queries.berth_rules  # the fake_kg versions
    monkeypatch.setattr(queries, "leg_ets_factors", lambda d, r, y: years.append(y) or real_ets(d, r, y))
    monkeypatch.setattr(queries, "berth_rules", lambda d, r, y: years.append(y) or real_berths(d, r, y))
    rebuild_context(calm_ctx, driver=None, year=2024)
    assert years == [2024, 2024]

def test_rebuild_context_override_changes_cost_model(calm_ctx):
    c2 = rebuild_context(calm_ctx, driver=None, overrides={"sfoc_t_per_mwh": 0.252})
    assert c2.cm.sfoc_t_per_mwh == pytest.approx(0.252)
    assert c2.stays[0].hotel_t_per_h == pytest.approx(calm_ctx.stays[0].hotel_t_per_h * 1.2)

def test_phase_in_failed_year_is_a_row(calm_plan):
    df = phase_in_table({2024: "fenêtres incompatibles", 2026: calm_plan})
    assert list(df["Statut"]) == ["fenêtres incompatibles", ""]
```

(Run the `rebuild_context` tests under `fake_kg(monkeypatch)`; if the first stay is on shore power its hotel burn is 0 — compare a stay whose burn is not 0.)

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_e4.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `rebuild_context`, `e4.py`, `eua_figure`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Lint and unit suite.** Expected: green.
- [ ] **Step 6: Commit** — `git commit -m "feat: E4 regulation experiment — EUA sweep with duals, ETS factor by leg, phase-in years"`.

---

### Task 6: E5 ablation of the KG context

**Files:**
- Create: `src/cruise/experiments/e5.py`
- Modify: `src/cruise/models/recover.py` (`recover_run(..., compat: pd.DataFrame | None = None)`), `src/cruise/experiments/common.py` (`uniform_ets`, `true_cost`)
- Test: `tests/unit/test_experiments_e5.py`, `tests/unit/test_recover.py`

**Interfaces:**
- Consumes: Task 1 `Env`, `safe`; `recover_run`; `recovery.substitute_candidates(compat, calls, k, dm, *, closed, n)`; `recovery.conflict_situations(compat, calls)`; `kg.queries.compatible_ports(driver, imo, ukc_m)`; `routing.LegRouter(graph, ctx)`, `RoutingContext()`; `c.ctx.no_go: tuple[Zone, ...]`, `c.kg_zones: dict[str, Zone]`, `Zone.geometry`, `LegRoute.line`; `m2_lp.evaluate_schedule`; config `recovery.substitutes`, `experiments.closures`.
- Produces:
  - `recover_run(..., compat=None)`: `None` → Q1 as today; a frame → used for detection, substitute candidates and compliance instead of Q1. Existing behaviour unchanged.
  - `common.uniform_ets(c: M2Context, factor: float = 1.0) -> M2Context` — every leg factor in `c.ets` and every stay's `ets_factor` set to `factor`.
  - `common.true_cost(plan: CruisePlan, c_true: M2Context) -> ScheduleCost` — `plan.schedule` evaluated on `plan.problem` with each leg's `ets_factor` from `c_true.ets[leg.seq]` and each stay's from `c_true.stays` (matched by `seq`).
  - `e5.all_compatible(compat: pd.DataFrame) -> pd.DataFrame` — same rows, `ok_conservative = ok_optimistic = True`, `conflict = False`, `reason = "ablation"`.
  - `e5.port_rows(c, compat_true, chosen_by_port: Mapping[str, str | None], n: int) -> pd.DataFrame` — per closed port: `["Port fermé", "Candidats (Q1)", "Candidats (sans filtre)", "Candidats incompatibles", "Option choisie (sans filtre)", "Choix incompatible"]`; a candidate or chosen substitute is incompatible when `compat_true` marks it not `ok_conservative`.
  - `e5.crossings(routes: Sequence[LegRoute], zones: Iterable[Zone]) -> list[tuple[int, str]]` — `(leg seq, zone id)` for every route line intersecting a zone geometry.
  - `e5.summary_table(...) -> pd.DataFrame` — rows `"Filtre portuaire"`, `"φ ETS uniforme"`, `"Zones"`; columns `["Ablation", "Contexte retiré", "Violations", "Erreur de coût (€)", "Alertes manquées", "Détail"]` with:
    - ports: Violations = number of closures whose ablated choice is incompatible; Alertes manquées = `len(conflict_situations(true)) − len(conflict_situations(ablated))`; cost error NaN;
    - φ: Violations 0; Erreur de coût = ablated plan's own `optimised.ets_eur` − `true_cost(ablated plan, true context).ets_eur`; Détail = `"regret : <true_cost.total_eur − full plan optimised.total_eur> €"`;
    - zones: the ablated context is `replace(c, router=LegRouter(c.router.graph, RoutingContext()))`; Violations = number of legs of its plan crossing a `c.ctx.no_go` zone; Erreur de coût = ablated `optimised.total_eur` − full `optimised.total_eur`; Alertes manquées = `len(crossings(ablated routes, z))` with `z` = the regulatory zones of `c.zones` whose `type` is not `"ECA"` (the ECA covers the whole sea, so every leg is in it; weather zones are alerts on Hs, handled by E3); Détail = the violating legs.
  - `e5.run(env)` → `ExperimentResult("E5", "Ablation du contexte (KG)", {"summary", "ports"}, {"routes_zones"}, notes)` on `calm`: `q1 = queries.compatible_ports(env.driver, cfg["ship"]["imo"], cfg["ukc"]["min_m"])`; port ablation runs `recover_run(c, env.driver, closed=[p], situations=["PORT_CLOSED"], compat=all_compatible(q1))` for each `experiments.closures` port; the chosen substitute of a run is the chosen option's port not in the published itinerary (`None` when the choice substitutes nothing or no option is feasible). The map shows `"Contexte complet"` vs `"Sans zones"` routes. Notes: the ablation measures the value of the context, not of the database (spec §5.3).

- [ ] **Step 1: Write the failing tests.**

```python
def test_recover_run_uses_the_given_compat(monkeypatch):
    # as test_closed_port_prints_options_and_choice in test_recover.py, with fake_kg
    seen = []
    monkeypatch.setattr("cruise.kg.queries.compatible_ports", lambda *a, **k: pytest.fail("Q1 called"))
    monkeypatch.setattr(recover, "substitute_candidates", lambda compat, *a, **k: seen.append(compat) or [])
    compat = all_compatible(fake_q1_frame)  # the frame fake_kg's compatible_ports returns, taken before the patch above
    recover_run(_ctx(), get_driver(), closed=["BCN"], situations=["PORT_CLOSED"], compat=compat)
    assert seen and seen[0] is compat

def test_all_compatible_clears_every_flag():
    df = all_compatible(COMPAT_FRAME)
    assert df["ok_conservative"].all() and df["ok_optimistic"].all() and not df["conflict"].any()

def test_port_rows_flag_incompatible_substitutes(calm_ctx):
    true = COMPAT_FRAME  # tests/constants COMPAT_2026 as the Q1 frame
    bad = true.loc[~true["ok_conservative"], "port_id"].iloc[0]
    df = port_rows(calm_ctx, true, {"BCN": bad}, n=3)
    assert df.loc[0, "Choix incompatible"]

def test_uniform_ets_then_true_cost_restores_the_factors(calm_ctx, calm_plan):
    assert set(uniform_ets(calm_ctx).ets.values()) == {1.0}
    cost = true_cost(calm_plan, calm_ctx)
    assert cost.total_eur == pytest.approx(calm_plan.optimised.total_eur, rel=1e-9)

def test_crossings_of_a_line_through_a_zone(zones):
    z = next(iter(zones.values()))
    c = z.geometry.centroid
    line = LineString([(c.x - 1, c.y), (c.x + 1, c.y)])
    assert (1, z.id) in crossings([SimpleNamespace(line=line, seq=1)], [z])
```

(`COMPAT_FRAME` is built in the test module from `tests/constants.COMPAT_2026` with the Q1 columns; give `crossings` whatever leg-sequence attribute `LegRoute` exposes, or pass the index.)

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_e5.py tests/unit/test_recover.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the `compat` parameter, `uniform_ets`, `true_cost`, `e5.py`.
- [ ] **Step 4: Run the tests.** Expected: PASS (and the existing `test_recover.py` tests unchanged).
- [ ] **Step 5: Lint and unit suite.** Expected: green.
- [ ] **Step 6: Commit** — `git commit -m "feat: E5 context ablation — port filter, uniform ETS factor, zones; recover_run accepts a Q1 frame"`.

---

### Task 7: E6 sensitivity

**Files:**
- Create: `src/cruise/experiments/e6.py`
- Modify: `src/cruise/models/recovery.py` (`ranked`; `choose` returns `ranked(results)[0]` or `None`), `src/cruise/viz/figures.py`
- Test: `tests/unit/test_experiments_e6.py`, `tests/unit/test_recovery.py`

**Interfaces:**
- Consumes: Task 1 `Env`, `safe`; Task 5 `rebuild_context`; `recover_run`; `recovery.choose`; `scipy.stats.kendalltau`; `load_ship().v_max_kn`; config `experiments.perturbation`, `perturbed`, `n_exp_values`, `storm_scenario`, `storm_h_max_m`.
- Produces:
  - `recovery.ranked(results: Sequence[OptionResult]) -> list[OptionResult]` — feasible results in the order `choose` prefers (same key); `choose(results) == (ranked(results)[0] if ranked(results) else None)`.
  - `e6.recalibrated_k(k_ref: float, n_ref: float, n_new: float, v_anchor_kn: float) -> float` = `k_ref * v_anchor_kn ** (n_ref - n_new)` [C].
  - `e6.perturbations(params: Mapping[str, Param], cfg: dict, v_anchor_kn: float) -> list[tuple[str, dict[str, float]]]` — `("base", {})` first, then `("k_prop × 0.8", {"k_prop": …})`, `× 1.2`, the same for `sfoc_t_per_mwh` and `p_hotel_mw`, then `("n_exp = 2.4", {"n_exp": 2.4, "k_prop": recalibrated})` and `n_exp = 3.5`.
  - `e6.kendall(base: Sequence[str], other: Sequence[str]) -> float` — τ over the options present in both rankings, NaN when fewer than two are common.
  - `e6.sensitivity_table(rows: Sequence[SensitivityRow]) -> pd.DataFrame` — `["Perturbation", "Coût publié (€)", "Coût M2 (€)", "Gain (%)", "Option choisie (M3)", "Classement M3", "τ de Kendall", "Statut"]`; `SensitivityRow` is a small frozen dataclass with those fields (Classement as `" > ".join(labels)`).
  - `figures.tornado_figure(df: pd.DataFrame) -> go.Figure` — per parameter, a horizontal bar from the low to the high `Coût M2 (€)` relative to the base row, x `"Écart au coût M2 de base (€)"`.
  - `e6.run(env)` → `ExperimentResult("E6", "Sensibilité du modèle carburant", {"sensitivity"}, {"tornado"}, notes)`: per perturbation, the calm plan of `rebuild_context(env.context("calm"), env.driver, overrides=…)` and the storm M3 run on `rebuild_context(env.context(storm, 4.0), …)` with `situations=["STORM_LEG"]`; a failed plan or run is that row's `Statut`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_ranked_first_is_choose():
    rs = [fake_result("A", FEASIBLE, 3.0), fake_result("B", INFEASIBLE), fake_result("C", FEASIBLE, 1.0)]
    assert ranked(rs)[0] is choose(rs) and all(r.status == FEASIBLE for r in ranked(rs))

def test_recalibrated_k_keeps_the_anchor_power():
    k = recalibrated_k(0.003283, 3.0, 2.4, 22.7)
    assert k * 22.7**2.4 == pytest.approx(0.003283 * 22.7**3)

def test_perturbations_list(params):
    names = [n for n, _ in perturbations(params, load_config(), 22.7)]
    assert names == ["base", "k_prop × 0.8", "k_prop × 1.2", "sfoc_t_per_mwh × 0.8", "sfoc_t_per_mwh × 1.2",
                     "p_hotel_mw × 0.8", "p_hotel_mw × 1.2", "n_exp = 2.4", "n_exp = 3.5"]

def test_kendall_identical_and_reversed():
    assert kendall(["A", "B", "C"], ["A", "B", "C"]) == pytest.approx(1.0)
    assert kendall(["A", "B", "C"], ["C", "B", "A"]) == pytest.approx(-1.0)

def test_kendall_with_fewer_than_two_common_options_is_nan():
    assert np.isnan(kendall(["A", "B"], ["A", "C"]))

def test_e6_failed_perturbation_is_a_row():
    df = sensitivity_table([SensitivityRow("n_exp = 3.5", *[float("nan")] * 3, "", "", float("nan"), "fenêtres incompatibles")])
    assert df.loc[0, "Statut"] == "fenêtres incompatibles"
```

(Adapt `fake_result`'s argument order to its definition.)

- [ ] **Step 2: Run to verify they fail.** Run: `$PYTEST tests/unit/test_experiments_e6.py tests/unit/test_recovery.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `ranked` (refactor `choose` onto it), `e6.py`, `tornado_figure`.
- [ ] **Step 4: Run the tests.** Expected: PASS (existing `choose` tests unchanged).
- [ ] **Step 5: Lint and unit suite.** Expected: green.
- [ ] **Step 6: Commit** — `git commit -m "feat: E6 sensitivity — fuel-model perturbations, M3 option ranking and Kendall tau, tornado figure"`.

---

### Task 8: Run `make experiments`, record the results

**Files:**
- Create: `docs/experiments.md`, `docs/superpowers/plans/2026-12-18-p10-followups.md`
- Modify: `README.md` (status line l.5, Commands table row, new section "Experiments (P10)"), `docs/data-quality.md` (dated entry), follow-up files (mark covered items)

**Interfaces:**
- Consumes: Tasks 1–7; a running, seeded Neo4j (`make up`; the graph is already seeded).

- [ ] **Step 1: Run the whole batch.** Run: `make up` then `make experiments 2>&1 | tee outputs/experiments_run.log`. Expected: one `E<N> : <s> s` line per experiment, exit 0, files `outputs/experiments/e0.md` … `e6.md` with their CSV and HTML. A model failure appears as a table row, not an abort; any other error is a bug to fix (go back to the owning task's tests first).
- [ ] **Step 2: Check determinism.** Copy `outputs/experiments/*.csv` aside, run `make experiments EXP="E0 E2 E4"`, compare with `cmp`. Expected: identical files.
- [ ] **Step 3 (controller, browser pane): open three figures** (`e2_bracket_calm.html`, `e1_pareto_calm.html`, `e5_routes_zones.html`) from `outputs/experiments/`. Expected: they render with no network request (every request is `file://`), axes titled in French. The implementer skips this step and says so in the report.
- [ ] **Step 4: Write `docs/experiments.md`** — header (date, commit, command, total time), then per experiment: conditions, parameter changed, the spec's hypothesis (§9.1, quoted as a hypothesis), the measured table copied from `e<N>.md`, the legitimate conclusion in the spec's words, and what the run does not show. Quote only numbers from this run. State plainly where a hypothesis is not met (for example a gain below the 1–3.5 % of the literature). Name the poster figures and their files.
- [ ] **Step 5: README and data-quality.** README: status line "P0–P10 done", Commands row `make experiments [EXP=…]`, section "Experiments (P10)" (what it runs, run time measured, outputs folder, pointer to `docs/experiments.md`, figures are HTML; PNG export comes with the poster). `docs/data-quality.md`: dated entry with the batch timings and any data issue the run exposed.
- [ ] **Step 6: Follow-ups.** Mark done with "(done in P10)": p5-followups:11 (published hours re-checked, E1), p5-followups:18 (E4 quotes the dual), p8-followups:8 (E5 switch). Mark p4-followups:8 "partly done in P10: the E3 sweep names the failing leg; the itinerary run still aborts". Create `2026-12-18-p10-followups.md` with what stays open (static figure export for the poster, the "PL à 2 legs" geometric figure of spec §10, `open_loop` E4 runs after the Q9 fix, anything the run exposed), one line each with its reason.
- [ ] **Step 7: Lint and unit suite.** `make lint`, `make test`. Expected: green.
- [ ] **Step 8: Commit** — `git add docs README.md && git commit -m "docs: P10 experiment results, README section, follow-ups"`.
