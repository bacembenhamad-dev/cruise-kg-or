# P9 follow-ups (deferred review findings)

These come from the P9 task reviews and the browser walkthrough of 2026-12-17 (commit da635a1). None blocks the merge. Each item is one line plus the reason it was left.

## Open work

- **Front identity (p6, still open).** The dashboard groups a front by run id minus `:eps<NN.NN>` (not by `params_hash`, which includes ε). Run ids still keep ε to 2 decimals, a re-save overwrites equal-ε points, and points of an older ε grid can survive beside a new front. Fix as in the P6 follow-ups: replace a front as a unit or refuse duplicate ids.
- **M3 results are not saved.** The dashboard recomputes M3 on demand (`Évaluer les options`); the first Mistral H_max 4.0 evaluation took 8.15 s in the walkthrough. Revisit only if a saved recovery run schema is wanted.

## Found, not fixed (browser walkthrough, cosmetic)

- "Point du front" labels use a dot ("ε = 49.00 h") and the M2 legs table shows raw floats ("13.9972"); neither goes through `fr_num`.
- Hs max 3,96 m is shown as "4,0" next to H_max = 4,0 m, which reads as "at the limit"; two decimals would avoid it.
- The M3 section heading repeats the full situation detail (a long h3).
- The geo map uses about a third of the figure width, and its legend lists 16 entries (Leg 1–6, M1 leg 1–6, zones).
- Energy labels show raw identifiers (`k_prop`, `n_exp`, …); also a Task 4 minor.

## Minors (deferred)

- **Task 1, shell:** the `get_driver` patch in `test_app_shell` is vacuous until a page calls `kg_problem` (the ship page does since Task 4); `DEFAULT_CHOICE` reads seed and config at import; the app-stage `COPY` layers are masked by the compose bind mount; the view placeholders lack module docstrings; the bind mount exposes `.env` and `.git` inside the localhost-only container.
- **Task 2, maps:** the `hs_map` else-branch duplicates the `_offline_geos` bbox and `update_geos` code; a non-Polygon land silently yields an empty "Terre" trace; the `routes_map` test does not pin the None joins, the colour cycle or the hover; the land test does not assert that `data[1]` is "Hs (m)"; the "Terre" legend entry is shown.
- **Task 3, `recover_run`:** the `SnapshotError` handler in `main` now wraps all of `recover_run`, evaluation included; the CLI prints nothing until every situation is solved, and earlier CSVs are lost if a later situation raises; `option_table` and `schedule_table` lack type hints; `recover_run` neither validates nor dedupes `closed` (the dashboard multiselect gives unique valid ports); the new tests do not pin the `step_min` / `w` overrides, the driver left open or the absence of printing.
- **Task 4, data layer and pages:** the `kg_problem` ServiceUnavailable branch is untested **[fixed in P9]**; `compatible_ports` and `provenance` are unguarded if Neo4j drops after the check; `ship._decimals` reads `repr(float)`; the energy-model labels show raw identifiers (see above); "lancez `make up`" appears twice (the `get_driver` text plus `KG_HINT`) **[fixed in P9]**; the method and ship page tests do not assert the provenance rows, the badges or the section order; `ATTRIBUTION` stays English (ruling R7, licence credit text, and the `neo4j_settings` missing-password error stays English).
- **Task 5, optimise page:** `zip(cols, 3 keys, strict=False)` over 4 columns in `optimise.py`; the metric deltas use the default `delta_color` (a cost increase shows green) **[fixed in P9]**; `resolve_lp` re-runs on every rerun; the `R` constant is duplicated in two test modules; the EUA slider test asserts only `!=`; `NO_ROUTE` / `INFEASIBLE` embed exception text that may be English (plan-mandated); the infeasible-plan test does not assert that the Pareto section still renders; the click callback body is untestable in AppTest (covered by the walkthrough click: ε = 54 h point, then the selectbox ε = 57 h). The "default value + Session State API" warning expected from `pareto_point` (index plus key plus callback) was not observed in the walkthrough.
- **Task 6, alerts page:** the same-run test does not assert `SAME_RUN`; no alerts test for `ScheduleInfeasible` or the presence of `REPLAY_NOTE`; `alerts.py` hardcodes scenario "calm" for the replay note **[fixed in P9: the snapshot kind decides, also on the map page]**; two inline French literals are not in `texts`; only `SnapshotError` is caught around `data.recovery`; the recovery cache has no `max_entries`; `data.context` exceptions on the alerts page sit outside the `try` (no exception box appeared in the walkthrough).

## Final review

Fixed in P9 by the final fix pass: the optimise page shows money spent (fuel + ETS + berth) and a separate shore-value metric; each saved Pareto front states its H_max and EGCS and warns when they differ from the sidebar; the dual-slope badge follows the total-cost status; metric delta colours; `kg_problem` checks connectivity once before querying; the not-reachable message was tested on all live pages; zone alerts say they are zone-wide; a status column on the compare page; docs corrections.

Still open:

- **M8.** `data.run` raises a `KeyError` if a listed run vanishes within the cache window.
- **M9.** M3 re-runs without a click after a failed request on the same inputs.
- **Warm the cache before a live demo.** After `make app`, open the plan once for calm and for Mistral: the first loads measured 4.82 s and 7.87 s.
