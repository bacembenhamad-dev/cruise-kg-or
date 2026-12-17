# cruise-kg-or

**Goal:** Decision support for the navigation of one cruise ship (MSC Meraviglia, real 7-night Western Mediterranean itinerary of 2026-07-20) — a Neo4j knowledge graph of ship, ports, regulations and weather feeding operations-research models (shortest paths, linear programming with duality, multi-objective ε-constraint), shown in a Streamlit dashboard.
**Context:** ESSAI 2nd year, *Recherche opérationnelle* project (due 2026-12-30) and portfolio piece.
**Type:** data-pipeline + optimisation + dashboard
**Status:** in progress (P0–P2: scaffold, seed data, knowledge graph)
**Started:** 2026-11-27

## Quickstart
Everything runs in Docker; only Docker Desktop and GNU make are needed on the host.

```bash
cp .env.example .env   # set NEO4J_PASSWORD (8+ characters)
make build             # dev image (Python 3.12 + uv)
make up                # Neo4j 5 Community, waits until healthy
make test              # unit tests
make test-int          # integration tests against Neo4j
make seed              # load seed/ into the graph
```

Neo4j Browser: http://localhost:7474 (user `neo4j`, password from `.env`).

## Layout
```
src/cruise/      → package: config, data loaders, kg (driver, schema, seed, queries), models
seed/            → hand-curated reference data, every row cites a source in seed/sources.csv
conf/config.yaml → non-secret settings
tests/unit       → fast tests (no services)
tests/integration→ tests against the Neo4j container
docker/          → Dockerfile (base/dev/app stages) + docker-compose.yml (neo4j, dev, app)
docs/            → design spec and implementation plans
```

## Commands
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
| `make compare ARGS="<run_a> <run_b>"` | Two saved runs side by side (parameters, totals, legs, value of an hour); `ARGS=--list` lists the saved runs |
| `make shell` | Bash inside the dev container |

## P6 — Pareto & saved runs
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

## Hand simplex (P5b)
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

## M2-DAG (P7)
```bash
make dag SCENARIO=calm
make dag SCENARIO=mistral_2025_03
make dag SCENARIO=calm ARGS="--w 5000"          # negative arcs (w is an assumption)
make dag SCENARIO=calm ARGS="--window-tol 2"    # the Barcelona tax step
```

**The graph.** Nodes are (call, hour): each call's arrival and departure windows are cut into grids of step Δ (15 min by default; D_0 and the final arrival are single nodes). A sail arc goes from a departure slot to an arrival slot of the next call with the cost of the leg flown in that time; a stay arc goes from an arrival slot to a departure slot with the berth cost of the stay, minus `w` per hour ashore, plus the Barcelona cruise tax. The graph is acyclic by construction, so the shortest path is found by the rank algorithm (Ch7), in one pass over the nodes in rank order, and the result is checked against Bellman-Ford. With no tax and static slots the path length is exactly the M2 objective, which is what lets E2 bracket the optimum: tangent LPs below, DAG grids above.

**Deviation from the spec (D3).** The spec says "M1 relancé par créneau". Re-routing at every slot is too slow (a `make route` of the 6 legs took 6.3 s wall on 2026-12-17, a bare container start 1.1 s, so about 46 re-routings would miss the < 2 s demo target), so the path of each leg stays the one of the M1 ↔ M2 fixed point and is re-timed at each departure slot (weather and limits re-read at that hour, a slot that breaks H_max / W_max is pruned). D_0 (Marseille) is fixed by the itinerary, so leg 1 has a single departure slot. Slots are pruned at the fixed-point speed, but the sail arc the path picks can use any admissible speed, so after the solve the chosen schedule is re-checked: each leg is re-flown from its chosen departure at the speed it really uses, and `make dag` exits 1 (French message naming the legs) if that breaks H_max / W_max. Pruning each (τ, τ′) pair at its own speed is a follow-up (`docs/superpowers/plans/2026-12-17-p7-followups.md`). `--w` re-solves the DAG on the w = 0 fixed point (routes are not re-flown at the new hours), so the printed "Point fixe … convergé" line describes the w = 0 plan.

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
| `calm` | 607529.43 | 607554.20 | 24.76 | 92 / 567 | 0.010 | 0.000 | 0.001 |
| `mistral_2025_03` | 624526.16 | 624548.31 | 22.15 | 92 / 567 | 0.010 | 0.000 | 0.001 |

Ranks and Bellman-Ford agree on all four runs, the E2 checks hold, the safety re-check passes on all four (exit 0), and the ranks time (printed 0.000 to 0.001 s) and the build time (0.010 to 0.019 s, the larger value on the `--window-tol 2` run) are under the spec's 0.1 s and the demo's 2 s. The whole `make dag` takes 7.3 to 7.6 s wall (one run each), of which the DAG part (build + ranks + Bellman-Ford) is at most 0.024 s (the `--window-tol 2` run: 0.019 + 0.001 + 0.004); the rest (container start, the M1 ↔ M2 fixed point, the E2 LPs) was not timed separately. The totals block also prints the tax-inclusive objective of both sides: on `calm` the DAG is 24.76 EUR above the LP with the tax as without it (same tax on both), but under `--window-tol 2` the exact-cost gap (+8431.46 EUR) reverses to -544.54 EUR with the tax counted, because M2-PL cannot see the tax step. Details and the `--w 5000` and `--window-tol 2` runs: `docs/data-quality.md`.

## Data and attribution
Seed values are labelled `verified`, `calculated` or `assumed` (`seed/parameters.csv`) and point to `seed/sources.csv`. Distances: NGA Pub. 151 *Distances Between Ports*.

- **Weather:** Weather data by Open-Meteo.com (CC BY 4.0, https://open-meteo.com/en/licence); waves Météo-France MFWAM (`meteofrance_wave`), wind ECMWF IFS (`ecmwf_ifs`). Frozen 2025 replays in `scenarios/weather/`, not observed weather of the 2026 cruise.
- **Land and coastline:** Natural Earth 1:10m (public domain), `seed/geo/land_wmed.geojson` and `seed/geo/france_wmed.geojson`.
- **Italian marine protected areas:** `seed/geo/it_mpa_osm.geojson`, © OpenStreetMap contributors (ODbL).

## Notes
- Host Python virtualenvs are blocked by Windows App Control on this machine, so never `uv run` on the host.
- `make test-int` wipes the graph (Neo4j Community has a single user database). `make seed` rebuilds everything derived from `seed/` and keeps saved runs, which live only in the graph, but `make test-int` deletes them for good.
- Design: `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`.
