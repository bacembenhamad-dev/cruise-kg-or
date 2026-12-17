# P7 follow-ups (deferred review findings)

These come from the P7 task reviews. None blocks the merge. Each item is one line plus the reason it was left.

## Open work

- **Exact time-expanded M1 routing, or an infeasibility check for NoRoute (p4 I1).** `ranks.py` now exists, but the (node, hour) graph of the sea network is still to build. Left because P7 re-times a fixed path (D3) instead of re-routing, and a sea-network graph is far larger than the 92-node schedule graph.
- **Bellman-Ford list speed-up: closed.** Measured Bellman-Ford takes 1 to 5 ms on the 92 to 172-node graphs (data-quality P7 entry), so no speed-up is needed at this size; reopen only if a much finer grid or the sea graph is solved.
- **Re-routing per departure slot (D3).** The path stays the fixed-point path, re-timed per slot; no re-routing. Left because 46 Dijkstra re-routings per run would miss the < 2 s target (a `make route` of 6 legs took 6.3 s on 2026-12-17). Revisit with a cheaper router.
- **Saving DAG runs for P9.** `make dag` writes CSVs only. Left because P9 decides what the dashboard shows and the saved-run schema (`Route {run: true}`) is P6's. — **decided in P9: not saved** (the dashboard recomputes M3 on demand, button `Évaluer les options`; DAG runs stay CSV-only)
- **Passenger count and tax column assignment.** `pax_on_board` = 4 488 is an assumption and the 6 / 4 EUR assignment is inferred from `BOE_2026_6642`. Left because no better source is available; replace if a tariff table or a real load factor turns up.

## Minors (deferred)

- **Task 1, `ranks.py`:** `Circuit.nodes` is set after construction (no `__init__`); `ranks()` is not tested directly for `Circuit`, the `ValueError` and no arcs; the pred-walk test helper has no step bound. Polish and coverage, not blocking.
- **Task 2, `m2_dag.py`:** untested error paths (taxes length `ValueError`, both `ScheduleInfeasible` paths [no-sail-arc is covered in Task 3], `slot_grid` with hi < lo); None-slot pruning partly covered; the `SlotEconomics` alias comment is misplaced; the arc loops are O(N²) pure Python (fast enough: build 0.010 s at 92 nodes and 0.019 s at 172, Task 7); `if t` instead of `is not None` at `m2_dag.py:244`. Polish and coverage, not blocking.
- **Task 3, `retimed_slots`:** no test calls it at a τ other than the fixed-point departure to see weather move the economics (the Mistral `within_limits` branch is likely dead); the cache and `SnapshotError` are untested; a duplicate `seq` in `taxes_by_stay` overwrites silently. Coverage, not blocking.
- **Task 4, E2 bracketing:** lambda plus `noqa` in `bracket_ok`; `IndexError` if the OPT or PL affiné rows are missing; only the DAG-below-LP branch of `bracket_ok` has a rejection test; OPT = 0 gives an infinite relative gap (theoretical). Polish and coverage, not blocking.
- **Task 5, Q10 and parameters:** the `queries.py` module docstring omits Q10; `toFloat(null)` if a future fiscal regulation lacks the params; the parameter test checks only the pax status. Polish and coverage, not blocking.
- **Task 6, `dag_check.py`:** the exit-1 paths "Rangs ≠ Bellman-Ford" and "Encadrement E2 violé" and the `_step` file suffix are untested; `solve_schedule` / `evaluate_schedule` sit outside the `ScheduleInfeasible` try; `--w` accepts negatives; the title is duplicated in the argparse description. Polish and coverage, not blocking.

## Added after the final review (fix wave)

- **Per-arc safety pruning before P8: done in P8 (Task 1, commit c4f44f7; measured effect in the P8 entry of `docs/data-quality.md`: `make dag` DAG − PL on `mistral_2025_03` 22.15 → 31.26 EUR, `calm` unchanged).** Original item: slots are pruned at the fixed-point speed and the chosen schedule is re-checked at its real speeds (`unsafe_legs`; `make dag` exits 1 if it breaks H_max / W_max). The proper fix is to re-time each (τ, τ′) pair at its own speed, which P8 needs before it evaluates widened-window storm options with M2-DAG.
- **M2-PL cannot see the tax step.** Under `--window-tol 2` (calm) the LP schedule is 544.54 € **[C]** worse than the DAG once the Barcelona tax counts (objective 632512.18 € against 631967.63 €, printed by `make dag`); the DAG's exact cost without the tax is 8431.46 € above the LP's. Keep the tax-inclusive lines when comparing the two.
- **`--w` does not re-fly the routes.** The fixed point is the w = 0 one; re-running M1 at the new hours under `--w` is not done.
- **Task 7 minors (docs):** "about 46 re-routings" is not tagged **[C]** (1 + 5 × 9 from the Task 3 count); the mistral replay caveat is missing in the new tables; "path length = M2 objective" holds only at w = 0; "falls as Δ halves" is non-increasing, not strictly decreasing; the "weather does not change leg economics on calm" explanation is unmeasured; the README D3 sentence is long; the "no write query" check was a grep, not proof.
- **Final-review minors (code):** `time_graph` ignores `prob.ashore_min_h` (the ε row; add a `ValueError` guard, the CLI cannot reach it today); argparse accepts nan / inf for `--w`, `--step-min`, `--window-tol` (English traceback); `_leg_eur` / `_stay_eur` re-derive `FuelMix.cost_per_t`; the CLI does not print how many departure slots were pruned as unsafe per leg; `bracket_ok` assumes nested grids, so a non-halving `dag.bracket_steps_min` would exit 1 falsely (validate or document next to the config key).
