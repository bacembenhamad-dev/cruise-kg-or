# cruise-kg-or — P6 Pareto fronts and saved scenarios Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trade cost against hours ashore by ε-constraint on M2-PL, where the dual of the ε row is the slope of the front in € per hour ashore. Trade cost against comfort by bottleneck pruning (H_max) on the full M1 ↔ M2 fixed point. Save any run to the knowledge graph and compare two saved runs side by side.

**Architecture:**
- **ε-constraint:** M2-PL gains an optional row `ashore`, Σ_i (D_i − A_i) ≥ ε.
  - Its dual is the Pareto slope, read and bracketed like the P5 duals.
  - The front is swept on the routes of the converged base plan: one LP per ε (spec §6).
  - Each point's routes are re-timed, and their weather is re-read at the point's own hours.
- **Comfort (f3, bottleneck):** re-runs `plan_cruise` at each H_max of a configured grid.
- **Saved runs:** a `RunRecord` (parameters, parameter hash, totals, legs, duals) is written to Neo4j as a runtime `Route` (kind `optimised` or `pareto`) with its `Leg`s, ports, crossed zones and its weather `Scenario`. It is read back for the comparison.
- **P5 follow-ups that P6 takes:**
  - French infeasibility messages naming the conflicting chain. Bellman-Ford finds the negative cycle of the difference constraints (course Ch8).
  - `M2Settings` validation.
  - The pass labels.
  - `--map-hour` dropped from the m2 CLI.

**Tech Stack:** Python 3.12 in Docker, numpy, pandas, SciPy HiGHS (already locked), shapely, Neo4j 5 Community, pytest, ruff. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`. Relevant sections:
- **§6, multi-objective:**
  - f1 = € fuel + ETS; f2 = hours ashore; f3 = the maximum Hs met (bottleneck).
  - Safety is a hard constraint.
  - ε-constraint: min f1 s.t. f2 ≥ ε, and "le dual de la contrainte ε est la pente du front de Pareto".
  - The bottleneck comfort is solved "exactement par élagage d'arcs + plus court chemin".
  - Each front point is "un scénario enregistré (paramètres + `Route` dans le KG)", and runs are compared side by side (KPI, speeds, duals).
- **§5.1, KG:**
  - `Route` (id, scenario_id, kind, totals) and `Leg` (id, seq, nm, t_h, v_kn, fuel_t, co2_t, ets_factor, geometry).
  - Relationships: `HAS_LEG {seq}`, `DEPARTS_FROM`, `ARRIVES_AT`, `CROSSES {nm_inside}` and `OF_SCENARIO`.
  - Scenario carries params_hash.
- **§9.2:** "ε-contrainte : front monotone".
- **§11:** P6 = "ε-contrainte, enregistrement/comparaison de scénarios, write-back KG", demonstrated as "front + comparaison".
- **§15.9:** w_i is replaced by the ε-constraint.

**Follow-ups taken from `docs/superpowers/plans/2026-11-29-p5-followups.md`, all P6:**
- `--map-hour` is ignored by m2.
- A jointly infeasible window set names no leg.
- `M2Settings` validation lives only in `m2_settings`, and `p_hotel_mw` is unchecked.
- The NoRoute line mixes two pass counters in English.

**Not in P6:**
- The dashboard and the weighted-sum sliders (P9). The weighted sum stays reachable through `ScheduleProblem.shore_value_eur_per_h`.
- The E1/E4/E5 experiments and Q9 `in_force_from` (P10).
- M2-DAG (P7), M3 (P8), the hand-written simplex (P5b).
- The cumulated comfort (excluded by §6: resource-constrained shortest path, NP-hard).

**Decisions this plan takes (executors: these are settled):**
- **D1.** f2 = total hours ashore Σ_i (D_i − A_i), every call weighted 1. The seed has no per-call weight; §15.9 replaces w_i by ε.
  - Cost if wrong: add a weight vector to the `ashore` row.
- **D2.** The ε front reuses the base plan's routes, one LP per ε. Each point's routes are re-timed, not re-routed, and a point whose re-timed route breaks H_safe or W_safe shows "Dans les limites = False".
  - Cost if wrong: such a point would need a detour that only a full re-plan finds.
- **D3.** The comfort front re-runs the fixed point at each H_max of `pareto.comfort_h_max_m` (assumed policy grid). No monotonicity is asserted, because M1's fixed point is not a global optimum (spec §3).
- **D4.** `Scenario` nodes stay the seeded weather snapshots. A run's parameters, `params_hash` and totals live on its runtime `Route`, linked `OF_SCENARIO` to its weather `Scenario`. This deviates from §5.1, which puts eua_price/params_hash on Scenario, so that a re-seed never drops saved runs.
- **D5.** The KG is the only store of saved runs. Integration tests wipe it; `make seed` keeps saved runs.

## Global Constraints

- **Running code:**
  - All Python runs in Docker through `make` (`make test`, `make test-int`, `make lint`, `make check-clean`); never `uv run` or python on the host.
  - A single unit test file: `docker compose -f docker/docker-compose.yml --env-file .env run --rm --no-deps dev uv run pytest <path> -v`.
  - A single integration test file: the same command without `--no-deps` (it starts Neo4j).
  - Unit tests never touch the network or Neo4j.
  - Integration tests wipe the graph; run `make seed` before any CLI run.
- **Text:**
  - Everything printed for the user, and the messages of `ScheduleInfeasible` and `NoRoute`, is French.
  - Docstrings, code comments and `ValueError` texts for programming errors stay English, as in P0–P5.
- **Data honesty:**
  - Docs quote only values measured by a command run in this phase.
  - Assumed values carry **[H]**. The comfort grid and H_safe = 5 m are company-policy assumptions.
- **Commits:** no AI attribution and no Co-Authored-By line in any commit, README or comment.
- **No new dependency.** `shapely.to_wkt` / `shapely.from_wkt` and `hashlib` are already available.
- **LP row names already used by P5** (do not rename): `dep_0`, `leg_k`, `t_end`, `tan_k_j`, `vmax_k`, `vmin_k`, `arr_lo_i`, `arr_hi_i`, `dep_lo_i`, `dep_hi_i`, `stay_i`. The new row is `ashore`, added last.
- **Duals:** value = −marginal, as in P5 `HourValue`.
- **Itinerary id:** `cfg["itinerary"]["id"]` (= `MSC-MERAVIGLIA-2026-07-20`, the published `Route` id).

## Review Focus

The five failure modes most likely to bite a user, each pinned by a test in the task that owns the code:

1. **Windows with zero tolerance** (`window_tol_h = 0`): no room between the cheapest and the maximum hours ashore. Expected: a one-point front and no division by zero. Task 5, `test_zero_tolerance_gives_a_one_point_front`.
2. **Saving a run whose weather scenario is not in the graph** (graph not seeded, or a scenario added after the seed). Expected: a French error and nothing written. Task 8, `test_save_refuses_a_missing_scenario_and_writes_nothing`.
3. **`make seed` after saving runs.** Expected: every saved run is still there with its legs. Task 8, `test_seed_keeps_saved_runs`.
4. **A KPI that is NaN** (route weather unknown) through the KG. Expected: read back as NaN, never 0 or a crash. Task 8, `test_nan_kpis_round_trip`.
5. **A run id equal to the published route id.** Expected: refused, and the published route is untouched. Task 8, `test_save_refuses_the_published_route`.

---

### Task 1: Settings validation, French NoRoute, pass labels, no `--map-hour` in m2

**Files:**
- Modify: `src/cruise/models/schedule.py` (`M2Settings`, `m2_settings`, `plan_cruise`)
- Modify: `src/cruise/models/routing.py:268-271` (NoRoute message)
- Modify: `src/cruise/models/m1.py:173-181` (`_parser`)
- Modify: `src/cruise/models/m2.py:270` (call `_parser(..., map_hour=False)`)
- Test: `tests/unit/test_m2_cruise.py`, `tests/unit/test_route_leg.py`, `tests/unit/test_cruise_plan.py:103`, `tests/unit/test_m2_tables.py`

**Interfaces:**
- Produces:
  - `M2Settings.__post_init__` validates every field, so `dataclasses.replace` is checked too. `m2_settings(params, cfg, ship) -> M2Settings` only builds the instance.
  - `_parser(scenarios: list[str], h_safe_m: float, egcs_default: str, map_hour: bool = True) -> argparse.ArgumentParser`.
  - `plan_cruise` errors are prefixed `"passe {j} du point fixe M1 ↔ M2 : "`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_m2_cruise.py
VALID = M2Settings(window_tol_h=1.0, v_min_kn=10.0, v_max_kn=21.8, p_hotel_mw=12.0, tangents=12,
                   refine_tangents=True, max_passes=3, tol_h=0.25, shore_power_ports=())

@pytest.mark.unit
@pytest.mark.parametrize("field,value", [
    ("window_tol_h", -1.0), ("window_tol_h", float("nan")), ("v_min_kn", 0.0), ("v_min_kn", 30.0),
    ("tangents", 1), ("refine_tangents", "yes"), ("max_passes", 0), ("tol_h", 0.0),
    ("p_hotel_mw", 0.0), ("p_hotel_mw", float("nan")),
])
def test_settings_reject_bad_values(field, value):
    with pytest.raises(ValueError, match=field.split("_kn")[0]):
        dataclasses.replace(VALID, **{field: value})

# tests/unit/test_route_leg.py — same storm-everywhere set-up as test_storm_everywhere_raises_no_route
    with pytest.raises(NoRoute, match=r"^aucune route MRS → BCN dans le scénario calm avec "
                                      r"Hs ≤ 5\.0 m et vent ≤ 45\.0 kn \(passe M1 1\)$"):

# tests/unit/test_m2_tables.py
@pytest.mark.unit
def test_m2_main_rejects_map_hour():
    with pytest.raises(SystemExit) as exc:
        m2.main(["calm", "--map-hour", "9"])
    assert exc.value.code == 2
```

In `tests/unit/test_cruise_plan.py:103`, change only the match, to `r"^passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN"`.

- [ ] **Step 2: Run them and see them fail**

Run: the single-file command on `tests/unit/test_m2_cruise.py tests/unit/test_route_leg.py tests/unit/test_cruise_plan.py tests/unit/test_m2_tables.py`
Expected: the new cases FAIL. `max_passes=0` and `p_hotel_mw` don't raise; the messages and the parser are unchanged.

- [ ] **Step 3: Implement**

- **`M2Settings.__post_init__`:** carries every check now in `m2_settings`, in the same order with the same texts. Add `tangents` must be an `int`, and `p_hotel_mw {v} must be finite and > 0`. `m2_settings` drops its checks.
- **NoRoute in `route_leg`:** `f"aucune route {a} → {b} dans le scénario {sid} avec Hs ≤ {h_max_m} m et vent ≤ {w_max_kn} kn (passe M1 {p})"`.
- **`plan_cruise`:** both re-raises use the prefix `f"passe {j} du point fixe M1 ↔ M2 : "`.
- **`_parser`:** adds `--map-hour` only when `map_hour`; `m2.main` passes `map_hour=False`.

- [ ] **Step 4: Run them and see them pass**, then `make test`
Expected: PASS. The other suites are unchanged; `test_storm_everywhere_raises_no_route`'s old pattern still matches.

- [ ] **Step 5: Commit** — `fix: M2Settings validated on every instance; French NoRoute with the M1 pass; m2 has no --map-hour`

---

### Task 2: Infeasible windows named in French (negative cycle, course Ch8)

**Files:**
- Modify: `src/cruise/models/bellman_ford.py` (`NegativeCycle.cycle`)
- Modify: `src/cruise/models/m2_lp.py` (`ScheduleConflict`, `schedule_conflict`, French `_check_legs`, `_solve` status 2)
- Test: `tests/unit/test_bellman_ford.py`, `tests/unit/test_m2_lp.py:143,150,158`, `tests/unit/test_cruise_plan.py:125`

**Interfaces:**
- Produces:
  - `NegativeCycle.cycle: list[int]`: the absorbing circuit's nodes in arc order, each node once; the last node connects back to the first.
  - `@dataclass(frozen=True) class ScheduleConflict`, with:
    - `events: tuple[str, ...]`;
    - `deficit_h: float`;
    - `message() -> str`.
  - `schedule_conflict(prob: ScheduleProblem) -> ScheduleConflict | None`.
  - `solve_schedule` raises `ScheduleInfeasible(conflict.message())` when HiGHS reports infeasible and a conflict exists.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_bellman_ford.py
@pytest.mark.unit
def test_negative_cycle_reports_its_nodes():
    arcs = [(0, 1, 1.0), (1, 2, -3.0), (2, 1, 1.0), (2, 3, 1.0)]
    with pytest.raises(NegativeCycle) as exc:
        bellman_ford(4, arcs, 0)
    cyc = exc.value.cycle
    w = {(u, v): c for u, v, c in arcs}
    pairs = list(zip(cyc, cyc[1:] + cyc[:1]))
    assert set(cyc) == {1, 2} and all(p in w for p in pairs) and sum(w[p] for p in pairs) < 0

# tests/unit/test_m2_lp.py
@pytest.mark.unit
def test_joint_window_conflict_is_named(cm):
    prob = toy_problem(cm, [190.0, 480.0, 200.0], [1.0, 0.5, 1.0], THREE)
    assert schedule_conflict(prob) is None
    bad = replace(prob, min_stay_h=np.array([13.0, 10.0]))  # call 1 can stay at most 24 - 12 = 12 h
    c = schedule_conflict(bad)
    assert c.events[0] == "T0" and set(c.events) == {"T0", "départ P1", "arrivée P1"}
    assert c.deficit_h == pytest.approx(1.0, abs=1e-9)
    with pytest.raises(ScheduleInfeasible,
                       match=r"^horaires incompatibles le long de T0 → .* : il manque 1\.00 h"):
        solve_schedule(bad)
```

Change only the matches of the existing tests:
- `test_m2_lp.py:143` → `r"trajet 1 \(P0 → P1\)"`;
- `test_m2_lp.py:150` → `r"trajet 2 \(P1 → P2\)"`;
- `test_m2_lp.py:158` (was `"HiGHS"`) → `"horaires incompatibles"`;
- `test_cruise_plan.py:125` → `r"^passe 1 du point fixe M1 ↔ M2 : trajet 1 \(MRS → BCN\)"`.

- [ ] **Step 2: Run them and see them fail**
Expected: FAIL. `cycle` doesn't exist, `schedule_conflict` isn't defined, and the messages are English.

- [ ] **Step 3: Implement**

- **`bellman_ford`:** after the n pred steps land on `node`, walk `pred` from `node` until it returns, then reverse that walk to get arc order. Set `exc.cycle`; the message is unchanged.
- **`_check_legs` messages, same values:**
  - `f"trajet {k} ({leg.a} → {leg.b}) : {leg.nm:.1f} nm demandent {fastest:.2f} h à {v_max:g} kn, ses fenêtres en laissent au plus {longest:.2f} h"`;
  - `f"trajet {k} ({leg.a} → {leg.b}) : {leg.nm:.1f} nm prennent au plus {slowest:.2f} h à {prob.v_min_kn:g} kn, ses fenêtres en imposent au moins {shortest:.2f} h"`.
- **`schedule_conflict`:** every non-tangent row of M2-PL is a difference constraint x_v − x_u ≤ w, i.e. arc (u, v, w). Build the graph and run `bellman_ford` from a super-source:
  - **Nodes:**
    - T0 = 0, labelled `"T0"`;
    - D_k = 1 + k for k = 0..m−1, labelled `f"départ {prob.legs[k].a}"`;
    - A_k = m + k for k = 1..m, labelled `f"arrivée {prob.legs[k-1].b}"`;
    - the super-source s = 2m + 1, with arcs (s, v, 0) to every other node.
  - **Arcs:**
    - (T0, D_0, dep0), (D_0, T0, −dep0);
    - (T0, A_m, t_end), (A_m, T0, −t_end);
    - per leg k: (A_k, D_{k−1}, −nm/v_max_k) and (D_{k−1}, A_k, nm/v_min);
    - per call i: (T0, A_i, arr_hi), (A_i, T0, −arr_lo), (T0, D_i, dep_hi), (D_i, T0, −dep_lo), (D_i, A_i, −min_stay).
  - **Slack:** add `_EPS_H` to every weight, so that exact-zero circuits from round-off are not absorbing. Compute `deficit_h` = −Σ (unslackened weight) along the cycle.
  - **Rotation:** start `events` at `"T0"` when it is on the cycle.
- **`ScheduleConflict.message()`:** `f"horaires incompatibles le long de {' → '.join(events)} : il manque {deficit_h:.2f} h (fenêtres, escales minimales, vitesses limites et fin de croisière)"`.
- **`_solve` on `res.status == 2`:** raise from the conflict if there is one. Otherwise keep the `ScheduleInfeasible(f"HiGHS : {res.message}")` fallback; Task 3 inserts its ε case before it.

- [ ] **Step 4: Run them and see them pass**, then `make test`
Expected: PASS.

- [ ] **Step 5: Commit** — `feat: infeasible M2 windows named in French by the negative cycle of their difference constraints`

---

### Task 3: ε-constraint row on hours ashore, its dual and the maximum

**Files:**
- Modify: `src/cruise/models/m2_lp.py`
- Modify: `src/cruise/models/m2.py` (`row_label`)
- Test: `tests/unit/test_m2_pareto_lp.py` (new), `tests/unit/test_m2_tables.py`

**Interfaces:**
- Consumes: `schedule_conflict` (Task 2).
- Produces:
  - `ScheduleProblem.ashore_min_h: float | None = None`, the last field. When it is set, the LP gets the `<=` row `ashore` with coefficients +1 on each A_i and −1 on each D_i, i = 1..m−1, and rhs −ε, added after the `stay_i` rows.
  - `max_ashore_h(prob: ScheduleProblem) -> float`: the maximum Σ_i (D_i − A_i) under every row except `ashore`, by HiGHS. It raises `ScheduleInfeasible` like `solve_schedule`.
  - `ashore_value(prob, sched, delta_h=1e-3) -> HourValue`, row `"ashore"`:
    - dual = −marginal;
    - plus = (cost(ε+δ) − cost(ε))/δ;
    - minus = (cost(ε) − cost(ε−δ))/δ, NaN when ε − δ < 0 or the re-solve is infeasible;
    - re-solves on `sched.taus`;
    - `ValueError` when `prob.ashore_min_h is None`.
  - `value_of_hour` appends `ashore_value` after `t_end` when `ashore_min_h` is set.
  - `row_label("ashore", ports)` returns `"Heure à terre en plus, contrainte ε (coût)"`.
  - `_solve` on status 2, with no conflict and `ashore_min_h` set, raises `ScheduleInfeasible(f"aucun horaire n'atteint {ε:.2f} h à terre (maximum {max_ashore_h(prob):.2f} h)")`.

- [ ] **Step 1: Write the failing tests** (`tests/unit/test_m2_pareto_lp.py`)

```python
TOY = dict(nms=[190.0, 480.0, 200.0], ets=[1.0, 0.5, 1.0], pub=THREE)

def _ashore(sched):
    return float(np.sum(sched.dep_h[1:] - sched.arr_h[:-1]))

@pytest.mark.unit
def test_no_epsilon_leaves_the_lp_unchanged(cm):
    prob = toy_problem(cm, **TOY)
    assert "ashore" not in solve_schedule(prob).marginals

@pytest.mark.unit
def test_slack_epsilon_changes_nothing(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    s = solve_schedule(replace(prob, ashore_min_h=_ashore(base) - 1.0))
    assert s.objective_eur == pytest.approx(base.objective_eur, rel=1e-9)
    assert abs(s.marginals["ashore"]) < 1e-6

@pytest.mark.unit
def test_binding_epsilon_sets_the_hours_ashore_and_its_dual_is_the_slope(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    p = replace(prob, ashore_min_h=_ashore(base) + 2.0)
    s = solve_schedule(p)
    assert _ashore(s) == pytest.approx(p.ashore_min_h, abs=1e-6)
    assert s.objective_eur > base.objective_eur
    hv = ashore_value(p, s)
    assert hv.row == "ashore" and hv.dual_eur_per_h > 0 and between_one_sided(hv)
    assert value_of_hour(p, s)[-1].row == "ashore"

@pytest.mark.unit
def test_max_ashore_and_an_epsilon_past_it(cm):
    prob = toy_problem(cm, **TOY)
    assert max_ashore_h(prob) == pytest.approx(24.0, abs=1e-6)
    with pytest.raises(ScheduleInfeasible,
                       match=r"^aucun horaire n'atteint 24\.50 h à terre \(maximum 24\.00 h\)$"):
        solve_schedule(replace(prob, ashore_min_h=24.5))

@pytest.mark.unit
@pytest.mark.parametrize("eps", [-1.0, float("nan")])
def test_bad_epsilon_rejected(cm, eps):
    with pytest.raises(ValueError, match="ashore_min_h"):
        replace(toy_problem(cm, **TOY), ashore_min_h=eps)

@pytest.mark.unit
def test_epsilon_needs_a_call(cm):
    one = toy_problem(cm, [190.0], [1.0], dict(pub_dep_h=np.array([0.0]), pub_arr_h=np.array([13.0])))
    with pytest.raises(ValueError, match="ashore_min_h"):
        replace(one, ashore_min_h=0.0)
```

In `test_m2_tables.py`, add `row_label("ashore", ["P0", "P1", "P2"]) == "Heure à terre en plus, contrainte ε (coût)"`.

- [ ] **Step 2: Run them and see them fail** (single-file command on both files)
Expected: FAIL (`ashore_min_h` unknown).

- [ ] **Step 3: Implement**

- Validate in `ScheduleProblem.__post_init__`: `ashore_min_h` is None, or finite and ≥ 0; when it is set, m ≥ 2.
- `max_ashore_h` reuses `_lp(replace(prob, ashore_min_h=None), _grid(prob))` with a new cost vector: −1 on each D_i and +1 on each A_i, i ≥ 1. The `y` columns cost 0.
- Document the `ashore` sense in the `HourValue` docstring.

- [ ] **Step 4: Run them and see them pass**, then `make test`
Expected: PASS; all P5 M2 tests unchanged.

- [ ] **Step 5: Commit** — `feat: M2-PL epsilon-constraint on hours ashore, its dual and the maximum hours ashore`

---

### Task 4: Re-time a fixed route

**Files:**
- Modify: `src/cruise/models/routing.py`
- Test: `tests/unit/test_route_leg.py`

**Interfaces:**
- Produces `retime_route(router: LegRouter, gw: GraphWeather, cm: CostModel, route: LegRoute, *, t_dep_h: float, v_kn: float, ets_factor: float, h_max_m: float, w_max_kn: float) -> LegRoute`:
  - **Path:** the same `path`, `line` and arcs.
  - **Hours:** node hours = t_dep_h + cumulative nm along the path / v_kn.
  - **Weather and totals:** weather is read at each arc tail's hour; totals come from `_route_totals`; `eta_h`, `arc_hs` and `within_limits` follow the same rules as `route_leg`.
  - **Copied from `route`:** `passes` and `converged`.
  - **Raises:** the same input `ValueError`s as `route_leg` (t_dep_h, v_kn, h_max_m, w_max_kn), and the same `SnapshotError` when a route arc's hour leaves the weather window.

- [ ] **Step 1: Write the failing tests** (reuse the module's `calm`, `mid` and `h_mid` fixtures and `KW`)

```python
@pytest.mark.unit
def test_retime_at_its_own_hours_is_the_same_route(router, calm_gw, cm, calm):
    r = retime_route(router, calm_gw, cm, calm, **KW)
    assert r.path == calm.path and np.allclose(r.node_hours, calm.node_hours, rtol=1e-12)
    for f in ("nm", "eta_h", "fuel_t", "cost_eur", "max_hs_m", "exposure_h"):
        assert getattr(r, f) == pytest.approx(getattr(calm, f), rel=1e-12)

@pytest.mark.unit
def test_retime_reads_the_weather_at_the_new_hours(router, cm, scen, sea_graph, calm, mid, h_mid):
    lat, lon = sea_graph.lat[mid], sea_graph.lon[mid]
    during = with_storm(scen["calm"], lat, lon, 30.0, hours=range(int(h_mid) - 3, int(h_mid) + 4))
    gw = graph_weather(sea_graph, during, 40.0)
    hit = retime_route(router, gw, cm, calm, **KW)
    late = retime_route(router, gw, cm, calm, **{**KW, "t_dep_h": 12.0})
    assert hit.max_hs_m == 7.0 and not hit.within_limits
    assert late.max_hs_m == 0.0 and late.within_limits and late.node_hours[0] == 12.0

@pytest.mark.unit
def test_retime_rejects_a_zero_speed(router, calm_gw, cm, calm):
    with pytest.raises(ValueError, match="v_kn"):
        retime_route(router, calm_gw, cm, calm, **{**KW, "v_kn": 0.0})
```

- [ ] **Step 2: Run them and see them fail**
Expected: FAIL (`retime_route` isn't defined).

- [ ] **Step 3: Implement**

Extract `route_leg`'s final block into a private `_leg_route(...)` that takes the path, arcs and node hours, and call it from both functions. Every existing `route_leg` test must pass unchanged.

- [ ] **Step 4: Run them and see them pass**, then `make test`
Expected: PASS.

- [ ] **Step 5: Commit** — `feat: retime_route re-reads a fixed route's weather at new hours`

---

### Task 5: The ε front (cost vs hours ashore)

**Files:**
- Create: `src/cruise/models/pareto.py`
- Test: `tests/unit/test_pareto.py` (new)

**Interfaces:**
- Consumes: `ashore_min_h`, `max_ashore_h` and `ashore_value` (Task 3); `retime_route` (Task 4).
- Produces:
  - `@dataclass(frozen=True, eq=False) class ParetoPoint` with:
    - `epsilon_h: float`;
    - `problem: ScheduleProblem` (with `ashore_min_h = epsilon_h`);
    - `schedule: Schedule`;
    - `cost: ScheduleCost` (exact, `evaluate_schedule`);
    - `slope: HourValue` (row `ashore`).
  - `pareto_front(prob: ScheduleProblem, base: Schedule, points: int = 11, delta_h: float = 1e-3) -> list[ParetoPoint]`:
    - `base` is the optimum of `prob`.
    - lo = the hours ashore of `base`; hi = `max_ashore_h(prob)`.
    - ε = `np.linspace(lo, hi - 1e-6, points)`, or the single point lo when hi − lo ≤ 1e-6.
    - `ValueError` when `points < 2` or `prob.ashore_min_h` is set.
  - `retime_routes(router, gw, cm, prob: ScheduleProblem, routes: list[LegRoute], sched: Schedule, *, h_max_m: float, w_max_kn: float) -> list[LegRoute]`: leg k is re-timed at `sched.dep_h[k]`, `sched.v_kn[k]` and `prob.legs[k].ets_factor`.
  - `PARETO_COLUMNS = ["ε (h à terre)", "Heures à terre", "Coût total (€)", "Écart au moins cher (€)", "Pente duale (€/h)", "Diff. finie +δ (€/h)", "Diff. finie −δ (€/h)", "Hs max (m)", "Dans les limites"]`.
  - `pareto_table(points: list[ParetoPoint], routes: list[list[LegRoute]]) -> pd.DataFrame`: one row per point.
    - "Écart au moins cher" = cost − first point's cost.
    - "Hs max" = `np.fmax.reduce` over the point's routes.
    - "Dans les limites" = all routes `within_limits`.

- [ ] **Step 1: Write the failing tests**

```python
TOY = dict(nms=[190.0, 480.0, 200.0], ets=[1.0, 0.5, 1.0], pub=THREE)

def _check_front(front, base_cost):
    costs = [p.cost.total_eur for p in front]
    slopes = [p.slope.dual_eur_per_h for p in front]
    assert costs[0] == pytest.approx(base_cost, rel=1e-7)  # refined optimum, possibly another vertex
    assert all(b >= a - 1e-6 * abs(a) for a, b in zip(costs, costs[1:]))  # §9.2: front monotone
    assert all(s >= -1e-6 for s in slopes)
    assert all(b >= a - 0.02 * abs(a) - 1.0 for a, b in zip(slopes, slopes[1:]))  # convex value
    assert all(p.cost.ashore_h >= p.epsilon_h - 1e-6 for p in front)

@pytest.mark.unit
def test_toy_front_runs_from_the_cheapest_to_the_maximum_hours_ashore(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    front = pareto_front(prob, base, points=5)
    assert len(front) == 5 and front[-1].cost.ashore_h >= 24.0 - 1e-5
    _check_front(front, evaluate_schedule(prob, dep_h=base.dep_h, arr_h=base.arr_h).total_eur)
    assert all(between_one_sided(p.slope) for p in front[1:-1])

@pytest.mark.unit
def test_zero_tolerance_gives_a_one_point_front(cm):  # Review Focus 1
    prob = toy_problem(cm, **TOY, tol=0.0, refine=True)
    assert len(pareto_front(prob, solve_schedule(prob), points=5)) == 1

@pytest.mark.unit
def test_front_rejects_bad_arguments(cm):
    prob = toy_problem(cm, **TOY)
    base = solve_schedule(prob)
    with pytest.raises(ValueError, match="points"):
        pareto_front(prob, base, points=1)
    with pytest.raises(ValueError, match="ashore_min_h"):
        pareto_front(replace(prob, ashore_min_h=20.0), base)

@pytest.mark.unit
def test_calm_cruise_front_and_table(calm_plan, router, calm_gw, cm):
    front = pareto_front(calm_plan.problem, calm_plan.schedule, points=6)
    _check_front(front, calm_plan.optimised.total_eur)
    routes = [retime_routes(router, calm_gw, cm, p.problem, calm_plan.routes, p.schedule,
                            h_max_m=5.0, w_max_kn=45.0) for p in front]
    t = pareto_table(front, routes)
    assert list(t.columns) == PARETO_COLUMNS and len(t) == 6
    assert t["Écart au moins cher (€)"].iloc[0] == 0.0 and t["Dans les limites"].all()
```

- [ ] **Step 2: Run them and see them fail**
Expected: FAIL (module missing).

- [ ] **Step 3: Implement** `pareto.py`, using the interfaces above. Each point uses `solve_schedule(replace(prob, ashore_min_h=ε))`, which keeps `prob.refine`, then `evaluate_schedule` and `ashore_value`.

- [ ] **Step 4: Run them and see them pass**, then `make test`
Expected: PASS.

- [ ] **Step 5: Commit** — `feat: epsilon-constraint Pareto front of cost vs hours ashore with its dual slopes`

---

### Task 6: The comfort front (cost vs maximum Hs, bottleneck)

**Files:**
- Modify: `src/cruise/models/pareto.py`
- Test: `tests/unit/test_pareto.py`

**Interfaces:**
- Consumes: `CruisePlan`, `NoRoute`, `ScheduleInfeasible`.
- Produces:
  - `@dataclass(frozen=True, eq=False) class ComfortPoint` with:
    - `h_max_m: float`;
    - `plan: CruisePlan | None`;
    - `failure: str | None` (French reason when `plan` is None).
  - `comfort_front(plan_at: Callable[[float], CruisePlan], h_values: Sequence[float]) -> list[ComfortPoint]`:
    - Calls `plan_at` on each value in decreasing order.
    - Catches `NoRoute` as `f"aucune route M1 : {exc}"` and `ScheduleInfeasible` as `f"aucun horaire : {exc}"`.
    - Raises `ValueError` unless every value is finite and > 0, with no duplicates.
  - `COMFORT_COLUMNS = ["Hs max autorisée (m)", "Hs max rencontrée (m)", "Heures au-dessus de H_comf", "Coût total (€)", "Écart au moins contraint (€)", "Convergé", "Statut"]`.
  - `comfort_table(points: list[ComfortPoint]) -> pd.DataFrame`:
    - "Hs max rencontrée" = `np.fmax.reduce` of the routes' `max_hs_m`.
    - "Heures au-dessus" = Σ `exposure_h`.
    - "Écart" is relative to the first point that has a plan.
    - "Statut" is `"ok"` or the failure.
    - Rows without a plan have NaN numbers and `Convergé` False.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
def test_comfort_front_reports_the_values_without_a_plan(calm_plan):
    def plan_at(h):
        if h < 4.0:
            raise NoRoute("x")
        return calm_plan
    pts = comfort_front(plan_at, [3.5, 5.0, 4.0])
    assert [p.h_max_m for p in pts] == [5.0, 4.0, 3.5]
    assert pts[2].plan is None and pts[2].failure == "aucune route M1 : x"
    t = comfort_table(pts)
    assert list(t.columns) == COMFORT_COLUMNS and list(t["Statut"]) == ["ok", "ok", "aucune route M1 : x"]
    assert t["Écart au moins contraint (€)"].iloc[1] == 0.0 and np.isnan(t["Coût total (€)"].iloc[2])

@pytest.mark.unit
@pytest.mark.parametrize("bad", [[5.0, 0.0], [5.0, float("nan")], [5.0, 5.0]])
def test_comfort_front_rejects_bad_values(calm_plan, bad):
    with pytest.raises(ValueError):
        comfort_front(lambda h: calm_plan, bad)
```

- [ ] **Step 2–4:** Run the tests and see them fail; implement; run them and see them pass, then `make test`.
- [ ] **Step 5: Commit** — `feat: comfort front, cost vs the maximum Hs allowed (bottleneck pruning)`

---

### Task 7: Run records, parameter hash and comparison

**Files:**
- Create: `src/cruise/models/runs.py`
- Test: `tests/unit/test_runs.py` (new)

**Interfaces:**
- Consumes: `CruisePlan`, `M2Settings`, `ScheduleProblem`, `Schedule`, `ScheduleCost`, `LegRoute`, `HourValue`, `row_label` (m2), `Param`.
- Produces:
  - `RUN_KINDS = ("optimised", "pareto")`.
  - `TOTAL_KEYS = ("nm", "fuel_t", "co2_t", "fuel_eur", "ets_eur", "total_eur", "ashore_h", "exposure_h", "max_hs_m", "lp_gap")`.
  - `TOTAL_LABELS: dict[str, str]`, in that order: "Distance (nm)", "Carburant (t)", "CO₂ (t)", "Coût carburant (€)", "Coût ETS (€)", "Coût total (€)", "Heures à terre", "Heures au-dessus de H_comf", "Hs max (m)", "Écart PL / exact".
  - `@dataclass(frozen=True) class LegRecord`, fields `seq: int`, `a: str`, `b: str`, `nm`, `dep_h`, `arr_h`, `v_kn`, `fuel_t`, `co2_t`, `eur`, `ets_factor`, `max_hs_m` (floats), `within_limits: bool`, `wkt: str`.
  - `@dataclass(frozen=True) class RunRecord`, fields `run_id`, `kind`, `scenario_id`, `params: dict[str, float | int | str | bool | None]`, `params_hash: str`, `totals: dict[str, float]`, `legs: tuple[LegRecord, ...]`, `duals: dict[str, float]`, `converged: bool`. `__post_init__` raises `ValueError` when the kind is not in `RUN_KINDS` or the totals keys differ from `TOTAL_KEYS`.
  - `run_id(itinerary_id: str, kind: str, stem: str, epsilon_h: float | None = None) -> str`: `f"{itinerary_id}:{kind}:{stem}"`, plus `f":eps{epsilon_h:.2f}"` when given.
  - `run_params(settings: M2Settings, *, scenario_id: str, egcs: str, h_max_m: float, w_max_kn: float, eua_eur: float, ashore_min_h: float | None) -> dict`: keys `scenario_id`, `egcs`, `h_max_m`, `w_max_kn`, `eua_eur`, `ashore_min_h`, `window_tol_h`, `v_min_kn`, `v_max_kn`, `p_hotel_mw`, `tangents`, `refine_tangents`, `max_passes`, `tol_h`, and `shore_power_ports` (comma-joined str).
  - `params_hash(params: dict, seed_params: dict[str, Param], fields_sha256: str) -> str`: the sha256 hex of `json.dumps({"run": params, "seed": {name: p.value for sorted names}, "weather": fields_sha256}, sort_keys=True, default=str)`.
  - `run_record(*, kind, run_id, scenario_id, params, params_hash, problem, schedule, cost, routes, duals: list[HourValue], converged) -> RunRecord`:
    - **Leg k:**
      - a, b, nm, `max_hs_m` and `within_limits` come from `routes[k]`; `wkt` = `shapely.to_wkt(routes[k].line, rounding_precision=5)`.
      - dep_h, arr_h and v_kn come from `schedule`.
      - fuel_t = `cost.prop_fuel_t[k] + cost.hotel_sea_fuel_t[k]`.
      - co2_t = `cost.prop_fuel_t[k]·problem.legs[k].prop.cf + cost.hotel_sea_fuel_t[k]·problem.legs[k].hotel.cf`.
      - eur = `cost.leg_eur[k]`; ets_factor = `problem.legs[k].ets_factor`.
    - **Totals:**
      - nm = Σ route nm; exposure_h = Σ route exposure_h; max_hs_m = `np.fmax.reduce` over the routes.
      - The other totals come from `cost`.
      - lp_gap = (cost.total_eur − schedule.objective_eur) / cost.total_eur.
    - **Duals:** `{hv.row: hv.dual_eur_per_h}`.
  - `compare_runs(a: RunRecord, b: RunRecord) -> dict[str, pd.DataFrame]`, with keys:
    - `"params"`: columns `["Paramètre", "A", "B"]`, only the keys whose values differ.
    - `"totals"`: columns `["Indicateur", "A", "B", "B − A", "Écart (%)"]`, one row per `TOTAL_KEYS` in order; % is NaN when A is 0.
    - `"legs"`: columns `["Leg", "De", "À", "Départ A (h)", "Départ B (h)", "Vitesse A (kn)", "Vitesse B (kn)", "Δ vitesse (kn)", "nm A", "nm B"]`.
    - `"duals"`: columns `["Contrainte", "A (€/h)", "B (€/h)"]`. A's rows come first, then the rows only B has, labelled by `row_label` with the ports of `a.legs`; NaN where absent.
    - Raises `ValueError(f"les deux runs n'ont pas les mêmes trajets : {…}")` when the legs' `(seq, a, b)` differ.

- [ ] **Step 1: Write the failing tests** (`tests/unit/test_runs.py`). Add two session fixtures to `tests/conftest.py`, since Tasks 8–10 reuse them: `settings` = `m2_settings(params, load_config(), load_ship())`, and the calm record:

```python
@pytest.fixture(scope="session")  # tests/conftest.py
def calm_rec(calm_plan, params, settings):
    p = run_params(settings, scenario_id="calm", egcs="hybrid", h_max_m=5.0, w_max_kn=45.0,
                   eua_eur=calm_plan.problem.eua_eur, ashore_min_h=None)
    vals = value_of_hour(calm_plan.problem, calm_plan.schedule)
    return run_record(kind="optimised", run_id=run_id("MSC-MERAVIGLIA-2026-07-20", "optimised", "m2_calm"),
                      scenario_id="calm", params=p, params_hash=params_hash(p, params, "abc"),
                      problem=calm_plan.problem, schedule=calm_plan.schedule, cost=calm_plan.optimised,
                      routes=calm_plan.routes, duals=vals, converged=calm_plan.converged)

@pytest.mark.unit
def test_run_id_format():
    assert run_id("MSC-MERAVIGLIA-2026-07-20", "pareto", "m2_calm", 47.5) == \
        "MSC-MERAVIGLIA-2026-07-20:pareto:m2_calm:eps47.50"

@pytest.mark.unit
def test_calm_record_adds_up(calm_rec, calm_plan):
    assert [leg.seq for leg in calm_rec.legs] == [1, 2, 3, 4, 5, 6]
    assert calm_rec.totals["total_eur"] == calm_plan.optimised.total_eur
    fuel = sum(leg.fuel_t for leg in calm_rec.legs) + calm_plan.optimised.berth_fuel_t.sum()
    assert fuel == pytest.approx(calm_plan.optimised.fuel_t, rel=1e-12)
    assert set(calm_rec.duals) >= {"stay_1", "t_end"}

@pytest.mark.unit
def test_params_hash_follows_every_input(params, settings):
    p = run_params(settings, scenario_id="calm", egcs="hybrid", h_max_m=5.0, w_max_kn=45.0,
                   eua_eur=90.0, ashore_min_h=None)
    h = params_hash(p, params, "abc")
    assert len(h) == 64 and h == params_hash(dict(p), params, "abc")
    assert h != params_hash({**p, "ashore_min_h": 47.5}, params, "abc")
    assert h != params_hash(p, params, "abd")
    name = sorted(params)[0]
    assert h != params_hash(p, {**params, name: dataclasses.replace(params[name], value=-1)}, "abc")

@pytest.mark.unit
def test_compare_with_itself_and_with_other_legs(calm_rec):
    c = compare_runs(calm_rec, calm_rec)
    assert c["params"].empty and (c["totals"]["B − A"] == 0).all()
    assert (c["legs"]["Δ vitesse (kn)"] == 0).all()
    with pytest.raises(ValueError, match="mêmes trajets"):
        compare_runs(calm_rec, dataclasses.replace(calm_rec, legs=calm_rec.legs[:-1]))

@pytest.mark.unit
def test_bad_kind_rejected(calm_rec):
    with pytest.raises(ValueError, match="kind"):
        dataclasses.replace(calm_rec, kind="recovery")
```

- [ ] **Step 2–4:** Run the tests and see them fail; implement; run them and see them pass, then `make test`.
- [ ] **Step 5: Commit** — `feat: run records with a parameter hash, and side-by-side comparison of two runs`

---

### Task 8: Write runs back to the knowledge graph

**Files:**
- Create: `src/cruise/kg/runs.py`
- Test: `tests/integration/test_runs.py` (new)

**Interfaces:**
- Consumes: `RunRecord`, `LegRecord`, `RUN_KINDS`, `TOTAL_KEYS` (Task 7); `zone_crossings(line, zones) -> list[{"z", "nm"}]` (`cruise.data.zones`).
- Produces:
  - `save_run(driver: Driver, rec: RunRecord, imo, zones: dict[str, Zone]) -> None`:
    - Runs in one write transaction; `imo` is the seeded ship's key (`load_ship().imo`).
    - **Checks first, then writes:**
      - `ValueError(f"refus d'écraser la route publiée {id}")` if a `Route` with this id exists without `run = true`.
      - `ValueError(f"scénario {sid} ou navire absent du graphe : lancer make seed")` if `Scenario {id: rec.scenario_id}` or `Ship {imo}` is missing. Nothing is written.
    - **Replaces in full:** detach-deletes any earlier run with the same id and its legs.
    - **Creates:**
      - `(Ship)-[:ASSIGNED_TO]->(Route {id, kind, scenario_id, params_hash, converged, run: true})`.
      - The Route also gets each `TOTAL_KEYS` value as a property of the same name, each param as `param_<key>`, `dual_rows: list[str]` and `dual_eur_per_h: list[float]`.
      - `(Route)-[:OF_SCENARIO]->(Scenario)`.
      - Per leg: `Leg {id: f"{run_id}:{seq}", seq, nm, dep_h, arr_h, t_h = arr_h − dep_h, v_kn, fuel_t, co2_t, eur, ets_factor, max_hs_m, within_limits, geometry}`, with `HAS_LEG {seq}`, `DEPARTS_FROM`/`ARRIVES_AT` to the ports `a`/`b`, and `CROSSES {nm_inside}` to every zone of `zone_crossings(shapely.from_wkt(wkt), zones)` that exists in the graph (`RegulatoryZone` or `WeatherZone`, matched by id, as `write_leg_geo` does).
    - **NaN:** every NaN float is written as null.
    - Never sets `seeded`.
  - `load_run(driver: Driver, run_id: str) -> RunRecord`:
    - The exact inverse: null reads back as NaN for floats and None for params.
    - Legs are ordered by seq, with `a`/`b` from the port links.
    - Raises `KeyError(run_id)` when there is no saved run with that id.
  - `RUN_LIST_COLUMNS = ["run_id", "kind", "scenario_id", "total_eur", "ashore_h", "max_hs_m", "converged"]`.
  - `list_runs(driver: Driver) -> pd.DataFrame`: the Routes with `run = true`, sorted by run_id.

- [ ] **Step 1: Write the failing tests** (`tests/integration/test_runs.py`, `pytestmark = pytest.mark.integration`, using the `seeded` fixture). The record is Task 7's `calm_rec`. Tests that must not see each other's writes take their own `run_id` through `dataclasses.replace`.

```python
@pytest.fixture
def rec(calm_rec):
    return calm_rec

def _same(a, b):  # NaN-aware RunRecord equality
    ...  # compare fields; floats with math.isnan(x) and math.isnan(y) or x == y

def test_round_trip(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones)
    assert _same(load_run(seeded, rec.run_id), rec)
    rows, _, _ = seeded.execute_query(
        "MATCH (:Route {id: $id})-[:HAS_LEG]->(l)-[:DEPARTS_FROM]->(p:Port) RETURN l.seq AS s, p.id AS p "
        "ORDER BY s", id=rec.run_id)
    assert [r["p"] for r in rows] == [leg.a for leg in rec.legs]

def test_save_twice_changes_nothing(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones); before = node_counts(seeded)
    save_run(seeded, rec, load_ship().imo, zones)
    assert node_counts(seeded) == before

def test_saved_legs_cross_the_zones(seeded, rec, zones):  # calm leg 1 MRS→BCN crosses the Gulf of Lion
    save_run(seeded, rec, load_ship().imo, zones)
    rows, _, _ = seeded.execute_query(
        "MATCH (:Route {id: $id})-[:HAS_LEG]->(:Leg {seq: 1})-[x:CROSSES]->(z) RETURN count(x) AS n",
        id=rec.run_id)
    assert rows[0]["n"] > 0

def test_nan_kpis_round_trip(seeded, rec, zones):  # Review Focus 4
    legs = (dataclasses.replace(rec.legs[0], max_hs_m=float("nan")),) + rec.legs[1:]
    r = dataclasses.replace(rec, run_id=rec.run_id + ":nan", legs=legs,
                            totals={**rec.totals, "max_hs_m": float("nan")})
    save_run(seeded, r, load_ship().imo, zones)
    got = load_run(seeded, r.run_id)
    assert math.isnan(got.legs[0].max_hs_m) and math.isnan(got.totals["max_hs_m"])

def test_save_refuses_a_missing_scenario_and_writes_nothing(seeded, rec, zones):  # Review Focus 2
    r = dataclasses.replace(rec, run_id=rec.run_id + ":ghost", scenario_id="no_such_scenario")
    with pytest.raises(ValueError, match="make seed"):
        save_run(seeded, r, load_ship().imo, zones)
    with pytest.raises(KeyError):
        load_run(seeded, r.run_id)

def test_save_refuses_the_published_route(seeded, rec, zones):  # Review Focus 5
    r = dataclasses.replace(rec, run_id="MSC-MERAVIGLIA-2026-07-20")
    with pytest.raises(ValueError, match="route publiée"):
        save_run(seeded, r, load_ship().imo, zones)
    rows, _, _ = seeded.execute_query(
        "MATCH (r:Route {id: 'MSC-MERAVIGLIA-2026-07-20'})-[:HAS_LEG]->(l) RETURN r.kind AS k, count(l) AS n")
    assert rows[0]["k"] == "published" and rows[0]["n"] == 6

def test_seed_keeps_saved_runs(seeded, rec, zones):  # Review Focus 3
    r = dataclasses.replace(rec, run_id=rec.run_id + ":kept")
    save_run(seeded, r, load_ship().imo, zones)
    seed_graph(seeded)
    assert _same(load_run(seeded, r.run_id), r)

def test_list_runs(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones)
    t = list_runs(seeded)
    assert list(t.columns) == RUN_LIST_COLUMNS and rec.run_id in set(t["run_id"])
    assert "MSC-MERAVIGLIA-2026-07-20" not in set(t["run_id"])
```

- [ ] **Step 2: Run them and see them fail** (integration file command, no `--no-deps`)
Expected: FAIL (module missing).

- [ ] **Step 3: Implement** `kg/runs.py`, using the interfaces above. The checks run inside the same transaction before any write, so a raise rolls everything back.

- [ ] **Step 4: Run them and see them pass**, then `make test-int`
Expected: all integration tests PASS, including the P2–P5 ones.

- [ ] **Step 5: Commit** — `feat: save, load and list runs in the knowledge graph (runtime Route and Leg nodes)`

---

### Task 9: Shared M2 CLI context, `m2 --save`, `compare` CLI

**Files:**
- Modify: `src/cruise/models/m2.py`
- Create: `src/cruise/models/compare.py`
- Modify: `Makefile` (target `compare`)
- Test: `tests/unit/test_m2_tables.py`, `tests/unit/test_compare_cli.py` (new)

**Interfaces:**
- Consumes: Tasks 1, 7 and 8.
- Produces:
  - `@dataclass(frozen=True, eq=False) class M2Context` with:
    - `args: argparse.Namespace`, `cfg: dict`, `params: dict[str, Param]`, `snap: WeatherSnapshot`, `h_max_m: float`, `w_max_kn: float`, `egcs_default: str`;
    - `calls`, `legs`, `dm`, `ets`, `stays`, `settings`, `router`, `gw`, `cm`, `zones`, `ctx` (`RoutingContext`) and `ports: list[str]`.
  - `m2_context(argv: list[str] | None, prog: str, description: str, add_args: Callable[[argparse.ArgumentParser], None] | None = None) -> M2Context`: the setup that `m2.main` now does from config load to `gw`.
    - Keep its imports function-local: the existing `test_m2_tables.py` main tests monkeypatch `cruise.kg.driver.get_driver`, `cruise.kg.queries.*` and `cruise.models.schedule.plan_cruise`, and must pass unchanged.
  - `plan_with(c: M2Context, h_max_m: float) -> CruisePlan`: `plan_cruise` with the context and `m1_passes=cfg["routing"]["max_passes"]`. It raises `NoRoute` and `ScheduleInfeasible`, and imports `plan_cruise` function-locally so that the tests' fake applies.
  - `plan_or_exit(c: M2Context, h_max_m: float) -> CruisePlan`: calls `plan_with`. On `NoRoute` or `ScheduleInfeasible` it prints the two existing French lines and calls `sys.exit(1)`.
  - `main` imports `save_run`, `load_ship` and `get_driver` function-locally, so monkeypatching `cruise.kg.runs.save_run` takes effect.
  - `hour_value_table(plan, ports, values: list[HourValue] | None = None)`: `values` defaults to `value_of_hour + active_duals`, so `main` computes them once and reuses them for the record.
  - **`m2.main` with `--save`:** after the CSVs:
    - builds `run_record(kind="optimised", run_id=run_id(cfg["itinerary"]["id"], "optimised", stem), …)`;
    - the hash uses `c.snap.manifest["fields_sha256"]`;
    - opens a driver, calls `save_run(driver, rec, load_ship().imo, c.zones)`, closes it;
    - prints `f"Run enregistré dans le graphe : {rec.run_id}"`.
  - **`python -m cruise.models.compare RUN_A RUN_B`:** prints, in this order:
    - `"Paramètres"`, then the `params` table, or `"aucune différence"` when it is empty;
    - `"Totaux"` and the totals table;
    - `"Trajets"` and the legs table;
    - `"Valeur d'une heure"` and the duals table;
    - each table rounded by `m1._printable`.
  - **`compare --list`:** prints `list_runs`.
  - **`compare` with an unknown id:** prints `f"Run absent du graphe : {id} (make compare ARGS=--list)"` and exits 1.
  - **Makefile:** `compare:      ## compare two saved runs: make compare ARGS="<run_a> <run_b>" (or ARGS=--list)` running `$(RUN) dev uv run python -m cruise.models.compare $(ARGS)`.

- [ ] **Step 1: Write the failing tests**
  - `test_m2_tables.py`:
    - `test_main_save_writes_the_run`: fake the KG as the existing main tests do. Fake `plan_cruise` to return the `calm_plan` fixture, and monkeypatch `cruise.kg.runs.save_run` with a recorder. Run `m2.main(["calm", "--save"])`. Assert one call whose record has `run_id == "MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm"`, `kind == "optimised"`, and the line `Run enregistré dans le graphe : MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm` in stdout.
    - `test_main_without_save_writes_nothing`: the recorder is never called.
  - `test_compare_cli.py`, with `get_driver`, `load_run` and `list_runs` monkeypatched on their modules:
    - `test_compare_prints_four_sections(capsys, calm_rec)`: `load_run` returns `calm_rec` for both ids. The stdout contains, in order, `Paramètres`, `aucune différence`, `Totaux`, `Trajets` and `Valeur d'une heure`.
    - `test_compare_unknown_run_exits_1(capsys)`: `load_run` raises `KeyError`; `SystemExit` code 1; `"Run absent du graphe : x"` in stdout.
    - `test_compare_list(capsys)`: the printed text contains the `RUN_LIST_COLUMNS` header names.

- [ ] **Step 2–4:** Run the tests and see them fail; implement; run them and see them pass, then `make test` and `make lint`.
- [ ] **Step 5: Commit** — `feat: shared M2 CLI context; m2 --save writes the run to the graph; compare CLI for two saved runs`

---

### Task 10: Pareto CLI, config, Makefile, README and measured results

**Files:**
- Modify: `src/cruise/models/pareto.py` (`main`)
- Modify: `conf/config.yaml`, `Makefile`, `README.md`, `docs/data-quality.md`
- Test: `tests/unit/test_pareto.py`

**Interfaces:**
- Consumes: `m2_context`, `plan_or_exit`, `m2_header` and `printed_tables` (Task 9); Tasks 5–8.
- Produces:
  - `conf/config.yaml`:
    ```yaml
    pareto:
      points: 11                           # epsilon points of the hours-ashore front (spec §6)
      comfort_h_max_m: [5.0, 4.5, 4.0, 3.5]  # H_max grid of the comfort front [H] company policy
    ```
  - `python -m cruise.models.pareto <scenario> [--h-max M] [--egcs MODE] [--points N] [--comfort] [--save]`:
    - Plans the base with `plan_or_exit` and prints the run header and `m2_header`.
    - Then prints `"Front ε : coût total vs heures à terre (routes du plan de base, re-chronométrées)"` and the `pareto_table`.
    - With `--comfort`, it also prints `"Front confort : coût total vs Hs max autorisée (point fixe M1 ↔ M2 complet à chaque valeur)"` and the `comfort_table` of `comfort_front(lambda h: plan_with(c, h), cfg["pareto"]["comfort_h_max_m"])`.
    - Writes `outputs/{stem}_front.csv`, and `outputs/{stem}_comfort.csv` with `--comfort`, with `stem = output_stem(scenario, args.h_max, egcs, egcs_default, prefix="pareto")`.
    - **With `--save`:**
      - Each front point is saved as kind `pareto`, with `run_id(..., "pareto", output_stem(..., prefix="m2"), epsilon_h)`, its re-timed routes, `value_of_hour(point.problem, point.schedule) + active_duals(...)` as duals, and `converged = base_plan.converged`.
      - Each comfort point with a plan is saved as kind `optimised` with `stem = output_stem(scenario, None if h == h_safe else h, egcs, egcs_default, prefix="m2")`. This is the same id as `m2 --h-max h --save`.
      - Prints one `Run enregistré…` line per saved run.
  - **Makefile:** `pareto:       ## Pareto fronts: make pareto SCENARIO=calm ARGS="--comfort --save"` running `$(RUN) dev uv run python -m cruise.models.pareto $(SCENARIO) $(ARGS)`.

- [ ] **Step 1: Write the failing tests** (`test_pareto.py`). Fake the KG as in Task 9, with `plan_cruise` returning `calm_plan` and `save_run` recorded. Run from the repo root, as the existing m2 main tests do.
  - `test_pareto_main_prints_the_front_and_writes_the_csv(monkeypatch, capsys)`: `pareto.main(["calm", "--points", "4"])`. Then:
    - stdout contains `Front ε` and the `PARETO_COLUMNS` header;
    - `outputs/pareto_calm_front.csv` has 4 rows;
    - the recorder was not called.
  - `test_pareto_main_save_saves_each_point`: `--points 3 --save` gives 3 recorded runs of kind `pareto`, with ids ending `:eps…` and distinct.
  - `test_pareto_main_comfort`: `--comfort --points 2` gives a `Front confort` section with 4 rows (the faked `plan_cruise` serves every H_max).

- [ ] **Step 2–4:** Run the tests and see them fail; implement; run them and see them pass, then `make test`, `make lint` and `make check-clean`.

- [ ] **Step 5: Measure on the real cruise** (Neo4j up; `make seed` first, since integration tests wipe the graph):

```bash
make seed
make pareto SCENARIO=calm ARGS="--comfort --save"
make pareto SCENARIO=mistral_2025_03 ARGS="--comfort --save"
make compare ARGS="--list"
make compare ARGS="MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm MSC-MERAVIGLIA-2026-07-20:optimised:m2_mistral_2025_03"
```

Expected:
- **Both fronts print**, and their first row equals the `make schedule` total of the same scenario.
- **Costs** do not decrease down the ε front.
- **Slopes** never decrease (± 1 €/h).
- **Comfort rows:** a value with no M1 route shows `aucune route M1 : …` (P5 measured NoRoute at H_max 3.5 m on the Mistral replay).
- **`--list`** shows every saved run.
- **The comparison** prints its four sections.

- [ ] **Step 6: Document the measured results**
  - **`README.md`:** a "P6 — Pareto & saved runs" section with the commands above, one sentence per front, and the note that the KG stores the runs (`make seed` keeps them; `make test-int` wipes them).
  - **`docs/data-quality.md`:** a section `## P6 — fronts de Pareto (mesuré le <date of the run>)` that quotes, from the Step 5 output only:
    - for each scenario: the ε range (h), the cost at both ends, and the slope at both ends;
    - the comfort rows;
    - which front points are not within the limits;
    - the calm vs Mistral totals from the comparison.
  - Tag D2's limit (routes re-timed, not re-routed) **[C]** and the comfort grid **[H]**.

- [ ] **Step 7: Commit** — `feat: pareto CLI (epsilon and comfort fronts, --save), make pareto/compare, measured fronts in the docs`

---

## Done when

- `make lint`, `make test`, `make test-int` and `make check-clean` all pass.
- `make pareto` and `make compare` produce the Step 5 outputs on the real cruise.
- `docs/data-quality.md` quotes only those measured values.
- Every follow-up taken from `2026-11-29-p5-followups.md` has a test.
