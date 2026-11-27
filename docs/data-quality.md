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

## 2026-11-27 — land mask and zones (P3)

- Land is Natural Earth 1:10m (land + minor islands, v5.1.1) clipped to the `sea_graph` bbox and committed as `seed/geo/land_wmed.geojson` (6-decimal coordinates). The 1:10m coastline is generalised: small harbours, breakwaters and narrow straits are not resolved, so the land mask is a routing aid, not a chart.
- **PSSA western and northern edges.** MEPC.380(80) Annex 1 gives points A-J. The ring is closed with the bbox edges (J up to `lat_max`, west to `lon_min`, south to A's latitude), then land is subtracted. Between H and I the PSSA boundary follows the Sardinian coast; here it is the straight H-I segment, which stands in for that coast. The polygon is therefore an approximation of the legal area along H-I.
- **FR_3NM spill-over.** `FR_3NM` is the French land buffered by 3 nm minus land. Near the Spanish and Italian borders (Cerbere, Menton) the buffer extends up to 3 nm into non-French waters. The zone is slightly larger than French waters there.
- **No Bonifacio zone.** The MEPC.204(62) coordinates of the Strait of Bonifacio PSSA were not obtained, so no `BONIFACIO_STRAIT` zone exists and `BONIFACIO_BONIFREP` has no APPLIES_TO edge. The strait is off the published itinerary.
- **Sea graph port links (2026-11-27).** La Spezia (SPE) has a 3.0 nm clearance override (`sea_graph.port_clearance_overrides_nm`, assumed): with the nominal 1.5 nm no straight segment to the 0.2° grid clears the pinched gulf mouth of the 1:10m coastline. PMO, MSN and VLT each have a single access link.
- **Weather zones** are eight disjoint boxes (`seed/geo/weather_zones.csv`, source `ASSUMPTION`), minus land; sea outside the boxes belongs to no weather zone.
