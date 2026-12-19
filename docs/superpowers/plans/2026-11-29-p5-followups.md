# P5 follow-ups (deferred review findings)

Findings from the P5 task reviews and the final whole-branch review that the final fix wave did not take (controller ruling R10), each with the phase that must take it. The fix wave took the final review's I1–I4 (tangent refinement at the optimum, the fixed-point shift with the M1 ETA, the "nm publié" / "nm M2" columns, the data-quality rewrite) and its cheap fixes.

## Before the phase named

- **P10 (E4, 2024 phase-in under `open_loop`): Q9 `open_loop_banned` ignores `in_force_from`.** The BCN open-loop ban shows in 2024 too (`queries.py`, Q9). Fix it before the E4 run that uses the 2024 phase-in with `--egcs open_loop`, or that run charges the compliant fuel at BCN a year early.
- **P6 (scenario runs from the CLI): `--map-hour` is accepted by the m2 CLI and ignored.** `m2.main` reuses m1's parser. Drop the option from the m2 parser, or draw the M2 routes on the map.
- **P6: a jointly infeasible window set names no leg.** When every leg meets its own bounds but the windows, stays and T_end together are infeasible, the CLI prints HiGHS's English message (`M2 : aucun horaire ne respecte les fenêtres : passe j : HiGHS: ...`) with no leg or call named. Review Focus 1 is only partly met. P6's ε-constraint sweep will hit this case; name the binding chain (or at least the calls) in French.
- **P6: `M2Settings` validation lives only in `m2_settings`.** `dataclasses.replace(settings, max_passes=0)` reaches `plan_cruise` and fails with `UnboundLocalError`; `p_hotel_mw` is not validated at all. Move every check to `M2Settings.__post_init__` and add `p_hotel_mw` > 0 (finite). P6 builds settings variants for its scenarios.
- **P10 (E1): the pass-1 published baseline is checked only at the hours M1 routed it.** Its routes are computed at P4's v̄, then costed at the published hours; `within_limits` of those routes is not re-checked at the published hours. Re-evaluate the pass-1 routes' weather at the published hours before E1 quotes the published cost as "safe". — **done in P10, all scenarios** (E1 `published_safety` re-flies each pass-1 route at its published hour and speed on `calm`, `jul_2025` and `mistral_2025_03`; a leg over the limits marks the published totals row « publié hors limites »). In the 2026-12-18 reference run all 18 legs are within the limits, the highest Hs 4.28 m on the Mistral MRS → BCN leg (`docs/experiments.md`, E1)
- **P9 (tables read by the dashboard): the legs table has two length columns.** "nm publié" (pass-1 route) and "nm M2" (last-pass route) replace "nm"; P9 must read them under these names. — **done in P9** (the dashboard reads both through `m2_legs_table`)
- **P6: the NoRoute line mixes two pass counters.** `passe j` is the M1 ↔ M2 fixed-point pass, `(pass p)` M1's own pass, in one line whose body is English. Make the M1 message French, or say which pass is which.

## Minor, any later phase

- The refinement cap (30 re-solves) is visible only as a solve count of 31 in the header; no warning line says the cap was hit (never reached in the five P5 runs: 12 to 14 solves).
- At a refined optimum the ±δ slopes differ from the dual by up to 0.5 EUR/h (calm: cruise hour 2789.64 / 2790.05 / 2790.14). It is within the 2 % bracket; P10 should quote the dual, not a one-sided slope. — **done in P10** (E4 `duals_calm` and `docs/experiments.md` quote the dual of each binding row)
- `Schedule.taus` arrays (like `LegRoute`'s arc arrays) are mutable on a frozen dataclass.
- `mistral_42_plan` and `calm_plan` duplicate `test_cruise_plan._plan`'s call to `plan_cruise`.

## All deferred items

Lines copied from the P5 ledger (`progress.md`); the ones the final fix wave fixed are marked at the end of the line.

Task 1: minor (deferred): ets_by_leg keeps the last of duplicate seq rows and does not reject NaN ets_factor (legs.py:58)
Task 1: minor (deferred): LegRoute arc arrays are mutable on a frozen dataclass (routing.py:304-306)
Task 2: minor (deferred): LegEconomics.prop_fuel_t lacks type hints (economics.py:133) — **fixed in the final fix wave**
Task 2: minor (deferred): no test for a duplicate/extra seq in call_economics (rejected at economics.py:205)
Task 2: minor (deferred): Q9 open_loop_banned ignores in_force_from (BCN ban shows in 2024) (queries.py:296-311) — **listed above for P10**
Task 2: minor (deferred): phase-in CTE duplicated between Q2 and Q9
Task 3: minor (deferred): dep_0 shares prefix with dep_lo_/dep_hi_ (match explicitly)
Task 3: minor (deferred): negative published stay / dep < arr not rejected (m2_lp.py:161, :314, :320)
Task 3: minor (deferred): zip(names, marginals) without strict=True (m2_lp.py:293) — **fixed in the final fix wave**
Task 3: minor (deferred): RuntimeError branch and w != 0 path untested
Task 4: minor (deferred): test docstring says the zero marginal is "pinned by uv.lock"; correct reason: any basic dual zeroes one of them (test_m2_duals.py:156-158)
Task 4: minor (deferred): value_of_hour NaN-on-infeasible path untested (m2_lp.py:414-420) — **partly fixed in the final fix wave** (the refined three_tol0 case reaches a NaN stay slope; no test pins the NaN itself)
Task 4: minor (deferred): _cost_eur re-runs _check_legs per re-solve; _columns computed twice (m2_lp.py:417, :318/:260)
Task 4: minor (deferred): _bracketed repeats between_one_sided defaults; one active_duals case checks nothing (test_m2_duals.py:110, :116-123)
Task 5: minor (deferred): m2_settings ValueError test covers 2 of 5 branches, no match= (test_m2_cruise.py:261-268) — now 3 of 6 branches (refine_tangents added), still no match=
Task 5: minor (deferred): p_hotel_mw not validated in m2_settings (schedule.py:145) — **listed above for P6**
Task 5: minor (deferred): calm_inputs hardcodes 1.0/10.0/21.8/12.0 (tests/conftest.py:204-207; plan-specified)
Task 6: minor (deferred): converged == (max_shift_h < 0.25) restates the code; no deterministic converged=False case (test_cruise_plan.py:262, :270-273; plan-mandated)
Task 6: minor (deferred): names unbound if max_passes < 1 via dataclasses.replace (schedule.py:143-156) — **listed above for P6**
Task 6: minor (deferred): calm_plan fixture duplicates the test's _plan helper
Task 7: minor (deferred): header test skips Fenêtres/Vitesses/'aucun'/'convergé' lines (test_m2_tables.py:327-331) — **partly fixed in the final fix wave** (the Vitesses line is checked with and without refinement)
Task 7: minor (deferred): row_label test misses arr_lo, dep_hi, vmin and the ValueError path (test_m2_tables.py:316-318)
Task 7: minor (deferred): -0.00 printed for a zero dual (normalise in _printable) — **fixed in the final fix wave**
Task 7: minor (deferred): hour_value_table re-solves on every call — Task 8 must call it once — main builds it once
Task 7: minor (deferred): gap equality test restates the formula; no zero guard on exact total (m2.py:31)
Task 8: minor (deferred): neither main exit path (NoRoute, ScheduleInfeasible) executed; report overstates coverage (m2.py:292-297) — **fixed in the final fix wave** (unit tests with the knowledge graph faked; the real `--h-max 3.5` run exits 1)
Task 8: minor (deferred): doc 4.2 m leg-1 sentence offers an unmeasured cause; 197.3 nm is the pass-1 route visible in the output; "every number copied" overstates (derived values) (docs/data-quality.md:124) — **fixed in the final fix wave**
Task 8: minor (deferred): missing [NV]/[C] tags in the assumptions block (docs/data-quality.md:76-82) — **fixed in the final fix wave**
Task 8: minor (deferred): LIV departure at its latest bound not listed among binding windows (docs/data-quality.md:98) — **fixed in the final fix wave** (refined, LIV is inside its window; the doc says so)
