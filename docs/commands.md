# Commands

Every command runs in Docker through `make`; only Docker Desktop and GNU make are needed on the host (`make poster-pdf` also uses the host's Microsoft Edge, from Git Bash). The table lists every target. The per-phase notes below it are the reference for each model's options and the values it measured at the time; the README links here and keeps only the overview.

Set `NEO4J_PASSWORD` in `.env` first, then `make build`, `make up` and `make seed`. `make poster` needs neither Neo4j nor `make seed`, only the output files of `make experiments`.

## Make targets

| Command | What it does |
|---------|--------------|
| `make build` | Build the dev image |
| `make up` / `make down` | Start / stop Neo4j (data volume kept) |
| `make lock` | Refresh `uv.lock` inside the container |
| `make lint` / `make format` | ruff check + format check / autofix |
| `make test` / `make test-int` | Unit / integration tests |
| `make seed` | Load the seed data into Neo4j |
| `make route SCENARIO=<id> ARGS="--map-hour 9"` | Routage météo (M1), after `make up` and `make seed` (Q2 ETS factors and Q8 zones come from Neo4j): routes of the itinerary on a frozen scenario, run header + table + `outputs/m1_<id>[_hmax<M>][_<egcs>].csv`; `--h-max M` caps Hs (ε₃), `--egcs` (hybrid or open_loop), `--map-hour H` writes the Hs map with the M1 routes (rejeu des champs 2025, pas la météo de la croisière). M1 is a fixed point of static-weight Dijkstra passes, not a time-dependent optimum (*pas d'optimum global garanti*, spec §3); a NoRoute is not a proof of infeasibility |
| `make schedule SCENARIO=<id> ARGS="--h-max 4.2 --egcs open_loop"` | Horaire M2-PL, after `make up` and `make seed` (Q2, Q8, Q9 from Neo4j): M1 routes and the LP schedule (fixed point), run header + legs, calls, totals and value-of-hour tables + `outputs/m2_<id>[_hmax<M>][_<egcs>]_{legs,calls,totals,duals}.csv`; NoRoute and "aucun horaire ne respecte les fenêtres" exit 1 and are results, not proofs; `--save` stores the run in the graph (see P6) |
| `make pareto SCENARIO=<id> ARGS="--comfort --save"` | Pareto fronts (P6), after `make up` and `make seed`: the M2 base plan, then the ε front of total cost vs hours ashore and, with `--comfort`, the comfort front of total cost vs allowed maximum Hs + `outputs/pareto_<id>[_hmax<M>][_<egcs>]_{front,comfort}.csv`; `--points N` sets the ε points (default `pareto.points`), `--save` stores every point in the graph |
| `make simplex SCENARIO=<id>` | Hand simplex vs HiGHS (P5b), after `make up` and `make seed`: the Série 1 LPs (Q10, Q11, Q21) and the M2 LP of the scenario, z, gap, pivots and ms of each solver, the Q21 cycle line and strong duality + `outputs/simplex_<id>[_hmax<M>][_<egcs>].csv`; HiGHS stays the solver |
| `make dag SCENARIO=<id> ARGS="--step-min 15 --w 0 --window-tol 1"` | Horaire M2-DAG (P7), after `make up` and `make seed` (Q2, Q8, Q9 and Q10 stay taxes from Neo4j): the M1 ↔ M2 fixed point, then the shortest path (rank algorithm) on the (node, hour) graph against the LP, ranks vs Bellman-Ford and the E2 bracketing + `outputs/dag_<id>[_w<W>][_tol<T>][_step<S>]_{schedule,bracket}.csv`; `--step-min` is the grid step in minutes (default `dag.step_min`, 15), `--w` the value of an hour ashore in EUR/h (**[H]**, default `shore_value_eur_per_h` = 0), `--window-tol` the half-width of the arrival and departure windows in hours (default the parameter `window_tol_h`, 1 h), plus `--h-max` and `--egcs` as for `make schedule`; exits 1 on a NoRoute or "aucun horaire" (`ScheduleInfeasible`: no safe slot, no path), on a chosen schedule that breaks H_max / W_max at its real speeds, on "Rangs ≠ Bellman-Ford" or on a violated bracket |
| `make recover SCENARIO=<id> ARGS="--closed BCN --situation DRAFT_CONFLICT --h-max 4.0"` | Reprise de planning M3 (P8), after `make up` and `make seed` (Q1, Q6, Q11 from Neo4j; reads the graph, writes no run): detects the situations, then for each solved situation prints the option table and the lexicographic choice + `outputs/recover_<id>[_hmax<M>][_<egcs>]_<SITUATION>_<PORT>_{options,schedule}.csv`; `--closed P [P ...]` declares closed ports (scenario input **[H]**), `--situation S [S ...]` sets the situations to solve (default `STORM_LEG PORT_CLOSED`; `DRAFT_CONFLICT` is solved only when listed), plus `--h-max`, `--egcs`, `--step-min`, `--w` as for `make dag`; exit 0 when the run completes (even if no option is feasible), 1 on a weather snapshot error, 2 on a bad `--closed`. See "M3" below |
| `make compare ARGS="<run_a> <run_b>"` | Two saved runs side by side (parameters, totals, legs, value of an hour); `ARGS=--list` lists the saved runs |
| `make experiments [EXP="E0 E2"]` | Validation experiments E0–E6 (P10), after `make up` and `make seed`; reads the graph, writes no run: per experiment `outputs/experiments/e<N>.md`, a CSV per table and an offline HTML per figure. `EXP` runs a subset (only its files are rewritten); an unknown name exits 2; Neo4j down, a refused password or an empty graph exits 1 before any experiment; a model failure escaping an experiment exits 1 after the others ran. See "Experiments (P10)" below |
| `make seed-aura` | Loads the graph and the saved runs of the online dashboard into Neo4j Aura; needs `aura.env`. See "Online dashboard" below |
| `make shell` | Bash inside the dev container |
| `make poster` | A0 poster (P11), after `make experiments`; no Neo4j: reads the experiment CSV and JSON files and the seed, writes `outputs/poster/poster.html`. See "Poster (P11)" below |
| `make poster-pdf` | Prints that page to `outputs/poster/poster.pdf` with the host's Microsoft Edge in headless mode, after `make poster`; needs a POSIX shell (Git Bash on Windows) and fails unless the PDF has exactly one page. See "Poster (P11)" below |

## Per-phase notes

### P6 — Pareto & saved runs
```bash
make seed
make pareto SCENARIO=calm ARGS="--comfort --save"
make pareto SCENARIO=mistral_2025_03 ARGS="--comfort --save"
make compare ARGS="--list"
make compare ARGS="MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm MSC-MERAVIGLIA-2026-07-20:optimised:m2_mistral_2025_03"
```

- **ε front:** one M2-PL solve per ε, from the base plan's hours ashore to the maximum the windows allow, on the base plan's routes re-timed (not re-routed) to each point, with the dual slope in EUR per extra hour ashore.
- **Comfort front (`--comfort`):** the full M1 ↔ M2 fixed point at each allowed maximum Hs of `pareto.comfort_h_max_m` (5.0, 4.5, 4.0, 3.5 m, an assumed company policy), where a value with no M1 route is reported in its row instead of stopping the run.
- **Saved runs:** `--save` (on `make pareto` or `make schedule`) stores each run in the knowledge graph as a runtime `Route {run: true}` with its legs: front points as `<itinerary>:pareto:m2_<id>:epsNN.NN`, comfort plans as `<itinerary>:optimised:m2_<id>[_hmax<H>][_<egcs>]`, with no `_hmax` suffix at H = H_safe (so `--h-max 5 --save` gives `m2_<id>_hmax5`, and the comfort plan at H_safe is the one `make schedule` saves without `--h-max`). The graph is the only store of saved runs: `make seed` keeps them, `make test-int` wipes them.
- Measured fronts and the calm vs Mistral comparison: `docs/data-quality.md`.

### Hand simplex (P5b)
```bash
make simplex SCENARIO=calm
make simplex SCENARIO=mistral_2025_03
```

A hand-written two-phase tableau simplex (`cruise.models.simplex`, Bland's rule) solves the Série 1 LPs Q10, Q11 and Q21 and the M2 schedule LP of a scenario, and `make simplex` prints it against HiGHS: z on both sides, the gap, the pivots of each phase, the time of each solver in ms and the status. It also prints the Q21 cycle (Beale 1955) that the largest-coefficient rule makes and Bland's rule avoids, and strong duality on the M2 LP (b·y against z). The table is written to `outputs/simplex_<id>.csv` (git-ignored).

Measured on 2026-12-16 (hybrid scrubber, H_max = 5 m):

| Programme | z HiGHS | z maison | Écart | Pivots I / II | HiGHS (ms) | maison (ms) |
|---|---|---|---|---|---|---|
| Série 1, Q10 (max) | 90.00 | 90.00 | 1.42e-14 | 0 / 2 | 1.2 | 0.3 |
| Série 1, Q11 (max) | 24.00 | 24.00 | 0.00e+00 | 0 / 2 | 1.1 | 0.2 |
| Série 1, Q21 (max) | 0.05 | 0.05 | 3.47e-17 | 0 / 6 | 1.2 | 0.3 |
| M2 `calm` (min, EUR) | 607529.43 | 607529.43 | 8.31e-05 | 204 / 27 | 1.8 | 20.4 |
| M2 `mistral_2025_03` (min, EUR) | 624526.16 | 624526.16 | 5.07e-05 | 207 / 27 | 1.9 | 20.2 |

(The Q10, Q11 and Q21 rows are from the `calm` run; the `mistral_2025_03` run printed the same values for them, and times within 0.1 ms.) Beale line: `Série 1, Q21 (Beale 1955), règle du plus grand coefficient : le simplexe cycle : la base du pivot 0 revient au pivot 6`. Strong duality on the M2 LP: b·y = z to 1.71e-07 EUR (`calm`) and 1.76e-07 EUR (`mistral_2025_03`).

On the cruise LP the check confirms the optimal value and strong duality, not the per-row duals: the LP is dual-degenerate, so the hand simplex ends at a different optimal dual than HiGHS (marginals differ by up to 983.74 on `calm` and 1564.49 on `mistral_2025_03`, measured in `docs/data-quality.md`, hand simplex entry; see also the P5 entry on solver-dependent window-row duals). `make simplex` exits 1 if a row disagrees with HiGHS.

HiGHS stays the pipeline's solver: the hand simplex only checks it, it is not used by `make schedule`, `make pareto` or the saved runs.

### M2-DAG (P7)
```bash
make dag SCENARIO=calm
make dag SCENARIO=mistral_2025_03
make dag SCENARIO=calm ARGS="--w 5000"          # negative arcs (w is an assumption)
make dag SCENARIO=calm ARGS="--window-tol 2"    # the Barcelona tax step
```

**The graph.** Nodes are (call, hour): each call's arrival and departure windows are cut into grids of step Δ (15 min by default; D_0 and the final arrival are single nodes). A sail arc goes from a departure slot to an arrival slot of the next call with the cost of the leg flown in that time; a stay arc goes from an arrival slot to a departure slot with the berth cost of the stay, minus `w` per hour ashore, plus the Barcelona cruise tax. The graph is acyclic by construction, so the shortest path is found by the rank algorithm (Ch7), in one pass over the nodes in rank order, and the result is checked against Bellman-Ford. With no tax and static slots the path length is exactly the M2 objective, which is what lets E2 bracket the optimum: tangent LPs below, DAG grids above.

**Deviation from the spec (D3).** The spec says "M1 relancé par créneau". Re-routing at every slot is too slow (a `make route` of the 6 legs took 6.3 s wall on 2026-12-17, a bare container start 1.1 s, so about 46 re-routings would miss the < 2 s demo target), so the path of each leg stays the one of the M1 ↔ M2 fixed point and is re-timed at each departure slot (weather and limits re-read at that hour, a slot that breaks H_max / W_max is pruned). D_0 (Marseille) is fixed by the itinerary, so leg 1 has a single departure slot. Since P8 each sail arc (departure slot τ, arrival slot τ′) is re-flown at its own speed nm / (τ′ − τ) and pruned if that breaks H_max / W_max, so no arc the path can pick is unsafe (the line `Arcs élagués (H_max / W_max) par leg` counts the pruned arcs). The chosen schedule is still re-checked at its real speeds, and `make dag` exits 1 (French message naming the legs) if that fails. Before P8 slots were pruned at the fixed-point speed only (see the P7 entry of `docs/data-quality.md` and its pointer to the P8 entry). `--w` re-solves the DAG on the w = 0 fixed point (routes are not re-flown at the new hours), so the printed "Point fixe … convergé" line describes the w = 0 plan.

**Barcelona tax.** Read from the graph (Q10): 6 EUR/pax for a stay of at most 12 h, 4 EUR/pax above. The column assignment (≤ 12 h → 6, > 12 h → 4) is inferred from the source row `BOE_2026_6642` (`confidence: medium` in `seed/regulations.yaml`), not read from a published tariff table. Passengers: 4 488 (double-occupancy berths of `BV_MERAVIGLIA`, **[H]**). With the default ±1 h windows the Barcelona stay is at most 12 h, so the tax is a constant 6 EUR/pax, but the longest possible Barcelona stay is exactly 12.0 h there, on the threshold, so the inclusive reading of "≤ 12 h" (itself inferred) decides between 6 and 4 EUR/pax, an 8 976 EUR difference **[C]** (4 488 × 2) in the default run; `--window-tol 2` lets the stay exceed 12 h and shows the step. `w` is 0 by default, which is the M2-PL objective.

Measured on 2026-12-17 with the code of commit 67bd39b (hybrid scrubber, H_max = 5 m, Δ = 15 min), `calm`. E2 bracket, cost in EUR (**[C]** gaps to OPT):

| Méthode | Paramètre | Coût (€) | Écart à OPT (€) |
|---|---|---|---|
| PL tangentes | J = 3 | 602932.83 | -4596.60 |
| PL tangentes | J = 5 | 605037.46 | -2491.98 |
| PL tangentes | J = 9 | 606601.88 | -927.55 |
| PL tangentes | J = 17 | 607395.81 | -133.62 |
| PL tangentes | J = 33 | 607505.15 | -24.28 |
| PL affiné | J = 12 + affinage | 607529.43 | 0.00 |
| OPT (coût exact du PL affiné) | | 607529.43 | 0.00 |
| DAG | Δ = 60 min | 607559.44 | 30.01 |
| DAG | Δ = 30 min | 607559.44 | 30.01 |
| DAG | Δ = 15 min | 607554.20 | 24.76 |
| DAG | Δ = 7.5 min | 607529.58 | 0.14 |

| Scénario | Coût exact PL (€) | Coût exact DAG (€) | Écart DAG − PL (€) **[C]** | Nœuds / arcs | Construction (s) | Rangs (s) | Bellman-Ford (s) |
|---|---|---|---|---|---|---|---|
| `calm` | 607529.43 | 607554.20 | 24.76 | 92 / 567 | 0.083 | 0.000 | 0.001 |
| `mistral_2025_03` | 624526.16 | 624557.42 | 31.26 | 92 / 567 | 0.093 | 0.000 | 0.002 |

This table is re-measured on 2026-12-17 on the P8 code (per-arc safety; no unsafe arc on any leg). The `mistral_2025_03` gap was 22.15 EUR in P7 and is 31.26 EUR now (attributed by code reading to each arc's economics now being read at its own speed, not decomposed by a run); `calm` is unchanged at 24.76 EUR. The build time printed 0.083 s and 0.093 s (0.010 s in P7; not profiled), the ranks time 0.000 s, both under the spec's 0.1 s and the demo's 2 s; the whole `make dag` took 7.8 s (`calm`) and 7.9 s (`mistral_2025_03`) wall, one run each (P7: 7.3 to 7.6 s). Ranks and Bellman-Ford agree and the E2 checks hold on both; the E2 brackets print the same values as in P7. The `--w 5000` and `--window-tol 2` runs were not re-run. The totals block also prints the tax-inclusive objective of both sides: on `calm` the DAG is 24.76 EUR above the LP with the tax as without it (same tax on both), but under `--window-tol 2` the exact-cost gap (+8431.46 EUR) reverses to -544.54 EUR with the tax counted, because M2-PL cannot see the tax step. Details and the `--w 5000` and `--window-tol 2` runs: `docs/data-quality.md`.

### M3 — reprise de planning (`make recover`)
```bash
make recover SCENARIO=calm                                       # no situation to solve
make recover SCENARIO=calm ARGS="--closed BCN"                   # closed port
make recover SCENARIO=mistral_2025_03 ARGS="--h-max 4.0"         # E3 storm
make recover SCENARIO=calm ARGS="--situation DRAFT_CONFLICT"     # data conflict
```

When a disruption hits, M3 asks the knowledge graph which measures it recommends, turns each into an edited published plan (an **option**), evaluates every option with M1 + M2-DAG and picks one. `make recover` reads the graph and writes no run: only the CSVs under `outputs/` (git-ignored).

**Situations and detection.** Three `Situation` nodes, seeded from `seed/recovery.yaml`:

| Situation | Detected when | Solved |
|---|---|---|
| `STORM_LEG` | M1 routes each base leg at its published departure and speed; there is no route under H_max / W_max, or the route breaks a limit | by default |
| `PORT_CLOSED` | `--closed <port>` names an intermediate call. A closure is a scenario input **[H]**: no closure data exists. The home port cannot be closed (exit 2) | by default |
| `DRAFT_CONFLICT` | Q1 reports a contradictory draft across sources for an intermediate call (La Goulette) | only with `--situation DRAFT_CONFLICT`; always listed in the "Situations détectées" table |

One situation is solved at a time. A draft conflict stays an alert in every option. Other closed ports stay hard: an option that visits one is `infaisable` (the CLI prints a note naming them). A storm on another leg is re-checked by M1 in each evaluation. Combined situations are not solved jointly.

**Measures and their edits** (D2, the base call index of the situation is `k`; later calls keep their published hours, the last arrival `T_end` never moves):

| Measure | Edit |
|---|---|
| `KEEP` | none |
| `DELAY_DEPARTURE` (2, 4, 6 h) | the departure of call k−1 moves +d, and call k's arrival and departure with it (if k is not the last call); the next leg must catch up |
| `SHORTEN_STAY` (2, 4 h, below the published stay, 0 < k < last) | the arrival at call k moves +h, the departure is unchanged |
| `SKIP_CALL` (0 < k < last) | call k is removed (`Escales perdues` = 1); the next call's arrival becomes min(its published arrival, departure of k−1 + nm / v), with v the replaced leg's published speed **[H]**; the extra hours become the next port's stay (so a skip does not slow below `v_min_kn`) |
| `SUBSTITUTE_CALL` (0 < k < last) | call k's port is replaced by a compatible one that keeps the slot's hours **[H]** (`Escales changées` = 1) |
| `SWAP_CALLS` (0 < k < last − 1) | calls k and k+1 exchange ports, each keeping its slot's hours **[H]** (`Escales changées` = 2) |

Substitute candidates are the `recovery.substitutes` nearest ports (by `dm.nm`, Pub. 151 or great circle) that Q1 marks `ok_conservative` (tender-only ports are excluded), not already in the itinerary and not closed.

**What the graph contributes.**
- **Q6** returns, for a situation, its recommended measures in rank order with their `model_edit`; the generator expands only those.
- **Q11** returns, for any port sequence, the same ETS / berth / tax rows that Q2, Q9 and Q10 return for the seeded route, so an edited itinerary is costed from the graph.
- **Q1** (compatible ports, with the draft conflict and now a `ships_per_day` column) gives the compliance of every call of an option. Hard (status `infaisable`, option not evaluated): the port is closed, or incompatible under every source. Alerts (kept, counted): a contradictory draft, or a daily-ships cap that cannot be verified (Palma, 3 ships/day in the seed).
- No `GROUNDED_IN` edge is written: H_safe is company policy, the closure is a scenario input and the draft conflict is a data issue, so no seeded regulation grounds them.

**Evaluation.** Each option runs the M1 ↔ M2 fixed point on its legs (windows = its published hours ± `window_tol_h`, minimum stay = its published stay), then M2-DAG with per-arc safety, the stay taxes and 4 488 passengers **[H]**. A hard constraint that breaks (no M1 route, no feasible schedule, a speed above `v_max`) gives `infaisable` with the reason printed.

**Choice (D7).** Among `faisable` options only: fewest alerts, then fewest calls lost, then fewest calls changed **[H]** (the sold itinerary outranks euros: "calls before euros"), then lowest `Coût (€)` (DAG exact cost + stay tax), then option id. Safety is the hard tier (the status). The choice is **exact sur l'ensemble d'options énuméré, et seulement sur lui** (exact on the enumerated option set, and only on it): |O| ≤ 11 per situation, and the full option table is printed so the trade-offs stay visible.

**Config** (`conf/config.yaml`, modelling choices **[H]**): `recovery: {delays_h: [2, 4, 6], shorten_h: [2, 4], substitutes: 3}`.

**H_max = 4.0 m is a sensitivity value [H]**: no regulation fixes an Hs limit (spec §2.4). At the default 5 m, `make recover SCENARIO=mistral_2025_03` printed "Aucune situation à traiter" on 2026-12-17 (no storm situation on the Mistral replay); at 4.0 m M1 finds no route on leg 1 (MRS → BCN) at the published hours (also `make route --h-max 4.0`, `docs/data-quality.md`, M1 entry).

**E3 result**, `make recover SCENARIO=mistral_2025_03 ARGS="--h-max 4.0"`, measured on 2026-12-17 (Mistral replay of 29/03/2025, not the observed weather; hybrid scrubber; one run, 13.4 s wall). Situation: `STORM_LEG` at BCN, "leg 1 MRS → BCN : aucune route sous H_max = 4 m / W_max = 45 kn aux heures publiées". Alerts column: every option carries "LGO : tirant d'eau contradictoire selon les sources" (the Q1 draft conflict), PMI also "plafond de 3 navires/jour non vérifiable".

| Option | Statut | Escales perdues / changées | Coût (€) | Hs max (m) | Exposition (h) | Retard max (h) | Arcs élagués |
|---|---|---|---|---|---|---|---|
| KEEP | infaisable (aucune route MRS → BCN sous 4.0 m) | 0 / 0 | | | | | 0 |
| DELAY_DEPARTURE 2 h | faisable | 0 / 0 | 658858.62 | 3.96 | 37.43 | 3.00 | 5 |
| DELAY_DEPARTURE 4 h | faisable | 0 / 0 | 662206.78 | 4.00 | 36.40 | 4.75 | 0 |
| DELAY_DEPARTURE 6 h | faisable | 0 / 0 | 666550.64 | 3.96 | 33.87 | 6.75 | 2 |
| SHORTEN_STAY 2 h | faisable | 0 / 0 | 647501.69 | 3.98 | 47.24 | 2.75 | 23 |
| **SHORTEN_STAY 4 h** (chosen) | faisable | 0 / 0 | **640913.66** | 3.96 | 50.53 | 3.25 | 23 |
| SKIP_CALL (BCN) | faisable | 1 / 0 | 594519.79 | 3.94 | 34.32 | 0.75 | 0 |
| SUBSTITUTE_CALL PMI | infaisable (MRS → PMI : 307.2 nm demandent 14.09 h à 21.8 kn, fenêtres : au plus 14.00 h) | 0 / 1 | | | | | 0 |
| SUBSTITUTE_CALL AJA | faisable | 0 / 1 | 588849.64 | 3.04 | 23.28 | 1.00 | 0 |
| SUBSTITUTE_CALL GOA | faisable | 0 / 1 | 618685.67 | 2.86 | 15.14 | 1.00 | 0 |
| SWAP_CALLS (BCN ↔ LGO) | infaisable (MRS → LGO : 530.6 nm demandent 24.34 h à 21.8 kn, fenêtres : au plus 14.00 h) | 0 / 2 | | | | | 0 |

Choice line: `Choix lexicographique (sécurité > conformité > escales > coût) : Réduire l'escale de BCN de 4 h — 640913.66 €`. All feasible options carry the same single alert, none loses or changes a call except the skip and the substitutes, so the cheapest option that keeps the sold itinerary wins: `SHORTEN_STAY 4 h`. It is not the least exposed option (50.53 h above H_comf = 2.5 m, the highest of the feasible set; GOA has 15.14 h): the rule ranks calls and euros above exposure, and every feasible option stays within H_max = 4.0 m. `Retard max` is the largest gap between a leg's DAG arrival and its published arrival. Other runs, same day: `make recover SCENARIO=calm` prints no situation to solve ("Aucune situation à traiter : le plan publié reste faisable sous ces hypothèses.", DRAFT_CONFLICT listed as not treated); `--closed BCN` solves `PORT_CLOSED` at BCN (5 options, GOA chosen, 611890.45 €); `--situation DRAFT_CONFLICT` solves it at LGO (5 options, CAG chosen, 655010.45 €). Details and reasons: `docs/data-quality.md`, P8 entry.

**Deviations from the spec.** No `GROUNDED_IN` edges (see above); no ε-constraint choice (only the lexicographic rule); one situation at a time, no combined situations; the spec's "retarder (élargir la fenêtre)" is built as a shift of the published hours (D2), not as a widening of the window; the Palma daily cap (spec §2 table: "filtre de M3") is a compliance alert, not a filter, because it cannot be verified against other ships' calls (D6); no write-back of recovery runs to the graph (`Route` kind `recovery` is for P9, the CSVs are the only output); no Q5 (option hours come from the itinerary edits, not from Q5); the E5 ablation is P10 (the substitute filter is one function, `substitute_candidates`). Follow-ups: `docs/superpowers/plans/2026-12-17-p8-followups.md`.

### Dashboard (P9)
```bash
make up && make seed && make app    # http://localhost:8501
make down                           # stops Neo4j and the app
```

A French Streamlit dashboard over the same code the CLI runs (`src/cruise/app/`). The sidebar holds the choice shared by every page: `Scénario météo` (default `calm`), `Hs maximale admise (m)` (default `h_safe_m` = 5.0) and `Mode du laveur de fumées (EGCS)` (default hybrid).

| Page | What it shows |
|---|---|
| Fiche navire | Ship facts, the energy model, the Q1 draft warning for La Goulette (LGO) |
| Carte & itinéraire | The published and M2 routes on an offline map, the Hs field at a chosen hour, the legs and calls tables |
| Optimisation & Pareto | Published plan vs M2 plan, EUA and shore-value sliders, the saved ε fronts with a clickable point |
| Scénarios comparés | Two saved runs side by side: indicators, parameters, legs, duals |
| Alertes & conformité | Zone alerts of the scenario and the M3 options for the situations that arise |
| Méthode & sources | The model chapters and equations, the parameter table, the limits, the sources, a provenance lookup (Q7) |

**Demo path.** Fiche navire (LGO warning) → Optimisation & Pareto (published vs optimised; move `Prix de l'EUA` to 0 and to 150) → sidebar: `Mistral 28–31/03/2025 (rejeu)`, `Hs maximale admise` 4.0 → Alertes & conformité (zone alerts; `Évaluer les options` for the storm situation) → Optimisation & Pareto (click a front point, which gave ε = 54 h; then choose ε = 57 h in `Point du front`, which gave 647 085 €) → Scénarios comparés (`Run A` calm, `Run B` Mistral) → Méthode & sources (Q7 for Port, LGO).

**Live vs saved.**
- Live: the plan (the M1 ↔ M2 fixed point, cached per scenario, EGCS and H_max in `st.cache_resource`), the sliders, the zone alerts and the M3 evaluation.
- Read from saved runs in the graph (`make pareto … --save`): the Pareto fronts and the comparison page.
- The EUA and `Valeur d'une heure à terre` sliders re-solve only the M2 LP on the current routes: the routes stay fixed, they are not re-flown (the page says so). Measured at w = 0 on calm: hours ashore stay at 49.0 and fuel moves by less than 0.1 t across EUA 0–150.
- M3 runs only when `Évaluer les options` is clicked and is recomputed on demand, not saved (the CLI took 8.5 to 13.4 s). Pareto fronts are grouped by run id without its `:eps<NN.NN>` suffix, not by `params_hash`, because `params_hash` includes ε and so differs at every point of a front.

**Offline.** The map draws land from the seed polygon (no topojson CDN, no tiles) and `.streamlit/config.toml` turns usage statistics off; on 2026-12-17 every request of the walkthrough went to `localhost:8501`. Ports are published on 127.0.0.1 only.

**Badge rule.** Each KPI carries `vérifié`, `calculé` or `hypothèse`: the weakest of "calculé" and the statuses of the parameters it depends on (verified < calculated < assumed). Ship facts from the seed are `vérifié`; no model result is above `calculé` (`docs/data-quality.md`, P9 entry).

**Times** (2026-12-17, commit da635a1). In-page `performance.now()` from the action to Streamlit's script state returning to `notRunning`, one run each, warm container, not benchmarks:

| Action | Seconds |
|---|---|
| Optimisation & Pareto, first calm plan (cache empty) | 4.82 |
| Carte & itinéraire, calm plan cached | 0.94 |
| EUA slider 90 → 0, then 0 → 150 | 0.32, 0.32 |
| Scénarios comparés (two saved runs) | 0.65 |
| Alertes, first Mistral plan (H_max 5.0) | 7.87 |
| M3 `Évaluer les options`, Mistral H_max 4.0, first run | 8.15 |
| Same M3 request, second browser session (cache hit) | 2.53 |

**Limits.** The model's limits, the assumptions and the replayed (not observed) weather are listed on the Méthode & sources page; that page is the reference. Not checked: browsers other than Chromium, the values inside the canvas-drawn tables (covered by unit tests), `--window-tol` variants. The walkthrough and its findings: `docs/superpowers/plans/2026-12-17-p9-followups.md`.

### Experiments (P10)
```bash
make up                          # the graph must already be seeded
make experiments                 # E0–E6, under 2 minutes
make experiments EXP="E0 E2"     # a subset
```

`make experiments` runs the validation experiments of spec §9.1 through the models' public functions (the only model changes are two hooks: `recover_run(..., compat=)` for E5 and `recovery.ranked` for E6) and writes everything to `outputs/experiments/` (git-ignored): `e<N>.md` (title, duration, notes, every table), one `e<N>_<table>.csv` per table and one `e<N>_<figure>.html` per figure. A model failure inside an experiment (a NoRoute in the H_max sweep, an infeasible schedule, weather outside the snapshot window) is a table row or a note with its French message, not an abort; one that still escapes an experiment prints `E<N> : échec — <message>`, the other experiments run and the command exits 1. Neo4j down or refusing the password is one French line and exit 1 before any experiment. Same seed, snapshots and config give byte-identical CSV files: on 2026-12-18 two full runs gave the same 20 CSV files and the same 12 HTML files, and the run after the final-review fixes changed only the two CSV files those fixes target.

| Exp. | What it runs |
|---|---|
| E0 | Sea graph and M1 calm routes against Pub. 151; calm fuel at 15 and 21.8 kn against spec §2.2 |
| E1 | Published vs M2 plan on `calm`, `jul_2025`, `mistral_2025_03`, each published plan re-checked at its published hours; the calm ε front with its dual slope; the calm gain against the assumed final arrival **[H]** |
| E2 | PL ≤ OPT ≤ DAG bracketing over J tangents and Δ steps, `calm` and Mistral |
| E3 | Mistral replay: H_max sweep, M3 storm recovery at H_max = 4.0 m **[H]**, route map |
| E4 | EUA price 0–150 €/t with routes fixed, binding-row duals, phase-in 2024 vs 2026 |
| E5 | KG context ablation: no port filter, uniform φ, no zones |
| E6 | Fuel model ±20 % (k, SFOC, P_h) and n ∈ {2.4, 3.5}: M2 cost and the M3 option ranking (Kendall τ); the M3 storm choice against the value of an hour ashore, 0 to 8000 €/h **[H]** |

Measured on 2026-12-18 (commit 98c32d0): exit 0, 91 s wall for the whole batch, E6 the longest at 58.4 s. Headline results, all under the model's assumptions (fuel model calibrated without manufacturer data, replayed weather): M2 lowers the calm total cost by 0.92 %, below the 1–3.5 % the literature reports; the published plans stay within the limits at their published hours in all three scenarios (Hs up to 4.28 m on Mistral, against H_safe = 5 m **[H]**); the bracket PL ≤ OPT ≤ DAG holds on all 22 rows; at H_max = 4.0 m **[H]** M3 keeps the itinerary by shortening the Barcelona stay by 4 h; without the KG port filter M3 picks an incompatible substitute port for the Barcelona closure (1 of the 5 closures tried), and without the zones three legs cross a no-go zone; the storm ranking does not move under any E6 perturbation. Tables, hypotheses, legitimate conclusions and limits: `docs/experiments.md`.

**Figures are HTML** (Plotly with the library inlined, so they open offline). The four poster figures of spec §12 are `e3_routes.html` (map), `e1_pareto_calm.html` (Pareto with the dual slope), `e2_bracket_calm.html` (PL/DAG bracketing) and `e5_routes_zones.html` (ablation). PNG export comes with the poster (P11): it needs kaleido and a Chromium in the image, a download not yet approved. Follow-ups: `docs/superpowers/plans/2026-12-18-p10-followups.md`.

### Poster (P11)
```bash
make experiments    # needs make up and make seed; writes outputs/experiments/
make poster         # outputs/poster/poster.html, no Neo4j
make poster-pdf     # outputs/poster/poster.pdf, host Edge
```

The poster is one French A0 portrait page (841 × 1189 mm), built by `python -m cruise.poster` (`src/cruise/poster/`) inside the dev container. It reads the experiment tables (`e<N>_<table>.csv`) and figures (`e<N>_<figure>.json`, Plotly JSON) of `outputs/experiments/` and the seed files, so every number printed on it comes from those files at build time. A missing input stops the build with one line naming the file (`make experiments` writes it) and exit code 1; a value missing from a table, such as a scenario that failed, prints « — ». The output is a single self-contained HTML file (plotly.js inlined once, no network request), so it opens offline.

The layout is a dark-red frame with an illustration on top, cream cards on the left and the models and results on the right. Wording is in `text.py`, sizes and colours in `poster.css`, drawings (ship, ornament, icons, KG schema) in `art/*.svg`, and the figures' colours in `TRACE_STYLE` of `build.py`: the experiments' own files keep theirs.

`make poster-pdf` prints it with `msedge.exe --headless=new --print-to-pdf`, using its own profile directory (`outputs/poster/.edge-profile`) so that an Edge window you already have open does not get in the way. It waits until the PDF is written and its size stops changing, then checks that the PDF has exactly one page (`/Count 1`, read with `grep`) and stops with exit code 1 and the message « le PDF n'a pas exactement une page » if not; on success it prints the size. The PDF has one A0 page. The recipe needs a POSIX shell (`test`, `sleep`, `wc`, `grep`): on Windows run it from Git Bash, not from `cmd.exe` or PowerShell. This replaces the PNG export through kaleido that "Experiments (P10)" above mentions: no download and no new dependency. `outputs/` is git-ignored.

### Online dashboard

The same dashboard runs on Streamlit Community Cloud with the graph in a Neo4j Aura Free database. `streamlit_app.py` is its entry point: it puts `src/` on the import path and runs `src/cruise/app/main.py`. The dependencies come from `uv.lock`.

1. **Graph.** Create a free instance on https://console.neo4j.io and save the credentials file it offers as `aura.env` at the root of the repository (git-ignored). Then run `make seed-aura`: it loads `seed/`, then computes and saves the Pareto fronts with their M2 base plans that the dashboard reads.
2. **Dashboard.** On https://share.streamlit.io choose "Create app", this repository, branch `main`, file `streamlit_app.py`. In "Advanced settings", choose Python 3.12 and paste the credentials as secrets, in TOML (with quotes). They become environment variables:

   ```toml
   NEO4J_URI = "neo4j+s://<id>.databases.neo4j.io"
   NEO4J_USERNAME = "<user>"
   NEO4J_PASSWORD = "<password>"
   ```

**Limits of the free plans.** The app sleeps after 12 hours without a visit: the page then shows a button that wakes it. Aura Free pauses the database after 72 hours without activity and deletes it after 30 days of pause; resume it from the Aura console, or create a new one with `make seed-aura`. While the database is paused, the pages show "Neo4j injoignable".

**Checked locally (2026-12-26), not on the real services.** A clean copy of the files was run in a container limited to 2.7 GB and 2 CPUs, without `PYTHONPATH` and with the credentials only in `.streamlit/secrets.toml`: the six pages opened without error, M3 at H_max = 4.0 m on the Mistral replay gave the documented choice, and the memory peak was 853 MiB (the limit of Community Cloud is 2.7 GB).
