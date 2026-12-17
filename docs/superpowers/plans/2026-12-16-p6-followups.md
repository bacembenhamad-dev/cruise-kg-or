# P6 follow-ups (deferred review findings)

These are findings from the P6 task reviews and the final whole-branch review that the final fix wave did not take. That wave took the final review's Important finding: saved runs now CROSS the weather zones too, and the 28 runs were regenerated. It also took the README corrections.

## Before the phase named

- **P9 (fronts read from the graph): a front has no identity. Partly done in P9 (display only); the id collision below stays open.** The dashboard groups saved points into a front by run id minus `:eps<NN.NN>`, not by `params_hash` (which includes ε), and labels the front by the part after `:pareto:`.
  - Run ids keep ε to 2 decimals (`runs.py` `run_id`). Two points less than about 0.005 h apart therefore share an id, and the later one replaces the earlier (`DETACH DELETE` in `kg/runs.py`).
  - Re-saving a front with another `--points` or `window_tol_h` leaves the old points beside the new ones. `compare --list` has no `params_hash` column to tell them apart.
  - Fix: replace a front as a unit, refuse duplicate ids, or list a short hash.
- **P9: `compare --list` headers are English.** `RUN_LIST_COLUMNS` are the KG property names. The dashboard relabels them in French. — **done in P9** (the dashboard relabels the run list in French, with an 8-character "Empreinte"; the CLI list keeps the English property names and now also carries `params_hash`)
- **P10 (E5 ablation, E6 sensitivity): `params_hash` misses inputs.**
  - It hashes `parameters.csv`, the run parameters and the weather `fields_sha256`.
  - It does not hash `routing.max_passes`, `routing.weather_max_nm`, or the graph-derived inputs: Q2 ETS factors, Q8 zone rules, Q9 berth rules, itinerary.
  - Two runs that differ only there get the same hash and print "Paramètres : aucune différence".
- **P10: the `lp_gap` row of `make compare` is noise.**
  - The stored value is about 4e-10, so it prints 0.00.
  - Its "Écart (%)" is a ratio of ratios: −30.13 % for calm vs Mistral.
  - Fix: print it in scientific notation or in %, and put NaN in its % column.

## Minor, any later phase

- **Comfort sweep:**
  - An uncaught exception in the sweep (e.g. `SnapshotError` from M1) loses the finished ε front, because its CSV is written after the sweep.
  - The sweep re-plans at the base H_max instead of reusing the base plan.
- **`compare`** does not catch the French "mêmes trajets" `ValueError`. It cannot happen with one itinerary.
- **`weather_zones`** is built on every `m2_context`, with or without `--save`.
- **README:** the front-point id leaves out the optional `_hmax` / `_egcs` suffix.
- **docs/data-quality.md, P6 entry:** "first extra minutes" is inferred from a δ = 0.001 h finite difference, hedged as "consistent with".
- **Duplication:**
  - `max_ashore_h` repeats `_solve`'s linprog/status block.
  - `value_of_hour + active_duals` is written four times.
  - The `arc_id` walk is duplicated (`_path_arcs`).
  - ~~The KG-fake test helper appears in both `test_m2_tables` and `test_pareto`.~~ Done in P5b: both use `tests/kg_fakes.py`.
- **Code tidiness:**
  - `m2.main` hard-codes `Path("outputs")`, while pareto uses `OUT_DIR`.
  - pareto.py has redundant lazy imports.
  - A test imports the private `m1._printable`.
- **Stale comments and docstrings:**
  - `_solve` overstates which probes skip diagnostics.
  - The `value_of_hour` docstring is out of date.
  - The `_EPS_H` comment is out of date.
- **Edge cases:**
  - `compare_runs` treats NaN params as different (NaN != NaN).
  - `lp_gap` has no guard against a zero total.
  - `pareto_table([])` raises IndexError.
  - `load_run` uses two read transactions.
- **Untested:**
  - **M2 schedule LP:**
    - the HiGHS fallback message;
    - the events order and unique cycle nodes in the conflict tests;
    - the stale test name `test_jointly_infeasible_windows_raise_from_highs`;
    - the `ashore_value` ValueError, and −δ giving NaN when ε < δ;
    - the shifted-probe fallback;
    - the `max_ashore_h` conflict.
  - **Fronts:**
    - `retime_route`'s SnapshotError, a changed v_kn, and the copy of passes/converged;
    - `comfort_front`'s ScheduleInfeasible branch, other exceptions, and a leading failure;
    - re-timed routes in ε records;
    - the `--h-max` stem on a pareto save.
  - **Saving runs to the graph:**
    - NaN stored as null in Neo4j;
    - a missing Ship or Port at save time;
    - edges after a re-seed;
    - the m2 save test's CSV path, hash and duals.
  - **Settings:** the extra `M2Settings` rows (non-integer tangents, v_max < v_min, inf/NaN).
