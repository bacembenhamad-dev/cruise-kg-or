# cruise-kg-or

Decision support for the navigation of one cruise ship. A Neo4j knowledge graph of the ship, its ports and the regulations, together with frozen weather data, feeds operations-research models: weather routing by shortest path, schedule and speed by linear programming with duality and by a time-graph shortest path, ε-constraint Pareto fronts, and schedule recovery.
It runs on one real itinerary, the 7-night Western Mediterranean cruise of MSC Meraviglia from Marseille on 2026-07-20, and is shown in a French Streamlit dashboard, seven validation experiments and an A0 poster.
Everything runs in Docker. ESSAI (2nd year) *Recherche opérationnelle* project by Bacem Ben Hamad, due 2026-12-27, also a portfolio piece.

**Live dashboard:** https://cruise-kg-or.streamlit.app (in French). After 12 hours without a visit it sleeps: press the button on the page to wake it.

**Status:** P0–P11 done (data, knowledge graph, M0–M3, hand simplex, Pareto, dashboard, experiments E0–E6, poster).

## Problem

A cruise ship is sold on a fixed commercial itinerary: the order of the calls and their published hours do not change. Before and during the voyage the operator still has to decide:

- which **route** to follow between two ports, given the weather and the regulated zones;
- at what **hour** to arrive and leave inside the port slots, and therefore at what **speed** to sail each leg;
- and, when something goes wrong (a storm, a closed port, a data conflict), which **recovery measure** to apply: delay, shorten, skip or substitute a call.

These decisions trade cost (fuel plus EU ETS carbon), safety (hard constraints), comfort and time ashore. Shipping has been inside the EU ETS since 2024 (100 % of 2026 emissions are surrendered) and the Mediterranean has been a SOx emission control area since 1 May 2025, so the marginal cost of a knot has changed.

## Research question

> To what extent does coupling a maritime knowledge graph (ship, ports, regulations, weather) with the operations-research methods of the course (shortest paths, and linear programming with duality) improve a cruise ship's navigation decisions on a real 7-night cruise in the Western Mediterranean, compared with the published plan and with an optimisation that has no context?

The first comparison is experiment E1 (published plan against the M2 plan), the second is E5 (the same pipeline with parts of the graph's context removed).

**Answer, under the model's assumptions.** Against the published plan the gain is modest: −0.92 % of cost and −0.85 % of fuel on `calm`, with the same hours ashore. Against an optimisation without context, the graph mostly brings compliance: without it 3 legs cross a no-go zone and 1 of the 5 port closures tried leads to an incompatible substitute, while the ETS part changes the cost of the decision by only 10.74 €. After a storm M3 ranks the recovery measures, but its choice depends on what the company thinks an hour ashore is worth (E6).

## Architecture

```mermaid
flowchart TB
    S["seed/<br/>ship, ports, regulations,<br/>sources, parameters"] -->|make seed| KG[("Neo4j<br/>knowledge graph")]
    S -->|"timetable, sea graph,<br/>ship, parameters"| M1
    W["frozen weather<br/>snapshots"] --> M1
    KG <-->|"zones and rules in,<br/>saved runs out"| M1
    subgraph OR["Operations-research models"]
        M0["M0 Floyd<br/>distance checks"] --> M1["M1 Moore-Dijkstra<br/>weather routing"]
        M1 <-->|fixed point| M2["M2-PL schedule LP<br/>duals, ε-constraint"]
        M2 <-->|"bracketing PL ≤ OPT ≤ DAG"| DAG["M2-DAG<br/>ranks, Bellman-Ford"]
        DAG --> M3["M3 recovery<br/>option enumeration"]
    end
    M3 -->|"plans, fronts,<br/>recovery choices"| D["Streamlit dashboard<br/>6 pages, French"]
    M3 --> E["Experiments E0–E6<br/>CSV, figures"]
    E --> P["A0 poster<br/>HTML and PDF"]
```

The knowledge graph gives the models the zones to avoid (Q8), the ETS coverage of each leg and stay (Q2, Q9), the stay tax (Q10), the ports compatible with the ship (Q1, which also flags the contradictory draft at La Goulette) and the recovery measures of each situation with their rules (Q6, Q11). The dashboard also reads the zones crossed (Q3) and the provenance of ports, rules and routes (Q7). Q4 and Q5 read back the stored sea graph and port windows and only serve the tests: the models take the sea graph, the timetable, the ship and the parameters from `seed/`. The models write their runs back to it for comparison. The decomposition into M1 then M2, repeated to a fixed point, is exact for each sub-problem but guarantees no global optimum.

## Models

Formulations, parameters and the differences from the design spec are in [`docs/model.md`](docs/model.md).

| Model | Course chapter | Method | Module | Formulation |
|---|---|---|---|---|
| M0 | Ch8 | Floyd-Warshall on the published distances: triangle-inequality alerts | `src/cruise/models/floyd.py` | [M0](docs/model.md#m0-floyd-warshall) |
| M1 | Ch7 | Moore-Dijkstra on a sea graph, arcs pruned by Hs, wind and no-go zones, weights at the estimated passage hours | `src/cruise/models/dijkstra.py`, `routing.py` | [M1](docs/model.md#m1-moore-dijkstra-weather-routing) |
| M2-PL | Ch1–Ch6 | Schedule and speeds as an LP: 12 tangents of the convex fuel curve plus refinement, HiGHS, dual prices; a hand tableau simplex checks it | `src/cruise/models/m2_lp.py`, `simplex.py` | [M2-PL](docs/model.md#m2-pl-schedule-linear-program) |
| M2-DAG | Ch7, Ch8 | Shortest path by ranks on a (call, hour) graph, Δ = 15 min, stay arcs that turn negative when an hour ashore is valued above the berth cost, Bellman-Ford as a check | `src/cruise/models/m2_dag.py`, `ranks.py` | [M2-DAG](docs/model.md#m2-dag-time-graph-shortest-path) |
| ε-constraint | Ch5 | Cost against hours ashore, one LP per ε; the dual is the slope of the Pareto front | `src/cruise/models/pareto.py` | [ε-constraint](docs/model.md#epsilon-constraint-pareto-front) |
| M3 | Ch1 | Exact enumeration of recovery options built from the graph's measures, evaluated by M1 and M2-DAG, lexicographic choice | `src/cruise/models/recovery.py`, `recover.py` | [M3](docs/model.md#m3-recovery) |

## Results

Experiments E0–E6 of the spec, rerun by `make experiments`. Every number below is measured and is copied from [`docs/experiments.md`](docs/experiments.md), which has the tables, the hypotheses and what each experiment does not show. They hold under the model's assumptions (fuel model calibrated without manufacturer data, replayed weather, company-policy thresholds), not against the real ship. **[H]** marks an assumed value.

- **[E0 Calibration](docs/experiments.md#e0--calibration):** the six itinerary legs lie inside ±8 % of NGA Pub. 151 on the sea graph (ratios 0.99 to 1.05); calm fuel is 116.32 t/day at 15 kn and 231.90 t/day at 21.8 kn, within 0.28 % of the spec's plausibility figures. That fuel check is circular: the model is plausible, not validated.
- **[E1 Published against optimised](docs/experiments.md#e1--published-vs-optimised):** on `calm` the M2 plan costs 607529.43 € against 613141.24 € published, **−0.92 %** (−0.89 % on `jul_2025` and on `mistral_2025_03`). Fuel falls by 0.85 %, below the 1–3.5 % of the literature. The final arrival at Marseille is not published: it is assumed 160.8 h after departure **[H]**, and between 155.5 and 165 h the gain ranges from −0.79 to −1.66 %. Time moves between legs and hours ashore stay at 49.00. The published plans stay within the limits at their published hours in all three scenarios (Hs max 4.28 m on Mistral, against H_safe = 5 m **[H]**). Pareto front on `calm`: from 49 to 59 h ashore the cost rises from 607529.43 to 665172.50 € and the dual slope from 3180.39 to 10955.10 €/h.
- **[E2 Bracketing](docs/experiments.md#e2--bracketing-pl--opt--dag):** PL ≤ OPT ≤ DAG holds on all 22 rows. On `calm` the tangent LP is 4596.60 € under OPT at J = 3 and 24.28 € under at J = 33; the DAG is 0.14 € over at Δ = 7.5 min. In the two-leg slice around La Goulette the admissible region is a triangle and the M2 optimum, (37.00, 14.14) h at 607529.43 €, is one of its vertices.
- **[E3 Storm](docs/experiments.md#e3--storm-mistral-replay):** the Mistral replay creates a storm situation only below the default limit: in the H_max sweep M1 finds no route Marseille → Barcelona at the published hours at 4.0, 3.8 and 3.5 m, and finds one from 4.2 to 5.0 m. At the default H_safe = 5 m the published plan stays feasible (published Hs max 4.28 m). E3 runs M3 at the sensitivity threshold H_max = 4.0 m **[H]**, which is not a company limit: M3 enumerates 11 options, 8 feasible and 3 not; it keeps the itinerary by shortening the Barcelona stay by 4 h, at 640913.66 € (Barcelona tax included, so not comparable with the E1 costs) with Hs max 3.96 m. That is also the feasible option with the most hours above H_comf (50.53 h).
- **[E4 Regulation](docs/experiments.md#e4--regulation):** from 0 to 150 €/t of EUA the `calm` ETS cost rises from 0.00 to 231094.85 €. The speed effect is small and only partly the one predicted: LGO → PMO (50 % ETS) speeds up from 14.11 to 14.33 kn while BCN → LGO stays at 13.09 kn, already at the shortest time its port windows allow (37.00 h). The 2024 phase-in gives an ETS cost of 55471.48 € against 138668.98 € in 2026.
- **[E5 Ablation of the KG context](docs/experiments.md#e5--ablation-of-the-kg-context):** without the zones, 3 legs cross the no-go zone (LGO → PMO, PMO → NAP, NAP → LIV). With a uniform ETS share the plan's ETS cost is misestimated by 37057.14 €, but the decision regret is only ≈ 10.74 €: the error is in the estimate, hardly in the decision. Without the port filter M3 picks an incompatible substitute (VFR) for the Barcelona closure, 1 of the 5 closures tried.
- **[E6 Sensitivity](docs/experiments.md#e6--sensitivity):** the ranking of the M3 storm options does not move: Kendall τ = 1.00 on all 9 rows (the base and 8 perturbations of k, SFOC, P_h and n). The M2 gain ranges from −0.60 % to −1.15 %. The choice does depend on the value of an hour ashore, 0 € by default **[H]**: M3 still shortens Barcelona by 4 h at 3000 €/h, by 2 h at 3500 and 6000 €/h, and delays the departure by 2 h at 8000 €/h.

## Dashboard

A French Streamlit dashboard ([online](https://cruise-kg-or.streamlit.app), or `make app` and http://localhost:8501) over the same code the CLI runs. The sidebar holds the weather scenario, the maximum Hs allowed and the scrubber mode; every KPI carries a badge `vérifié`, `calculé` or `hypothèse`.

| Page | What it shows |
|---|---|
| Fiche navire | Ship facts, the energy model, the draft warning for La Goulette |
| Carte & itinéraire | Published and M2 routes on an offline map, the Hs field, the legs and calls tables |
| Optimisation & Pareto | Published plan against M2 plan, EUA and shore-value sliders, the saved ε fronts |
| Scénarios comparés | Two saved runs side by side |
| Alertes & conformité | Zone alerts and the M3 options for the situations that arise |
| Méthode & sources | The equations, the parameter table, the limits, a provenance lookup |

The screenshots below come from the demo rehearsal (2026-12-20). The 5-minute live demo script, in French, is [`docs/demo.md`](docs/demo.md).

**Carte & itinéraire.** This is the calm scenario. It shows the published legs, the M1 routes, the regulatory zones and the Hs field at T0 + 9 h.

![Carte & itinéraire: published legs, M1 routes, regulatory zones and the Hs field](docs/img/map.png)

**Optimisation & Pareto.** This is the published plan against the M2 plan in the calm scenario. Total cost falls from 613 141 € to 607 529 € (−0.92 %), and the table below it gives the dual value of one more hour.

![Optimisation & Pareto: published plan against the M2-PL plan, with dual hour values](docs/img/optimisation.png)

**Alertes & conformité.** This is the Mistral replay at the sensitivity threshold H_max = 4.0 m [H]. M1 finds no route MRS → BCN, so M3 ranks its options and picks "shorten the BCN call by 4 h", at 640 913.66 €.

![Alertes & conformité: M3 recovery options and the lexicographic choice](docs/img/recovery.png)

## Quickstart
Everything runs in Docker; only Docker Desktop and GNU make are needed on the host.

```bash
cp .env.example .env   # set NEO4J_PASSWORD (8+ characters)
make build             # dev image (Python 3.12 + uv)
make up                # Neo4j 5 Community, waits until healthy
make test              # unit tests
make test-int          # integration tests against Neo4j
make seed              # load seed/ into the graph
make app               # dashboard: http://localhost:8501
make experiments       # E0–E6 into outputs/experiments/ (about 3 minutes)
make poster            # A0 poster HTML into outputs/poster/ (after make experiments)
make poster-pdf        # poster PDF with the host's Microsoft Edge (after make poster)
```

Neo4j Browser: http://localhost:7474 (user `neo4j`, password from `.env`).

- `make test-int` wipes the graph (Neo4j Community has a single user database). `make seed` rebuilds everything derived from `seed/` and keeps saved runs, which live only in the graph, but `make test-int` deletes them for good.
- Python runs in the containers only: the `make` targets call `uv run` inside Docker, never on the host.
- `make poster-pdf` needs a POSIX shell (Git Bash on Windows): its recipe uses `test`, `sleep`, `wc` and `grep`. Run it from Git Bash, not from `cmd.exe` or PowerShell.

## Commands

[`docs/commands.md`](docs/commands.md) lists every `make` target with its options, and keeps the notes of each phase: Pareto and saved runs, the hand simplex, M2-DAG, M3 recovery, the dashboard, the experiments and the poster. For instance `make route SCENARIO=mistral_2025_03`, `make schedule SCENARIO=calm`, `make pareto SCENARIO=calm ARGS="--comfort --save"`, `make dag SCENARIO=calm` and `make recover SCENARIO=mistral_2025_03 ARGS="--h-max 4.0"`.

## Limitations

- **No global optimum.** The problem is decomposed (routes by M1, then hours and speeds by M2, repeated to a fixed point). Each sub-problem is solved exactly, the whole is not, and a `NoRoute` from M1 is not a proof of infeasibility.
- **Fuel model without manufacturer data.** No consumption figure is public for the ship; the model is calibrated on the pod power and on measurements of a Voyager-class diesel-electric ship. Results are best read in relative terms, and E6 shows the M2 gain moving between −0.60 % and −1.15 %.
- **Replayed weather.** The scenarios are frozen 2025 fields shifted onto the 2026 timeline (and one synthetic calm scenario), never the weather of the cruise.
- **Thresholds are assumptions.** H_safe = 5 m, H_comf = 2.5 m and the 45 kn wind limit are company-policy values **[H]**; no regulation fixes an Hs limit. The scrubber type, the port closures, the final arrival hour, the value of an hour ashore and the Barcelona tax column assignment are also assumed or inferred.
- **Modest gains expected.** The literature reports 1–3.5 % of fuel from speed optimisation on a fixed schedule, and this project measures −0.85 % of fuel (−0.92 % of cost).

**Directions:** a unified space-time model (Wang, Mao & Eriksson 2019), calibration on AIS data, the ship's response operators for real comfort, shore power and FuelEU at fleet level.

## Data and attribution
Seed values are labelled `verified`, `calculated` or `assumed` (`seed/parameters.csv`) and point to `seed/sources.csv`. Distances: NGA Pub. 151 *Distances Between Ports*.

- **Weather:** Weather data by Open-Meteo.com (CC BY 4.0, https://open-meteo.com/en/licence); waves Météo-France MFWAM (`meteofrance_wave`), wind ECMWF IFS (`ecmwf_ifs`). Frozen 2025 replays in `scenarios/weather/`, not observed weather of the 2026 cruise.
- **Land and coastline:** Natural Earth 1:10m (public domain), `seed/geo/land_wmed.geojson` and `seed/geo/france_wmed.geojson`.
- **Italian marine protected areas:** `seed/geo/it_mpa_osm.geojson`, © OpenStreetMap contributors (ODbL).

## Documentation

- [Design spec](docs/superpowers/specs/2026-11-27-cruise-dss-design.md) (in French): research, regulations, model design, validation plan.
- [`docs/model.md`](docs/model.md): the formulations as implemented.
- [`docs/references.md`](docs/references.md): the literature, with DOIs.
- [`docs/experiments.md`](docs/experiments.md): experiments E0–E6, measured values and what they do not show.
- [`docs/data-quality.md`](docs/data-quality.md): the data and model checks of each phase.
- [`docs/demo.md`](docs/demo.md): the 5-minute live demo script (in French).
- [`docs/commands.md`](docs/commands.md): every command and the notes of each phase.

## Layout
```
src/cruise/      → package: config, data loaders, kg (driver, schema, seed, queries), models, app, experiments (E0–E6), poster
seed/            → hand-curated reference data, every row cites a source in seed/sources.csv
conf/config.yaml → non-secret settings
streamlit_app.py → entry point of the online dashboard (docs/commands.md, "Online dashboard")
tests/unit       → fast tests (no services)
tests/integration→ tests against the Neo4j container
docker/          → Dockerfile (base/dev/app stages) + docker-compose.yml (neo4j, dev, app)
docs/            → design spec and implementation plans
```
