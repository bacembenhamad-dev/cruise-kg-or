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

## Data and attribution
Seed values are labelled `verified`, `calculated` or `assumed` (`seed/parameters.csv`) and point to `seed/sources.csv`. Distances: NGA Pub. 151 *Distances Between Ports*.

- **Weather:** Weather data by Open-Meteo.com (CC BY 4.0, https://open-meteo.com/en/licence); waves Météo-France MFWAM (`meteofrance_wave`), wind ECMWF IFS (`ecmwf_ifs`). Frozen 2025 replays in `scenarios/weather/`, not observed weather of the 2026 cruise.
- **Land and coastline:** Natural Earth 1:10m (public domain), `seed/geo/land_wmed.geojson` and `seed/geo/france_wmed.geojson`.
- **Italian marine protected areas:** `seed/geo/it_mpa_osm.geojson`, © OpenStreetMap contributors (ODbL).

## Notes
- Host Python virtualenvs are blocked by Windows App Control on this machine, so never `uv run` on the host.
- `make test-int` wipes the graph (Neo4j Community has a single user database). `make seed` rebuilds everything derived from `seed/` and keeps saved runs, which live only in the graph, but `make test-int` deletes them for good.
- Design: `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`.
