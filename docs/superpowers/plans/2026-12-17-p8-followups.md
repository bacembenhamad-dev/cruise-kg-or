# P8 follow-ups (deferred review findings)

These come from the P8 task reviews and the P8 runs. None blocks the merge. Each item is one line plus the reason it was left.

## Open work

- **Saving recovery runs for P9.** `make recover` writes CSVs only; `RUN_KINDS` and `run_record` stay LP-only (Route kind `recovery` is not written). Left because P9 decides what the dashboard reads. — **decided in P9: not saved** (the dashboard recomputes M3 on demand; `RUN_KINDS` stays LP-only)
- **E5 switch on `substitute_candidates` (P10).** The substitute filter (Q1 `ok_conservative`, not in the itinerary, not closed, nearest `recovery.substitutes`) is one function so the E5 ablation can turn it off. Left because E5 belongs to P10. — **done in P10** (E5 passes an all-compatible Q1 frame through `recover_run(..., compat=)` and compares `substitute_candidates` with and without the filter)
- **ε-constraint choice.** Only the lexicographic rule is built (alerts, calls lost, calls changed, euros); the option table is printed so trade-offs stay visible (E3: the chosen option has the most exposure of the feasible set, 50.53 h against 15.14 h for the least). Left because the spec allows either rule and the lexicographic one is the default.
- **Combined situations.** One situation is solved at a time. Only a draft conflict stays an alert; every other closed port stays hard (an option visiting it is `infaisable`, so `--closed BCN NAP` finds no feasible option for either), and the CLI prints a note naming those ports; a storm on another leg is re-checked by M1 in each evaluation. Left because the option set would multiply.
- **Verifying the Palma daily cap.** "PMI : plafond de 3 navires/jour non vérifiable" is an alert only; no source gives the day's traffic. Replace with data if a port-schedule source turns up.
- **A closure-data source.** `--closed` is a scenario input **[H]**; no closure feed exists.
- **Other [H] choices to revisit with data:** slot-hour inheritance for substitutes and swaps (it makes AJA, PMI and the BCN ↔ LGO swap infeasible in the runs measured), the skip speed (the replaced leg's published speed), the calls-before-euros tier and H_max = 4.0 m as the E3 sensitivity value.

## Minors (deferred)

- **Task 1, per-arc safety:** the new weather test does not assert the baseline 1.0 · sail arc; no test that `solve_dag` takes the economics of the chosen (τ, τ′) arc; the float cache key makes `retimed_slots` a per-arc memo; `unsafe_legs` is nearly redundant (kept as a guard, D8).
- **Task 2, KG layer:** the fakes and `test_recovery_rules` read `Path("seed")` instead of `SEED_DIR`; `fake_itinerary_rules` raises `KeyError` where Q11 raises `ValueError`; a measure repeated inside one situation passes validation; the Q11 string assembly is hard to read (Q11 repeats the Q2 / Q9 / Q10 bodies, so a later edit to them can drift, caught only by the one-route equivalence test); the equivalence test covers the published route only.
- **Task 3, options:** `closure_situations` reports one home port only; an unknown `model_edit` is silently dropped by the match (the loader validates); the option id collides if a port repeats at intermediate calls (not in the seed); `by_port` is built twice and the "contradictoire selon les sources" text in two places; private helpers lack hints and docstrings.
- **Task 4, evaluation:** the `SnapshotError` reason is built twice; the storm test does not check the detail strings or the branch; the skip test does not check lateness or the slots mapping; the DAG-step tests patch `time_graph` / `retime_chosen`, not `retimed_slots` (the call that reads the weather at shifted hours).
- **Task 5, CLI:** `test_closed_port_prints_options_and_choice` cannot fail on a wrong choice (weak assertion mandated by the plan) and nothing tests the `" ; "` join.
- **Task 6, docs and runs:** the `--w 5000` and `--window-tol 2` `make dag` runs were not re-run on the P8 code (their P7 values stand, noted in the P8 entry); the `make dag` build time rose from 0.010 s to 0.083 to 0.093 s with per-arc re-flying and was not profiled; the `Arcs élagués` count (23 for both stay reductions in the E3 run) was not investigated; the Task 5 hand-off said 6 options for `--closed BCN` and the printed table has 5 (the docs use 5).

## Unreachable on the seeded itinerary (deferred)

- A one-leg option (two calls) makes `lateness_h=max(0.0, *late)` raise `TypeError` in `evaluate_option` (`recovery_eval.py`): `max` of a single float. The seeded itinerary has 6 legs and no measure removes more than one call.
- Two equal consecutive ports make `route_leg` raise `ValueError` (zero-length leg). No seeded measure produces them (substitutes are not in the itinerary).
- Option ids and CSV names collide when a port repeats at intermediate calls (`<SITUATION>_<PORT>` stem); the seeded itinerary visits each intermediate port once.
