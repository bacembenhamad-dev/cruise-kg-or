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
| `make schedule SCENARIO=<id> ARGS="--h-max 4.2 --egcs open_loop"` | Horaire M2-PL, after `make up` and `make seed` (Q2, Q8, Q9 from Neo4j): M1 routes and the LP schedule (fixed point), run header + legs, calls, totals and value-of-hour tables + `outputs/m2_<id>[_hmax<M>][_<egcs>]_{legs,calls,totals,duals}.csv`; NoRoute and "aucun horaire ne respecte les fenêtres" exit 1 and are results, not proofs |
| `make shell` | Bash inside the dev container |

## Data and attribution
Seed values are labelled `verified`, `calculated` or `assumed` (`seed/parameters.csv`) and point to `seed/sources.csv`. Distances: NGA Pub. 151 *Distances Between Ports*.

- **Weather:** Weather data by Open-Meteo.com (CC BY 4.0, https://open-meteo.com/en/licence); waves Météo-France MFWAM (`meteofrance_wave`), wind ECMWF IFS (`ecmwf_ifs`). Frozen 2025 replays in `scenarios/weather/`, not observed weather of the 2026 cruise.
- **Land and coastline:** Natural Earth 1:10m (public domain), `seed/geo/land_wmed.geojson` and `seed/geo/france_wmed.geojson`.
- **Italian marine protected areas:** `seed/geo/it_mpa_osm.geojson`, © OpenStreetMap contributors (ODbL).

## Notes
- Host Python virtualenvs are blocked by Windows App Control on this machine, so never `uv run` on the host.
- `make test-int` wipes the graph (Neo4j Community has a single user database). Everything in it is derived from `seed/`, so `make seed` rebuilds it.
- Design: `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`.
