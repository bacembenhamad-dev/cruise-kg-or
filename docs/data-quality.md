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

## 2026-11-27 — sea graph vs Pub. 151 (E0, P3)

- Graph: 2,774 nodes, 18,298 edges (`res_deg = 0.2`). Ratio = graph shortest distance / published distance over the 64 published pairs: **median 1.022, min 0.959, max 2.961**.
- **Itinerary legs** (all inside ±8 %): MRS-BCN 0.995, BCN-LGO 0.995, LGO-PMO 1.035, PMO-NAP 1.017, NAP-LIV 1.032, LIV-MRS 1.052.
- **Nine published pairs fall outside ±8 %** (none is an itinerary leg, so this is a finding, not a failure): LGO-VLT 1.095, CIV-AJA 1.100, PMO-VLT 1.108, BCN-MSN 1.156, NAP-VLT 1.185, MRS-MSN 1.299, GOA-MSN 1.388, NAP-MSN 2.712, PMO-MSN 2.961.
- Messina (MSN) dominates: the 1:10m land mask and the 0.2° grid do not resolve the Strait of Messina, so routes to MSN from the north and from Palermo go around Sicily instead of through the strait. Pairs to Valletta and CIV-AJA are 10 to 19 % long (coarse grid, generalised coastline).
- Effect: the graph overstates these distances; do not use MSN legs from the graph without a note.

## 2026-11-27 — frozen weather scenarios (P3)

- Three scenarios are frozen under `scenarios/weather/` (459 sea points of a 0.5° lattice, 192 hourly steps, sha256 in each manifest): `jul_2025`, `mistral_2025_03`, `calm` (all-zero baseline, no external data). Marine: Open-Meteo Marine API, `meteofrance_wave`; wind: Open-Meteo Archive API, `ecmwf_ifs` (knots); both GMT. Weather data by Open-Meteo.com (CC BY 4.0), https://open-meteo.com/en/licence. Raw batches are cached in `data/cache/weather/<id>/` (git-ignored); 10 HTTP requests per replay scenario.
- **`mistral_2025_03` and `jul_2025` are replays**: fields of 29 Mar - 5 Apr 2025 and 20 - 27 Jul 2025 laid on the 2026 cruise timeline (T0 = 2026-07-20 17:00 UTC, Marseille 19:00 CEST). They are not observed or forecast weather for the 2026 cruise.
- **Maxima over the window** (UTC times of the 2025 source data). `mistral_2025_03`, whole lattice: Hs 6.94 m (40.0N 5.0E, 29 Mar 21:00), wind 48.8 kn (42.5N 3.5E, 29 Mar 13:00), gusts 71.7 kn (42.5N 3.5E, 29 Mar 14:00); Gulf of Lion box (`LION`): Hs 5.62 m (42.0N 4.0E, 29 Mar 21:00), wind 48.8 kn and gusts 71.7 kn (same point and times). `jul_2025`, whole lattice: Hs 3.26 m (37.0N 2.5E, 25 Jul 06:00), wind 29.5 kn (42.5N 6.0E, 26 Jul 22:00), gusts 41.6 kn (35.0N 6.0E, 25 Jul 18:00); `LION`: Hs 3.08 m (42.0N 6.0E, 26 Jul 18:00), wind 29.5 kn, gusts 40.2 kn (43.0N 5.5E, 27 Jul 01:00). July LION Hs is 55 % of the Mistral value.
- **Missing wave data at the lattice edge.** 45 of 459 points (9.8 %) have no Marine value at any hour (the four wave variables are NaN for the whole window): the whole southern row (35.0N, lon -0.5 to 10.5) and the points on the western (lon -0.5) and eastern (lon 16.5) bbox edges. `meteofrance_wave` does not cover them. Wind has no missing value. None of the itinerary ports or legs lies on these edge points. The unit test `test_few_missing_values` (< 5 % NaN per variable) therefore fails on the frozen data; this is recorded here, not worked around.
