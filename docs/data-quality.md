# Data quality log

Findings from the checks run on `seed/`. A finding here is a fact about the data, not a test failure.

## 2026-11-27 — itinerary time basis

- Published times are read as **local port time** (assumption: cruise schedules are published in local time; not confirmed on the Cruisebound page). In July, France, Spain and Italy are UTC+2 and Tunisia UTC+1 (no DST), so `utc_offset_h` converts each call to UTC before hours from T0 are computed.
- Effect: Barcelona → La Goulette takes 39 h (not 38 h, 12.5 kn instead of 12.8 kn); La Goulette → Palermo takes 14 h (not 15 h, 13.4 kn instead of 12.5 kn). The implied speeds in spec §2.3 used the naive arithmetic.

## 2026-11-27 — distance matrix (M0)

- 18 ports, 153 pairs: 64 published (NGA Pub. 151), 89 great-circle lower bounds (`kind = gc`).
- La Goulette rows are the Pub. 151 Tunis values minus 5 nm (source `NGA_PUB151_LGO_ADJ`): an estimate, kept as `pub151` because the route is published up to the last 5 nm.
- **Triangle check** (`triangle_violations`, Floyd-Warshall on the published arcs only, tol = 0): **no violation**. No published distance is longer than a chain of other published legs.
- **Published ≥ great circle** for every published pair. Ratio published / great circle ranges from 1.007 (Palermo – La Spezia) to 1.67 (Palermo – Valletta, which rounds western Sicily), so great-circle values must stay labelled as lower bounds.
