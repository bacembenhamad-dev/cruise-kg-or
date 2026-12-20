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

- Land is Natural Earth 1:10m (land + minor islands, v5.1.1) clipped to the `sea_graph` bbox grown by 1° on every side (`MARGIN_DEG`; with an exact clip, grid points on the bbox edge lay on the border of land and counted as sea) and committed as `seed/geo/land_wmed.geojson` (6-decimal coordinates). The 1:10m coastline is generalised: small harbours, breakwaters and narrow straits are not resolved, so the land mask is a routing aid, not a chart.
- **PSSA western and northern edges.** MEPC.380(80) Annex 1 gives points A-J. The ring is closed with the bbox edges (J up to `lat_max`, west to `lon_min`, south to A's latitude), then land is subtracted. Between H and I the PSSA boundary follows the Sardinian coast; here it is the straight H-I segment, which stands in for that coast. The polygon is therefore an approximation of the legal area along H-I.
- **FR_3NM spill-over.** `FR_3NM` is the French land buffered by 3 nm minus land. Near the Spanish and Italian borders (Cerbere, Menton) the buffer extends up to 3 nm into non-French waters. The zone is slightly larger than French waters there.
- **No Bonifacio zone.** The MEPC.204(62) coordinates of the Strait of Bonifacio PSSA were not obtained, so no `BONIFACIO_STRAIT` zone exists and `BONIFACIO_BONIFREP` has no APPLIES_TO edge. The strait is off the published itinerary.
- **Sea graph port links (2026-11-27).** La Spezia (SPE) has a 3.0 nm clearance override (`sea_graph.port_clearance_overrides_nm`, assumed): with the nominal 1.5 nm no straight segment to the 0.2° grid clears the pinched gulf mouth of the 1:10m coastline. PMO, MSN and VLT each have a single access link.
- **Weather zones** are eight disjoint boxes (`seed/geo/weather_zones.csv`, source `ASSUMPTION`), minus land; sea outside the boxes belongs to no weather zone. A leg stretch lying exactly on an edge shared by two boxes (NAP-LIV runs 9 nm along 40.6N, the TYRRH_N / TYRRH_S edge) is counted once, in the box listed first in the file (`zone_crossings`), so a leg's weather-zone lengths never exceed the leg.

## 2026-11-27 — sea graph vs Pub. 151 (E0, P3)

- Graph (`res_deg = 0.2`): **2,403 nodes = 2,385 grid + 18 ports, 17,206 edges** (17,163 lanes, 43 access links). `build_sea_graph` drops the parts of the grid that reach no port (2026-11-27 review): 185 grid nodes and their 1,092 lanes, of which 179 nodes are the Adriatic inside the bbox (12.3-16.5E, 41.4-44.6N; its only opening, the Strait of Otranto, lies east of 16.5E), 2 near 43.4N 16.4E and 4 single nodes without any lane. Before: 2,588 nodes = 2,570 grid + 18 ports, 18,298 edges (after the 1° land margin; 2,774 nodes before it, counting 186 land nodes on the bbox edge). No shortest distance changes: the dropped nodes reach no port. Ratio = graph shortest distance / published distance over the 64 published pairs: **median 1.022, min 0.959, max 2.961**.
- **Itinerary legs** (all inside ±8 %): MRS-BCN 0.995, BCN-LGO 0.994, LGO-PMO 1.035, PMO-NAP 1.017, NAP-LIV 1.032, LIV-MRS 1.052.
- **Nine published pairs fall outside ±8 %** (none is an itinerary leg, so this is a finding, not a failure): LGO-VLT 1.095, CIV-AJA 1.100, PMO-VLT 1.108, BCN-MSN 1.156, NAP-VLT 1.185, MRS-MSN 1.299, GOA-MSN 1.388, NAP-MSN 2.712, PMO-MSN 2.961.
- Messina (MSN) dominates: the 1:10m land mask and the 0.2° grid do not resolve the Strait of Messina, so routes to MSN from the north and from Palermo go around Sicily instead of through the strait. Pairs to Valletta and CIV-AJA are 10 to 19 % long (coarse grid, generalised coastline).
- Effect: the graph overstates these distances; do not use MSN legs from the graph without a note.

## 2026-11-27 — frozen weather scenarios (P3)

- Three scenarios are frozen under `scenarios/weather/` (414 sea points of a 0.5° lattice, 192 hourly steps; each manifest carries `fields_sha256` of the npz bytes and `manifest_sha256` of its own content, both checked on load): `jul_2025`, `mistral_2025_03`, `calm` (all-zero baseline, no external data). Marine: Open-Meteo Marine API, `meteofrance_wave`; wind: Open-Meteo Archive API, `ecmwf_ifs` (knots); both GMT. Weather data by Open-Meteo.com (CC BY 4.0), https://open-meteo.com/en/licence. Raw batches are cached in `data/cache/weather/<id>/` (git-ignored); 10 HTTP requests per replay scenario.
- **`mistral_2025_03` and `jul_2025` are replays**: fields of 29 Mar - 5 Apr 2025 and 20 - 27 Jul 2025 laid on the 2026 cruise timeline (T0 = 2026-07-20 17:00 UTC, Marseille 19:00 CEST). They are not observed or forecast weather for the 2026 cruise.
- **Maxima over the window** (UTC times of the 2025 source data). `mistral_2025_03`, whole lattice: Hs 6.94 m (40.0N 5.0E, 29 Mar 21:00), wind 48.8 kn (42.5N 3.5E, 29 Mar 13:00), gusts 71.7 kn (42.5N 3.5E, 29 Mar 14:00); Gulf of Lion box (`LION`): Hs 5.62 m (42.0N 4.0E, 29 Mar 21:00), wind 48.8 kn and gusts 71.7 kn (same point and times). `jul_2025`, whole lattice: Hs 3.26 m (37.0N 2.5E, 25 Jul 06:00), wind 29.5 kn (42.5N 6.0E, 26 Jul 22:00), gusts 41.2 kn (39.0N 8.5E, 25 Jul 11:00); `LION`: Hs 3.08 m (42.0N 6.0E, 26 Jul 18:00), wind 29.5 kn, gusts 40.2 kn (43.0N 5.5E, 27 Jul 01:00). July LION Hs is 55 % of the Mistral value.
- **Q3 weather is per leg** (2026-11-27 review). `Scenario-[:CONDITIONS]->WeatherZone` stays the whole-cruise overview (0-168 h); Q3 reads `Leg-[:EXPOSURE {scenario_id}]->WeatherZone`, the zone's worst weather during the leg window [departure, arrival] in hours from T0 (the last leg's arrival is not published: departure + 24 h). Under `mistral_2025_03`, leg 6 (Livorno-Marseille, 144-168 h) meets LION at Hs 1.50 m, wind 20.4 kn, `vert`; the whole-cruise LION maximum (5.62 m, `rouge`) comes from the 29 Mar peak, which only leg 1 (0-13 h) meets.
- **Edge points were a mask artefact, now fixed.** The first fetch showed 45 of 459 lattice points (9.8 %) without any Marine value: the southern row (35.0N, in Algeria), the lon -0.5 column (Spain) and the lon 16.5 column (Calabria). They were land. The land mask was clipped exactly to the bbox, so points on that border were not `contains`-ed and counted as sea. The mask is now clipped with a 1° margin, the lattice has 414 points, and `jul_2025` and `mistral_2025_03` were rebuilt from the cached raw batches (`make weather` with `--from-cache`, no new request; `retrieved_at` kept, `rebuilt_at` added). The 45 points that returned only NaN are listed in each manifest (`dropped_points`, 45 per scenario); `calm` uses the same 414 points. NaN fraction is 0 for every variable in every scenario. The only maximum that moved: `jul_2025` whole-lattice gust 41.2 kn (39.0N 8.5E, 25 Jul 11:00) instead of 41.6 kn at the land point 35.0N 6.0E.

## 2026-11-27 — Italian marine protected areas, 2 nm (P3)

- `seed/geo/it_mpa_osm.geojson` (1.2 MB, no simplification, ODbL, © OpenStreetMap contributors) holds the raw, unbuffered MPA polygons; `IT_MPA` is their 2 nm buffer minus land. One Overpass query returned 31 relations; **26 features are kept**. Four are not state marine protected areas and are excluded by `build_mpa` (`non_state_reason`, 2026-11-27 review): the WWF "Oasi blu" reserves of Gianola, Villa Tiberio and Monte Orlando (`protection_title` "Oasi marina") and the FAI "Area naturale Baia di Ieranto" (`operator` FAI - Fondo per l'Ambiente Italiano). The three Oasi blu no longer lie in `IT_MPA`; Baia di Ieranto still does, entirely, through the 2 nm buffer of Punta Campanella. One more relation, a second "Capo Gallo - Isola delle Femmine Zona B", has no closed ring and is skipped (30 kept before the exclusions). Raw answer cached in `data/cache/raw/it_mpa_overpass.json`; `python -m cruise.data.build_geo --mpa --from-cache` rebuilds the file byte for byte.
- **Reference sites present (6 of 8):** Arcipelago Toscano (national park), Regno di Nettuno, Punta Campanella, Gaiola (Parco Sommerso), Capo Gallo - Isola delle Femmine (zones A, B, C), Isole Egadi. **Absent from the OSM answer:** Secche della Meloria and Ustica. They are not in the file, so `IT_MPA` does not cover them; their absence is a data gap, not a legal statement.
- Coastal (land) protected areas that the decree may also cover are not included: only the marine relations matched by the query.
- **Port access links are exempt, ports are not transit hubs** (2026-11-27 review): a route uses access links only at its two end ports (`route_geometry`, `reachable_without`), and with `avoid` every `lane` intersecting the zone is dropped while those two ports' access links stay (a modelling of the decree's art. 1 c. 1: the maritime authority may set other limits for port entry and exit). Under this rule every pair of the six itinerary ports stays connected around `IT_MPA` (`reachable_without(...) == []`, test `test_itinerary_ports_stay_reachable`). No E0 pair's shortest path transits a port, so E0 is unchanged.
- **Published legs are routed around `IT_MPA`** (`route_geometry(..., avoid=IT_MPA)` in the seed and the map). The unconstrained shortest paths cross it on LGO-PMO (20.9 nm inside), PMO-NAP (5.3 nm) and NAP-LIV (19.1 nm), which would have made Q3 report the published itinerary as breaking the decree. Constrained legs, sea graph / Pub. 151: **MRS-BCN 0.995, BCN-LGO 0.994, LGO-PMO 1.071, PMO-NAP 1.018, NAP-LIV 1.074, LIV-MRS 1.052** (all inside ±8 %; LGO-PMO +6.7 nm and NAP-LIV +11.1 nm longer than unconstrained, PMO-NAP +0.2 nm). None of the six legs, access links included, has any length inside `IT_MPA`.

## 2026-11-28 — M1 weather routes (P4, E0 and E3 preview)

Measured with `make route SCENARIO=<id>` (hybrid scrubber, H_max = `h_safe_m` = 5 m, W_max = `w_safe_kn` = 45 kn, 2026 ETS factors from Q2, `max_passes` 3). Speeds are the published schedule's implied speeds, LIV-MRS the assumed mean of the other five (14.05 kn, flagged). `mistral_2025_03` and `jul_2025` are **rejeux** (replays of 2025 fields on the 2026 timeline), not weather of the 2026 cruise. Costs below are the CSV values rounded; totals are sums of the rounded legs.

M1 is a **fixed point of static-weight Moore-Dijkstra passes** (each pass prices and prunes the arcs at passage hours estimated before it), not a time-dependent optimum: *pas d'optimum global garanti* (spec §3). Its routes are the cheapest under weights frozen at those hours.

- **Length vs Pub. 151 (E0 on the routed legs).** `calm` (shortest route, nothing to avoid): MRS-BCN 188.1 nm (1.00), BCN-LGO 484.3 (0.99), LGO-PMO 201.3 (1.07), PMO-NAP 173.0 (1.02), NAP-LIV 286.7 (1.07), LIV-MRS 248.4 (1.05). Ratios sit within 1.00-1.07. Each `calm` length equals the seed leg routed around `IT_MPA` (`route_geometry(..., avoid=IT_MPA)`: 188.1, 484.3, 201.3, 173.0, 286.7, 248.4 nm). The 2026-11-27 sea graph entry (1.035 on LGO-PMO, 1.017 PMO-NAP, 1.032 NAP-LIV) is the unconstrained graph distance (194.6, 172.8 and 275.6 nm); the no-go zone adds 6.7 nm on LGO-PMO, 0.2 on PMO-NAP and 11.1 on NAP-LIV. Weather moves the length by at most 0.2 nm in the default runs (`jul_2025`: LGO-PMO 201.4, LIV-MRS 248.5; Mistral rejeu: MRS-BCN 188.3, LGO-PMO 201.4, PMO-NAP 173.1; every other leg rounds to its `calm` length).
- **`calm`:** Hs and wind max 0, 0 exposure hours, 1 pass, converged, `nm sans météo` 0 on every leg. Fuel about 212.1 t, cost about EUR 207,227.
- **Arrivals at the published speed.** In `calm`, M1 arrives about 1 h after the published time on LGO-PMO (87.0 h against 86.0) and NAP-LIV (135.2 h against 134.0). v̄ is Pub. 151 nm divided by the published sailing time, while these two routed legs are about 7 % longer than Pub. 151 (1.07). The other three legs with a published arrival arrive within 0.25 h of it. P5 (M2) will re-time the legs.
- **`jul_2025` (rejeu):** Hs max per leg 0.88, 1.22, 0.62, 0.40, 0.92, 1.96 m; wind max 19.8, 15.5, 14.1, 10.6, 16.6, 26.3 kn; 0 hours above H_comf (2.5 m); passes 1, 2, 2, 2, 2, 2, all converged. Fuel about 215.2 t, cost about EUR 210,200 (+1.4 % vs `calm`: the Hs term of rho_u, kappa = 0.02 per m2, assumed).
- **`mistral_2025_03` (rejeu), default limits:** Hs max 4.28, 3.98, 2.80, 1.02, 0.26, 0.98 m; wind max 36.6, 31.1, 24.1, 9.0, 9.8, 12.4 kn; hours above H_comf 9.43, 30.23, 5.63, 0, 0, 0; 2 passes on every leg, all converged; `nm sans météo` 0. Fuel about 229.8 t, cost about EUR 223,838 (+8.0 % vs `calm`, +EUR 16,611). **No default route detours:** lengths are within 0.2 nm of `calm` (188.3 vs 188.1 on MRS-BCN, 201.4 vs 201.3 on LGO-PMO, 173.1 vs 173.0 on PMO-NAP; BCN-LGO, NAP-LIV and LIV-MRS round to the `calm` length), because no arc exceeds 5 m or 45 kn on the shortest track, so H_safe prunes nothing. The `calm` MRS-BCN route itself (188.1 nm), read under the Mistral rejeu at its realised hours, meets Hs 4.28 m and wind 36.6 kn, the same maxima as the M1 route (2026-11-28 check with `arc_weather`). The planning probe's 4.1 m on that track came from its sampling, the nearest lattice point to the vertices of the track polyline, not from a different route. The 6.9 m peak is at 40.0N 5.0E at hour 9, off the track.
- **No leg failed to converge** in any of the three default runs (`converged` True everywhere, at most 2 passes of 3), and every leg is within the limits at its realised hours: `Limites respectées` is True on every leg of the Mistral rerun, and the maxima above stay under 5 m and 45 kn in all three runs.
- **`open_loop` variant** (`--egcs open_loop`): an arc that touches `FR_3NM` is priced entirely at MGO (whole-arc rule on 0.2° arcs), so the nm priced at MGO include the parts of those arcs outside the 3 nm band.
- **E3 preview, epsilon-3 cap on the Mistral rejeu** (`--h-max`; the same run also checks the NoRoute path):
  - `--h-max 3.5`: **NoRoute** on leg 1, message "no route MRS -> BCN in scenario mistral_2025_03 with Hs <= 3.5 m and wind <= 45.0 kn (pass 1)". The CLI prints the run header, then `Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : ...`, and exits with status 1. No output file is written.
  - Extra probes: `--h-max 4.2` detours leg 1 to 197.3 nm (1.04 of Pub. 151, +9.0 nm), Hs max 4.14 m, wind max 41.0 kn, arrival 13.57 h against 13.0 published (the speed is held at 14.54 kn, so the detour arrives about 0.6 h late), 10.05 hours above H_comf; the other legs are unchanged. `--h-max 4.0` and `3.8` give NoRoute on MRS-BCN (pass 2 and pass 1).
  - **NoRoute is not a proof of infeasibility.** It means that M1 found no route with the arcs pruned at its estimated passage hours of pass p. Pass 1 estimates them from the great circle, the earliest possible hours, and later passes from the previous pass's tree, so an arc over the cap at its estimated hour is pruned even when a longer detour would reach it later, under the cap. An independent time-expanded (node, hour) check, run outside the repo during the final P4 review with the same arcs, departure and speed, found later-arriving detours at caps of 3.0 to 4.0 m. Exact time-expanded routing, or an infeasibility check for NoRoute, is a P4 follow-up planned with P7 (`docs/superpowers/plans/2026-11-28-p4-followups.md`).
- The CLI prints a run header before the table: the scenario and its kind (*rejeu des champs du* <date>, or *scénario synthétique*), H_max and W_max, the scrubber mode, and the Q8 zones applied (no-go and open-loop-ban ids), with a warning to run `make seed` when Q8 gives no no-go zone. After the table, it prints one line per leg that did not converge or is not within the limits at its realised hours.
- Each run writes `outputs/m1_<scenario>[_hmax<value>][_<egcs>].csv` (`_<egcs>` when `--egcs` is not the config default; git-ignored, full precision) and, with `--map-hour`, an HTML Hs map with the published legs (black) and the M1 routes (dashed orange).

## 2026-11-29 — M2-PL schedules (P5, E0 and E1 preview)

Measured with `make schedule SCENARIO=<id>` on the committed code of the P5 fix wave (hybrid scrubber unless stated, H_max = `h_safe_m` = 5 m, W_max = `w_safe_kn` = 45 kn, 2026 ETS factors from Q2 and Q9, `max_passes` 3 for M1, `schedule.refine_tangents: true`). Values are copied from the run output; a value marked *derived* is computed from printed values, and the operation is given. "Published" is the published hours costed on the routes of pass 1; "M2" is the LP schedule of the last pass, costed on the exact fuel curve.

**What the two columns are.** The published cost is evaluated at the published hours: each leg sails its pass-1 route length (`nm publié`) over the published sailing time, so "Vitesse publiée" = `nm publié` / (published arrival − published departure). Only the pass-1 routes themselves were computed by M1 at P4's v̄ (Pub. 151 nm over the published sailing time). The M2 columns use the last-pass routes (`nm M2`), routed by M1 at the M2 hours.

**Assumptions the results rest on (not measurements):**
- [NV] the final arrival at MRS is not published; T_end = 160.80 h is the P4 assumption (LIV departure 144 h + Pub. 151 236 nm at the mean published speed), printed in the header. A_m = T_end is an equality, so published and M2 compare at equal cruise length.
- [H] windows are the published hours ± 1 h (spec §8 "horaires publiés ± 1 h").
- [H] minimum stay = published stay (BCN 10, LGO 10, PMO 9, NAP 10, LIV 10 h).
- [H] v_min 10 kn; v_max 21.8 kn, the ship's service speed, on every leg.
- [H] no shore power (`courant de quai : aucun`).
- [H] w_i = 0: w_i is the value of an hour ashore (spec §4, objective f₂, and §15.9), not a weather term. With w = 0 the LP gains nothing from a longer stay.
- [C] weather enters the LP through f_k: F_k = Σ_u SFOC·k·ρ_u·d_u over the M1 route arcs, with each arc's Hs read at its realised hour, so the schedule prices Hs through ρ_u as M1 does. Missing Hs counts as ρ = 1.
- [C] each leg's €/t and tCO₂/t are arc averages (propulsion weighted by propulsion fuel, hotel at sea by nm); under hybrid both are HSFO, under `open_loop` the arcs touching FR_3NM count at MGO.
- [C] the tangents: J = 12 geometric points on [d_k/v_max, d_k/v_min], then one tangent added at each leg's optimal sailing time and the LP re-solved until no sailing time moves by 1e-6 h (cap 30 re-solves). The header prints the solve count. The finite-difference re-solves (±δ, δ = 0.001 h) keep the tangents of the base solve.

- **E0, fuel plausibility (calm burn, 12 MW hotel).** 24·`fuel_t_per_h` = 116.32 t/day at 15 kn (23.08 MW) and 231.90 t/day at 21.8 kn (46.01 MW), against the order of magnitude of spec §2.2 (≈ 116 and ≈ 232 t/day). Measured with `cruise.models.economics.fuel_t_per_h` in the dev container and the seed parameters (SFOC 0.21 t/MWh, k 0.003283 MW/kn³, n 3). Plausible, not validated against the ship.
- **Totals, published → M2** (fuel and CO₂ in t, costs in EUR, change in %):

| Scenario | Fuel t | CO₂ t | Fuel € | ETS € | Total € | Total change |
|---|---|---|---|---|---|---|
| `calm` | 632.49 → 627.09 (−0.85) | 1969.56 → 1952.76 (−0.85) | 472,894.59 → 468,860.45 (−0.85) | 140,246.65 → 138,668.98 (−1.12) | 613,141.24 → 607,529.43 | −5,611.81 (−0.92) |
| `jul_2025` | 635.78 → 630.54 (−0.82) | 1979.82 → 1963.51 (−0.82) | 475,358.80 → 471,441.63 (−0.82) | 140,978.64 → 139,435.19 (−1.09) | 616,337.44 → 610,876.83 | −5,460.62 (−0.89) |
| `mistral_2025_03` | 650.64 → 645.32 (−0.82) | 2026.09 → 2009.53 (−0.82) | 486,466.16 → 482,491.98 (−0.82) | 143,659.47 → 142,034.18 (−1.13) | 630,125.62 → 624,526.16 | −5,599.46 (−0.89) |
| `mistral_2025_03 --h-max 4.2` | 655.04 → 647.19 (−1.20) | 2039.80 → 2015.35 (−1.20) | 489,758.69 → 483,889.06 (−1.20) | 144,893.64 → 142,557.87 (−1.61) | 634,652.33 → 626,446.92 | −8,205.41 (−1.29) |
| `calm --egcs open_loop` | 633.58 → 628.31 (−0.83) | 1976.34 → 1959.93 (−0.83) | 497,396.27 → 493,497.50 (−0.78) | 140,856.79 → 139,314.45 (−1.09) | 638,253.06 → 632,811.95 | −5,441.11 (−0.85) |

- **Hours ashore.** 49.00 h in every run, published and M2: every M2 stay equals its minimum (`Durée M2` = `Durée publiée`). The windows would let M2 lengthen any stay by up to 2 h; it does not, and every stay row of the value table prices one more compulsory hour as a cost (`calm`: 3098.43 to 5380.45 EUR/h).
- **Fixed point, solves and LP gap.** `calm`, `jul_2025`, `mistral_2025_03` and `open_loop`: 2 passes; `--h-max 4.2`: 3 passes. All converged, header "écart max 0.00 h". The shift now also counts each route's ETA against M2's arrival, so "convergé" means M1 sailed M2's hours. Refinement solves: `calm` 12, `jul_2025` 13, `mistral_2025_03` 13, `--h-max 4.2` 13, `open_loop` 14. Signed LP gap (exact − LP) / exact: 0.00 % in all five; the per-leg "Écart tangentes" column prints 0.0 on every leg. No run printed a warning line.
- **J = 12 alone vs refined.** The J = 12 values are those printed by commit 079cee2 (the P5 runs before this fix wave), the refined ones are the runs above. `calm`: M2 total 607,559.44 → 607,529.43 EUR; LP gap 0.04 % → 0.00 %; value of one more cruise hour 2483.29 → 2790.05 EUR/h; one more compulsory hour at BCN 3217.72 → 3098.43, LGO 3189.86 → 3180.39, PMO 4102.21 → 3886.65, NAP 4102.21 → 3886.65, LIV 5073.69 → 5380.45 EUR/h. At J = 12 the PMO arrival and departure (85.00 h, 94.00 h) sat on their earliest bounds and the LIV arrival and departure (135.00 h, 145.00 h) on their latest; refined, PMO arrives at 85.14 h and LIV at 134.88 h, both inside their windows, and their rows leave the value table. Cruise-hour value in the other runs, J = 12 → refined: `jul_2025` 2643.07 → 2890.62, `mistral_2025_03` 2519.42 → 2811.49, `--h-max 4.2` 2519.42 → 2811.49 (that run also changed fixed point, 2 → 3 passes), `open_loop` 2624.69 → 2937.24 EUR/h. The exact cost of the schedule moved by −30.01 EUR in `calm` (derived: 607,529.43 − 607,559.44); the largest relative change among the hour values is the cruise hour, +12.4 % (derived: 2790.05 / 2483.29 − 1).
- **Speeds per leg, `calm`** (published → M2, kn): MRS-BCN 14.47 → 13.43, BCN-LGO 12.42 → 13.09, LGO-PMO 14.38 → 14.24, PMO-NAP 13.84 → 14.00, NAP-LIV 17.38 → 15.60, LIV-MRS 14.78 → 15.60.
  - Binding windows in `calm` (the value table lists them): arrival at BCN (14.00 h) and departure from BCN (24.00 h) at the latest bound; arrival and departure at LGO (61.00 h, 71.00 h) and NAP (106.50 h, 116.50 h) at the earliest bound. PMO (85.14 h / 94.14 h) and LIV (134.88 h / 144.88 h) are inside their windows; the LIV departure is not at its latest bound.
  - `jul_2025` M2 speeds 13.43, 13.09, 14.23, 14.01, 15.66, 15.53 kn; PMO 85.15 h / 94.15 h and LIV 134.81 h / 144.81 h inside their windows. `mistral_2025_03` M2 speeds 13.45, 13.09, 14.06, 14.22, 15.62, 15.58 kn (published 14.48, 12.42, 14.39, 13.84, 17.38, 14.79); PMO 85.33 h / 94.33 h, LIV 134.86 h / 144.86 h.
- **KKT note [C].** With the hotel term, c_k·[(n−1)·k·ρ̄_k·vⁿ − P_h] = λ′ under hybrid between two legs joined by a call whose hours are free, so the cheaper-carbon leg sails faster only above ≈ 12.2 kn. In `calm`, PMO's hours are inside its window and its stay is at the minimum, so LGO-PMO (50 % ETS) and PMO-NAP (100 % ETS) share λ′: LGO-PMO sails at 14.24 kn, PMO-NAP at 14.00 kn, the cheaper-carbon leg faster. `jul_2025` gives the same order (14.23 against 14.01 kn). In `mistral_2025_03` the order is reversed (14.06 against 14.22 kn); there ρ̄_k differs between the two legs, so that run does not isolate the carbon cost. Nothing more is claimed from these runs.
- **Value of an hour, `calm`** (EUR/h; the stay rows and the cruise hour, then each binding window row, with the HiGHS dual and both one-sided finite differences; the CLI prints a one-line legend under the table: for a stay +δ / −δ is the minimum stay + δ / − δ, for the cruise hour T_end + δ / − δ, for a window or speed row its bound relaxed / tightened by δ = 0.001 h, and NaN marks an infeasible tightened re-solve):

| Row | Dual | +δ | −δ |
|---|---|---|---|
| Extra mandatory hour at BCN (cost) | 3098.43 | 3435.55 | 3098.43 |
| Extra mandatory hour at LGO (cost) | 3180.39 | 3180.46 | 2392.18 |
| Extra mandatory hour at PMO (cost) | 3886.65 | 3886.71 | 3886.65 |
| Extra mandatory hour at NAP (cost) | 3886.65 | 5380.53 | 3886.65 |
| Extra mandatory hour at LIV (cost) | 5380.45 | 5380.53 | 5380.04 |
| Extra cruise hour (gain) | 2790.05 | 2789.64 | 2790.14 |
| Arrival at the earliest, LGO | 788.21 | 0.00 | 788.28 |
| Arrival at the earliest, NAP | 0.00 | 0.00 | 1493.89 |
| Arrival at the latest, BCN | 337.12 | 0.00 | 337.12 |
| Departure at the earliest, LGO | 0.00 | 0.00 | 788.28 |
| Departure at the earliest, NAP | 1493.80 | 0.00 | 1493.89 |
| Departure at the latest, BCN | 0.00 | 0.00 | 337.12 |

  - Kinks (the two one-sided slopes differ by more than 1 EUR/h): the stay rows at BCN (dual = −δ 3098.43, +δ 3435.55), LGO (+δ 3180.46, −δ 2392.18) and NAP (−δ 3886.65, +δ 5380.53). At PMO, LIV and the cruise hour the dual and both slopes agree within 0.5 EUR/h (derived from the table: LIV 5380.04–5380.53 around 5380.45; cruise hour 2789.64–2790.14 around 2790.05).
  - Window rows: the arrival and departure rows of one call share their −δ value (LGO 788.28, NAP 1493.89, BCN 337.12), and the dual sits on one row of the pair (LGO arrival 788.21, NAP departure 1493.80, BCN arrival 337.12; the other row 0.00). At this vertex the dual of one window row alone is solver-dependent, so it is not quoted as "this window is worth X EUR/h"; the −δ column carries the information. Every +δ is 0.00: relaxing one bound of a pair alone saves nothing.
- **4.2 m detour (`mistral_2025_03 --h-max 4.2` vs the default run).** The M2 hours are identical (arrivals 14.00, 61.00, 85.33, 106.50, 134.86, 160.80 h). Only leg 1 differs: `nm publié` 197.3 against 188.3 (published speed 15.17 against 14.48 kn, so 197.3 nm over the 13 h published sailing time), `nm M2` 192.8 against 188.3, M2 speed 13.77 against 13.45 kn, M2 fuel 65.44 against 63.57 t, M2 cost 67,270.57 against 65,349.80 EUR. Every other leg row is identical in the two runs.
  - Totals: M2 624,526.16 → 626,446.92 EUR (+1,920.76, derived); published 630,125.62 → 634,652.33 EUR (+4,526.71, derived). So the cap costs +4,526.71 EUR on the published hours with leg 1's pass-1 route (197.3 nm) and +1,920.76 EUR at the M2 hours with its last-pass route (192.8 nm).
  - Attribution: the −8,205.41 EUR change of this run is the default run's −5,599.46 EUR plus −2,605.95 EUR (derived: 1,920.76 − 4,526.71). That −2,605.95 EUR is the difference between leg 1's two routes, which M1 found at the published hours and at the M2 hours of the fixed point; it is not a re-timing saving on one route.
  - "Arrival at the latest, BCN" prices at 865.55 EUR/h (−δ 865.55) against 591.15 in the default run.
  - The 197.3 nm pass-1 route matches the P4 M1 probe at the same cap (published departure, speed 14.54 kn).
- **`open_loop` berth cost at BCN (`calm`).** BCN bans the open loop (`Boucle ouverte interdite` True), so the stay burns the compliant fuel: BCN berth cost 42,397.59 EUR against 25,903.99 EUR in the hybrid run (+16,493.60 EUR, derived, for the same 25.20 t). The other stays are unchanged. The BCN stay row prices at 4747.79 EUR/h against 3098.43 in the hybrid run. M2 total 632,811.95 EUR against 607,529.43 (hybrid); published 638,253.06 against 613,141.24. Leg 6 measures 250.8 nm in this run against 248.4 in the hybrid run.
- **NoRoute exit (`mistral_2025_03 --h-max 3.5`).** The CLI prints the three M1 header lines (scenario, limits `Hs ≤ 3.5 m`, Q8 zones), then `Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : passe 1 : no route MRS -> BCN in scenario mistral_2025_03 with Hs <= 3.5 m and wind <= 45.0 kn (pass 1)`, and exits with status 1 (`make` reports `Error 1`). "passe 1" is the M1 ↔ M2 fixed-point pass, "(pass 1)" M1's own pass. No output file is written.
- Each run writes `outputs/m2_<scenario>[_hmax<value>][_<egcs>]_{legs,calls,totals,duals}.csv` (git-ignored, full precision). The CLI prints the M1 header lines before planning, then the M2 assumption lines, the four tables, the legend under the value of an hour, and the warnings.

## 2026-12-16 — Pareto fronts and saved runs (P6)

Measured on 2026-12-16 with the code of commit 02fbb1c, after `make seed`: `make pareto SCENARIO=calm ARGS="--comfort --save"`, `make pareto SCENARIO=mistral_2025_03 ARGS="--comfort --save"`, `make compare ARGS="--list"` and `make compare ARGS="MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm MSC-MERAVIGLIA-2026-07-20:optimised:m2_mistral_2025_03"`, plus `make schedule SCENARIO=calm` and `make schedule SCENARIO=mistral_2025_03` the same day for the base totals. Hybrid scrubber, H_max = `h_safe_m` = 5 m, W_max = `w_safe_kn` = 45 kn, `pareto.points` 11, M2 settings as in the P5 entry. Values are copied from the run output; a value marked *derived* is computed from printed values, and the operation is given.

**Assumptions the results rest on (not measurements):**
- [C] D2: the ε front keeps the base plan's routes and re-times them to each point (each arc's weather re-read at its new hour); it does not re-route. A point whose re-timed route broke H_safe or W_safe would show `Dans les limites` False, and only a full re-plan could find it a detour.
- [H] the comfort grid `pareto.comfort_h_max_m` = 5.0, 4.5, 4.0, 3.5 m is an assumed company policy, as is H_safe = 5 m.
- [H] D1: f₂ is the total hours ashore Σ (D_i − A_i), every call weighted 1.

- **Base = `make schedule`.** The first row of each front equals the M2 total of `make schedule` run the same day: `calm` 607,529.43 EUR in both, `mistral_2025_03` 624,526.16 EUR in both.
- **ε front** (`Front ε`, 11 points; cost = exact total cost in EUR, slope = HiGHS dual of the ε row in EUR per extra hour ashore; `Heures à terre` equals ε on every row):

| ε (h) | `calm` cost | `calm` slope | `mistral_2025_03` cost | `mistral_2025_03` slope |
|---|---|---|---|---|
| 49.0 | 607,529.43 | 3180.39 | 624,526.16 | 2857.48 |
| 50.0 | 610,914.12 | 3555.35 | 628,173.26 | 3893.18 |
| 51.0 | 614,621.60 | 3864.79 | 632,309.80 | 4336.30 |
| 52.0 | 618,660.86 | 4290.92 | 636,985.90 | 5170.32 |
| 53.0 | 623,411.73 | 5050.15 | 642,344.83 | 5502.51 |
| 54.0 | 628,666.53 | 5430.18 | 647,986.73 | 5795.37 |
| 55.0 | 634,261.68 | 5791.70 | 653,944.67 | 6124.65 |
| 56.0 | 640,273.19 | 6273.88 | 660,246.09 | 6496.26 |
| 57.0 | 647,085.02 | 7434.79 | 667,118.44 | 7440.17 |
| 58.0 | 655,254.77 | 8968.61 | 675,294.11 | 8975.10 |
| 59.0 | 665,172.50 | 10955.10 | 685,219.01 | 10963.02 |

  - Range: ε from 49.0 to 59.0 h in both scenarios. The ten extra hours (derived: 59.0 − 49.0) match 2 h of window slack (± 1 h) on each of the five stays (derived: 5 × 2 h).
  - Ends: `calm` 607,529.43 → 665,172.50 EUR (`Écart au moins cher` +57,643.06), slope 3180.39 → 10955.10 EUR/h; `mistral_2025_03` 624,526.16 → 685,219.01 EUR (+60,692.85), slope 2857.48 → 10963.02 EUR/h.
  - Monotone: the cost and the dual slope increase at every step in both fronts. The cost steps between consecutive points increase too (derived: consecutive differences of `Écart au moins cher`; `calm` 3,384.69, 3,707.48, 4,039.26, 4,750.87, 5,254.80, 5,595.15, 6,011.50, 6,811.83, 8,169.76, 9,917.72 EUR; `mistral_2025_03` 3,647.10, 4,136.54, 4,676.10, 5,358.93, 5,641.90, 5,957.94, 6,301.42, 6,872.35, 8,175.67, 9,924.90 EUR), so both measured fronts are convex on this 1 h grid. That convexity is measured, not implied: LP theory only makes the dual slopes non-decreasing, and the cost column is the exact fuel-curve cost of each point's schedule, not the LP objective.
  - One-sided slopes at the ends. At ε = 49.0 h, `calm` +δ 3180.46, −δ 0.00; `mistral_2025_03` +δ 3413.63, −δ 0.00. There every stay is at its minimum and the ε row binds with them, so the dual is not unique: it is one value in [−δ, +δ]. +δ is a finite difference over δ = 0.001 h, the marginal cost (EUR/h) of extra time ashore just above 49 h, not the cost of a whole hour: the first full hour costs 3,384.69 EUR on `calm` and 3,647.10 EUR on `mistral_2025_03` (`Écart au moins cher` at 50.0 h). That +δ equals the smallest +δ of the five stay rows printed by `make schedule` the same day (derived: `calm` LGO 3180.46 against BCN 3435.55, PMO 3886.71, NAP 5380.53, LIV 5380.53; `mistral_2025_03` LGO 3413.63 against BCN 4154.89, PMO 4119.89, NAP 5402.04, LIV 5402.04), consistent with the first extra minutes going to the LGO stay. At ε = 59.0 h, +δ is NaN (no schedule gives more hours ashore) and −δ equals the dual (10955.10 and 10963.02).
- **Limits on the ε front [C].** All 22 points are within the limits (`Dans les limites` True on every row). Re-timed Hs max: 0.0 m on every `calm` point, 4.28 m on every `mistral_2025_03` point (limit 5 m), so no point would have needed a re-route at H_safe.
- **Comfort front** (`Front confort`, the full fixed point at each H_max [H]):

| H_max allowed (m) | `calm` | `mistral_2025_03` |
|---|---|---|
| 5.0 | Hs met 0.0 m, 0.0 h above H_comf, 607,529.43 EUR, converged, `ok` | Hs met 4.28 m, 45.49 h above H_comf, 624,526.16 EUR, converged, `ok` |
| 4.5 | same as 5.0 | same as 5.0 |
| 4.0 | same as 5.0 | no plan |
| 3.5 | same as 5.0 | no plan |

  - `mistral_2025_03` at 4.0 m, status `aucune route M1 : passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN dans le scénario mistral_2025_03 avec Hs ≤ 4.0 m et vent ≤ 45.0 kn (passe M1 2)`; at 3.5 m the same text with `Hs ≤ 3.5 m` and `(passe M1 1)`. The other columns are NaN and `Convergé` False. A NoRoute is not a proof of infeasibility (P4 entry).
  - On `calm` (no waves) every H_max leaves the plan unchanged and the front is flat. On the Mistral rejeu, 4.5 m also leaves the plan unchanged (same cost, 624,526.16 EUR, and Hs met 4.28 m as at 5.0 m), and the next grid value, 4.0 m, has no M1 route. The grid has no value between 4.0 and 4.5 m, so this front shows no H_max at which M1 detours instead of failing (the P5 entry measured one, `--h-max 4.2`).
- **Saved runs.** `--save` printed one `Run enregistré dans le graphe : …` line per run: 11 `pareto` runs per scenario (`…:pareto:m2_<scenario>:eps49.00` to `eps59.00`) and one `optimised` run per comfort value with a plan (`calm`: `m2_calm`, `m2_calm_hmax4.5`, `m2_calm_hmax4`, `m2_calm_hmax3.5`; `mistral_2025_03`: `m2_mistral_2025_03`, `m2_mistral_2025_03_hmax4.5`). `make compare ARGS="--list"` listed all 28 runs. A second `make seed` right after reported 29 `Route` nodes (the published route and the 28 runs), and `--list` still listed the 28 runs.
- **`calm` (A) vs `mistral_2025_03` (B), from `make compare`.** Parameters: only `scenario_id` differs. Totals:

| Total | A | B | B − A | % |
|---|---|---|---|---|
| Distance (nm) | 1581.76 | 1582.17 | 0.41 | 0.03 |
| Fuel (t) | 627.09 | 645.32 | 18.23 | 2.91 |
| CO₂ (t) | 1952.76 | 2009.53 | 56.77 | 2.91 |
| Fuel cost (EUR) | 468,860.45 | 482,491.98 | 13,631.53 | 2.91 |
| ETS cost (EUR) | 138,668.98 | 142,034.18 | 3,365.20 | 2.43 |
| Total cost (EUR) | 607,529.43 | 624,526.16 | 16,996.73 | 2.80 |
| Hours ashore | 49.00 | 49.00 | 0.00 | 0.00 |
| Hours above H_comf | 0.00 | 45.49 | 45.49 | NaN |
| Hs max (m) | 0.00 | 4.28 | 4.28 | NaN |

  - The LP gap row prints 0.00 for both runs with a change of −30.13 %: the relative change of two gaps that both round to 0.00, numerical noise rather than a difference between the runs.
  - Legs: the M2 speeds differ by at most 0.22 kn (PMO-NAP 14.00 → 14.22 kn; LGO-PMO 14.24 → 14.06 kn).
- Each run writes `outputs/pareto_<scenario>[_hmax<value>][_<egcs>]_front.csv`, and `_comfort.csv` with `--comfort` (git-ignored, full precision). The CLI prints the M1 header lines, the M2 assumption lines of the base plan, then each front under its title.

## 2026-12-16 — Hand simplex vs HiGHS (P5b)

Measured on 2026-12-16 with the code of commit 82435fe plus the `make simplex` CLI of this phase: `make simplex SCENARIO=calm` and `make simplex SCENARIO=mistral_2025_03` (Neo4j already seeded). Hybrid scrubber, H_max = `h_safe_m` = 5 m, M2 settings as in the P5 entry. The hand simplex is the two-phase tableau with Bland's rule; HiGHS stays the solver of the pipeline. Values are copied from the run output; times are one run each under Docker, not benchmarks.

| Programme | Sens | z HiGHS | z maison | Écart | Pivots I / II | HiGHS (ms) | maison (ms) | Statut |
|---|---|---|---|---|---|---|---|---|
| Série 1, Q10 | max | 90.00 | 90.00 | 1.42e-14 | 0 / 2 | 1.2 | 0.3 | optimum |
| Série 1, Q11 | max | 24.00 | 24.00 | 0.00e+00 | 0 / 2 | 1.1 | 0.2 | optimum |
| Série 1, Q21 (Beale 1955) | max | 0.05 | 0.05 | 3.47e-17 | 0 / 6 | 1.2 | 0.3 | optimum |
| M2 calm (EUR) | min | 607529.43 | 607529.43 | 8.31e-05 | 204 / 27 | 1.8 | 20.4 | optimum |
| M2 mistral_2025_03 (EUR) | min | 624526.16 | 624526.16 | 5.07e-05 | 207 / 27 | 1.9 | 20.2 | optimum |

The Q10, Q11 and Q21 rows are from the `calm` run. The `mistral_2025_03` run printed the same z, gaps and pivots for them, and times that differ by at most 0.1 ms.

- **M2 LP, both scenarios.** The hand simplex reaches HiGHS's optimum to 8.31e-05 EUR (`calm`, on 607,529.43 EUR) and 5.07e-05 EUR (`mistral_2025_03`, on 624,526.16 EUR), that is 1.4e-10 and 8.1e-11 of z (*derived*: gap ÷ z), well under 1e-6; it takes 20.4 and 20.2 ms against 1.8 and 1.9 ms for HiGHS, so the time stays under 2 s as expected. Strong duality read in the final tableau (b·y against z): gap 1.71e-07 EUR (`calm`) and 1.76e-07 EUR (`mistral_2025_03`). The two scenarios differ in 3 more Phase I pivots on the Mistral rejeu (207 against 204).
- **Série 1 values.** Q10 gives z = 90 and Q11 z = 24, the Série's z* (course values). The duals y = (1, 2) (Q10) and y = (3/2, 7/2) (Q11) are **[C]**: solved from each exercise's two binding constraints (w* = z*), the Série giving only z* = 90 and z* = 24; they are pinned by `tests/unit/test_simplex.py` on the hand simplex's marginals, not printed by `make simplex`. The hand simplex's marginals follow SciPy's convention, ∂fun/∂b of the min form, so they are the negatives of these max-problem duals.
- **Q21 cycle.** With the largest-coefficient rule the hand simplex detects `le simplexe cycle : la base du pivot 0 revient au pivot 6`: a cycle of 6 pivots, as expected. With Bland's rule it ends in 6 pivots (Phase II) at z = 0.05, the same as HiGHS.
- **What the check confirms on the cruise LP.** The optimal value and strong duality, not the per-row duals: the LP is dual-degenerate, so several optimal dual vectors exist and the hand simplex ends at a different one than HiGHS (the P5 entry already notes that the dual of one window row alone is solver-dependent). Measured by a throwaway Docker command (not committed; 155 ≤ rows, 8 = rows, 24 columns), hand simplex against HiGHS, **[C]** (own computation, differences of the two solvers' outputs):

  | Scenario | max abs diff of marginals, ≤ rows | max abs diff of marginals, = rows | max abs diff of x | max violation, HiGHS point | max violation, hand point |
  |---|---|---|---|---|---|
  | `calm` | 983.74 (`tan_5_22`) | 845.15 (`dep_0`) | 1.08e-03 | 8.40e-08 (`tan_6_23`) | 1.14e-13 |
  | `mistral_2025_03` | 902.58 (`tan_5_23`) | 1564.49 (`dep_0`) | 8.18e-04 | 5.36e-08 (`tan_4_23`) | 1.14e-13 |

  Both dual vectors satisfy b·y = z (`calm`: b·y = 607,529.43266 EUR for HiGHS and 607,529.43274 EUR for the hand simplex, against z = 607,529.43266 and 607,529.43274 EUR). HiGHS's point violates one tan row by 8.4e-8 (`calm`), inside its 1e-7 feasibility tolerance, while the hand point is feasible to 1e-13; this is why `Écart` prints positive (z maison above z HiGHS by 8.31e-05 EUR) without the hand simplex being worse. `make simplex` now flags a disagreement on z (relative gap above 1e-6) or on the status, and exits 1.
- No expectation was missed: no gap above 1e-6, no time above 2 s, cycle length 6.
- The random-LP test compares 100 optimal values against HiGHS, plus 15 infeasible and 15 unbounded LPs (same generator, seed 20261216).
- Each run writes `outputs/simplex_<scenario>[_hmax<value>][_<egcs>].csv` (git-ignored, full precision).

## 2026-12-17 — M2-DAG and E2 bracketing (P7)

Measured on 2026-12-17 with the code of commit 67bd39b (the final-review fix commit; the earlier figures of this entry came from 220f326): `make dag SCENARIO=calm`, `make dag SCENARIO=mistral_2025_03`, `make dag SCENARIO=calm ARGS="--w 5000"` and `make dag SCENARIO=calm ARGS="--window-tol 2"` (Neo4j already seeded; `make dag` only reads the graph: `dag_check.py` has no write query). Hybrid scrubber, H_max = `h_safe_m` = 5 m, ±1 h windows (±2 h for the last run), Δ = 15 min, w = 0 €/h and 4 488 passengers unless stated. Values are copied from the run output; times are one run each under Docker, not benchmarks. All four runs exit 0, print "Rangs = Bellman-Ford" and pass the E2 checks and the safety re-check. Gaps to OPT and DAG − PL gaps are **[C]** (differences of printed values).

**What the DAG is and what it is not.**
- **D3, re-timing instead of re-routing.** The spec asks for M1 re-run per slot. The path of each leg stays the one of the M1 ↔ M2 fixed point; at each departure slot the path is re-flown with the weather of that hour and the limits re-read (a slot breaking H_max / W_max is pruned). Reason: `make route SCENARIO=mistral_2025_03` took 6.3 s wall for 6 legs on 2026-12-17 against 1.1 s for a bare container start, so about 46 re-routings would miss the demo's < 2 s. Slots are pruned at the fixed-point speed only; the chosen schedule is re-checked at its real speeds afterwards (see "Safety re-check" below).
- **D_0 is fixed.** The Marseille departure is fixed by the itinerary, so leg 1 has a single departure slot and no departure choice.
- **Tax constant by default.** With ±1 h windows the Barcelona stay is at most 12 h, so the tax is 6 €/pax for every path (4 488 × 6 = 26 928 €, printed). It steps down to 4 €/pax only for a stay above 12 h, which `--window-tol 2` allows. The column assignment of the two rates is inferred from the source row `BOE_2026_6642` (confidence medium); the passenger count 4 488 is **[H]** (`seed/parameters.csv`, row `pax_on_board`: double-occupancy berths taken as a full ship, `pax_max` 5714 noted there); the "confidence medium" is the `confidence` field of the `BCN_CRUISE_TAX` row of `seed/regulations.yaml`. The default windows sit exactly on the threshold: the longest possible Barcelona stay at ±1 h is exactly 12.0 h, so the inclusive reading of "≤ 12 h" (itself inferred) decides between 6 and 4 €/pax, an 8 976 € difference (4 488 × 2) **[C]** in the default runs.
- **w = 0 by default**, the M2-PL objective; `--w` sets one uniform value of an hour ashore, an assumption **[H]**.

**E2 bracket, `calm`** (cost in EUR, tax excluded; Écart = row − OPT):

| Méthode | Paramètre | Coût (€) | Écart à OPT (€) | Écart relatif |
|---|---|---|---|---|
| PL tangentes | J = 3 | 602932.83 | -4596.60 | -0.757% |
| PL tangentes | J = 5 | 605037.46 | -2491.98 | -0.410% |
| PL tangentes | J = 9 | 606601.88 | -927.55 | -0.153% |
| PL tangentes | J = 17 | 607395.81 | -133.62 | -0.022% |
| PL tangentes | J = 33 | 607505.15 | -24.28 | -0.004% |
| PL affiné | J = 12 + affinage | 607529.43 | 0.00 | -0.000% |
| OPT | coût exact du PL affiné | 607529.43 | 0.00 | 0.000% |
| DAG | Δ = 60 min | 607559.44 | 30.01 | 0.005% |
| DAG | Δ = 30 min | 607559.44 | 30.01 | 0.005% |
| DAG | Δ = 15 min | 607554.20 | 24.76 | 0.004% |
| DAG | Δ = 7.5 min | 607529.58 | 0.14 | 0.000% |

**E2 bracket, `mistral_2025_03`:**

| Méthode | Paramètre | Coût (€) | Écart à OPT (€) | Écart relatif |
|---|---|---|---|---|
| PL tangentes | J = 3 | 618676.00 | -5850.16 | -0.937% |
| PL tangentes | J = 5 | 621693.64 | -2832.52 | -0.454% |
| PL tangentes | J = 9 | 623567.54 | -958.62 | -0.153% |
| PL tangentes | J = 17 | 624371.71 | -154.45 | -0.025% |
| PL tangentes | J = 33 | 624498.80 | -27.36 | -0.004% |
| PL affiné | J = 12 + affinage | 624526.16 | 0.00 | -0.000% |
| OPT | coût exact du PL affiné | 624526.16 | 0.00 | 0.000% |
| DAG | Δ = 60 min | 624643.50 | 117.34 | 0.019% |
| DAG | Δ = 30 min | 624571.13 | 44.96 | 0.007% |
| DAG | Δ = 15 min | 624543.19 | 17.03 | 0.003% |
| DAG | Δ = 7.5 min | 624528.18 | 2.01 | 0.000% |

On both scenarios every PL_J is below OPT and non-decreasing in J, every DAG_Δ is above the refined LP objective, and the DAG falls as Δ halves (on `calm`, Δ = 60 and 30 min give the same cost, 607559.44; non-increasing holds). The refined LP is 12 tangents plus refinement (12 solves on `calm`, 13 on `mistral_2025_03`), the M1 ↔ M2 fixed point converges in 2 passes with a 0.00 h gap, and the LP-to-exact-cost gap is 0.00%.

**DAG against LP at Δ = 15 min** (exact costs, tax excluded):

| Scénario | Coût exact PL (€) | Coût exact DAG (€) | Écart DAG − PL (€) **[C]** | Heures à terre PL / DAG | Taxe DAG (€) |
|---|---|---|---|---|---|
| `calm` | 607529.43 | 607554.20 | 24.76 | 49.00 / 49.00 | 26 928 |
| `mistral_2025_03` | 624526.16 | 624548.31 | 22.15 | 49.00 / 49.00 | 26 928 |

The DAG picks quarter-hour slots, so it lands a few tens of EUR above the continuous LP. Two different gaps appear in the tables and must not be conflated: The totals block also prints the tax-inclusive objective of each side (exact cost + tax): `calm` 634457.43 € (PL) and 634482.20 € (DAG), gap 24.76 €; `mistral_2025_03` 651454.16 € and 651476.31 €, gap 22.15 € (same tax on both sides at the default windows, so the gap is unchanged). *Superseded in P8: the `mistral_2025_03` gap is 31.26 EUR on the P8 code, see the P8 entry below.*
- **Main run, DAG − PL (24.76 € on `calm`, 22.15 € on `mistral_2025_03`).** The main DAG is built on `retimed_slots` (`dag_check.py`): the weather and limits are re-read at each departure slot (D3), and its exact cost is compared with the exact cost of the LP schedule. *Superseded in P8 for `mistral_2025_03` (31.26 EUR), see the P8 entry.*
- **E2 bracket, DAG_Δ − OPT (24.76 € at 15 min on `calm`, 17.03 € on `mistral_2025_03`; 0.14 € and 2.01 € at 7.5 min).** The bracket is built on `static_slots` (`m2_dag.py`, weather frozen at the fixed point, D6) so that it is a valid bound on the LP optimum.
- On `calm` the two coincide (24.76 €, the weather does not change the leg economics there); on `mistral_2025_03` they differ (22.15 € against 17.03 €) because the two graphs use different slot economics, by design. The 5.12 € difference **[C]** is the difference of the two printed costs (624548.31 − 624543.19); it was not decomposed further. *Superseded in P8: the main-run gap on `mistral_2025_03` is now 31.26 EUR against 17.03 EUR for the bracket, see the P8 entry.*

The schedules differ by at most 0.12 h on any departure or arrival (a quarter-hour rounding; leg 1 and the Barcelona stay are identical).

**Graph sizes and times** (one run each):

| Run | Nœuds | Arcs | Arcs négatifs | Construction (s) | Rangs (s) | Bellman-Ford (s) | `make dag` wall (s) |
|---|---|---|---|---|---|---|---|
| `calm` | 92 | 567 | 0 | 0.010 | 0.000 | 0.001 | 7.6 |
| `mistral_2025_03` | 92 | 567 | 0 | 0.010 | 0.000 | 0.001 | 7.6 |
| `calm`, `--w 5000` | 92 | 567 | 190 | 0.010 | 0.000 | 0.001 | 7.3 |
| `calm`, `--window-tol 2` | 172 | 1949 | 0 | 0.019 | 0.001 | 0.004 | 7.3 |

- **Targets met.** The ranks time prints 0.000 to 0.001 s (under the spec's 0.1 s) and the graph build 0.010 to 0.019 s (under the demo's 2 s). Bellman-Ford takes 1 to 4 ms, so the speed-up of its list version is not needed. The DAG part (build + ranks + Bellman-Ford) is at most 0.024 s (the `--window-tol 2` run: 0.019 + 0.001 + 0.004) of the 7.3 to 7.6 s wall of the whole command; the rest (container start, about 1.1 s for a bare start on 2026-12-17, the M1 ↔ M2 fixed point, the E2 LP solves and the four DAG builds) was not timed separately.
- **`--w 5000`** (w **[H]**, an arbitrary large value to force negative arcs): 190 of 567 arcs are negative, ranks still equal Bellman-Ford (the DAG needs no non-negativity) and the E2 checks hold. Each of the 5 stays has 45 stay arcs (9 slots per ±1 h window at 15 min, kept where the stay is at least the minimum = the published duration), 225 in all **[C]**. 190 = 4 × 45 non-Barcelona stays, whose arcs are all negative at w = 5000 (their berth cost per hour, not printed here, is below w), + 10 of the 45 Barcelona arcs **[C]**: the 26 928 € tax keeps the 35 other Barcelona arcs non-negative. In this block "Coût exact" is the objective, fuel + ETS + berth − w·h, not money spent: the printed split is a shore term of −264375.71 € (PL) / −265000.00 € (DAG) and a money cost (fuel + ETS + berth) of 622784.32 € (PL) / 623443.34 € (DAG); 622784.32 − 264375.71 = 358408.61 € and 623443.34 − 265000.00 = 358443.34 € **[C]**. So OPT of the objective is 358408.61 € and the DAG's is 358443.34 € (gap 34.73 € **[C]**), not a fall in the money spent. Hours ashore rise to 52.88 (PL) and 53.00 (DAG), and leg 1 now arrives at 12.35 h (PL) / 12.25 h (DAG) (faster, 15.22 and 15.35 kn).
- **`--window-tol 2`** (the BCN tax step): the DAG keeps the Barcelona stay at 12.25 h (arrival 12.75 h, departure 25.00 h), above the 12 h threshold, so its tax is 17 952 € (4 €/pax) against 26 928 € (6 €/pax) at the PL's schedule (BCN stay 10.00 h), both printed. Exact cost without the tax: DAG 614015.63 € against PL 605584.18 €, printed as "Écart DAG − PL" 8431.46 €; that line leaves the tax out and is not what the DAG minimises. The tax-inclusive lines print an objective of 632512.18 € (PL) and 631967.63 € (DAG), a gap of −544.54 €, so with the tax the DAG is 544.54 € cheaper (the tax saves 26 928 − 17 952 = 8 976 € **[C]**). M2-PL cannot see the tax step, so its schedule is not optimal for the tax-inclusive objective. Hours ashore: 49.00 (PL) / 51.25 (DAG). The E2 bracket (static slots, no tax) holds: DAG_Δ above OPT 605584.18 € by 165.36, 27.52, 22.27 and 1.62 € for Δ = 60, 30, 15 and 7.5 min.
- **Safety re-check.** Slots are pruned at the fixed-point speed (`retimed_slots`), but the sail arc the path picks can use any speed in [v_min, v_max], so passage hours and the Hs / wind read can differ from what was checked. After the solve, `unsafe_legs` re-flies each chosen leg from its chosen departure at nm / (arrival − departure) and `make dag` exits 1 (French message naming the legs) if any breaks H_max / W_max. All four runs pass it (exit 0). The case it guards is visible under `--window-tol 2`: leg 1 sails at 14.75 kn (DAG) against 13.33 kn (PL), arriving 1.35 h earlier **[C]**. Pruning each (τ, τ′) pair at its own speed is the proper fix before P8 evaluates widened-window storm options with M2-DAG (P7 follow-ups). *Superseded in P8: per-arc pruning is done (Task 1 of P8) and `unsafe_legs` is now only a guard, see the P8 entry.*
- **`--w` keeps the w = 0 fixed point.** The M1 ↔ M2 fixed point is computed at w = 0; `--w` only re-solves the LP and the DAG on it, so the routes are not re-flown at the new hours and the printed "Point fixe … convergé" line describes the w = 0 plan.
- **Schedules saved?** No: `make dag` writes CSVs only; saving DAG runs in the graph is a follow-up (P9).

`make dag` writes `outputs/dag_<scenario>[_w<W>][_tol<T>][_step<S>]_{schedule,bracket}.csv` (git-ignored); the four runs above wrote the `calm`, `mistral_2025_03`, `calm_w5000` and `calm_tol2` pairs.

## 2026-12-17 — M3 schedule recovery and per-arc safety (P8)

Measured on 2026-12-17 with the code of commit ec7c73f (Neo4j already seeded; `make recover` only reads the graph and writes CSVs under `outputs/`, git-ignored): `make dag` on `calm` and `mistral_2025_03`, then five `make recover` runs. Hybrid scrubber, Δ = 15 min, w = 0 €/h, ±1 h windows, 4 488 passengers **[H]**. Values are copied from the run output; wall times are one run each under Docker (wall of each `make` call, taken with `date` around it), not benchmarks. All runs exit 0. Differences marked **[C]** are computed from printed values.

**Per-arc safety, effect on `make dag`.** Each sail arc is now re-flown at its own speed nm / (τ′ − τ) and pruned if that breaks H_max / W_max (P7 follow-up "Per-arc safety pruning before P8"). The unsafe-arc line (`Arcs élagués (H_max / W_max) par leg`) prints `0, 0, 0, 0, 0, 0` on both scenarios at H_max = 5 m, so no arc was pruned.

| Scénario | DAG − PL (€) before P8 (P7 entry) | DAG − PL (€) P8 | Construction (s) | Wall (s) |
|---|---|---|---|---|
| `calm` | 24.76 | 24.76 | 0.083 | 7.84 |
| `mistral_2025_03` | 22.15 | 31.26 | 0.093 | 7.89 |

On `mistral_2025_03` the exact DAG cost is 624557.42 € (P7: 624548.31 €) against the unchanged PL 624526.16 € (the tax-inclusive gap is the same 31.26 €). The leg economics of each arc are now read at that arc's own speed; the Task 1 review attributed the 9.11 € **[C]** (31.26 − 22.15) to this, by code reading; it was not decomposed further by a run. The E2 bracket (static slots) is unchanged: Δ = 15 min DAG − OPT is 24.76 € (`calm`) and 17.03 € (`mistral_2025_03`), as in the P7 entry, so on `mistral_2025_03` the main-run gap (31.26 €) and the bracket gap (17.03 €) now differ by 14.23 € **[C]** (P7 explained a 5.12 € difference as the two graphs' different slot economics; that figure is superseded). The graph build takes 0.083 and 0.093 s against 0.010 s in P7 and the ranks 0.000 s (Bellman-Ford 0.001 and 0.002 s); the build is still under the demo's 2 s. The whole `make dag` took 7.84 s and 7.89 s wall (P7: 7.3 to 7.6 s). The reason for the slower build was not profiled (the only change measured is that each arc is re-flown). `--w 5000` and `--window-tol 2` were not re-run, so the P7 values for them stand as P7 values.

**M3 `make recover`.** Rules and options are described in `docs/commands.md` (D1 to D11 of the P8 plan). What each run measured:

| Run | Situations detected | Solved | Options (faisable / infaisable) | Chosen | Wall (s) |
|---|---|---|---|---|---|
| `calm` | `DRAFT_CONFLICT` at LGO (not treated) | none: "Aucune situation à traiter : le plan publié reste faisable sous ces hypothèses." | 0 | none | 7.25 |
| `calm --closed BCN` | `PORT_CLOSED` BCN, `DRAFT_CONFLICT` LGO | `PORT_CLOSED` BCN | 5: 3 faisable, 2 infaisable | Substituer BCN par GOA, 611890.45 € | 8.45 |
| `mistral_2025_03 --h-max 4.0` | `STORM_LEG` at BCN (leg 1), `DRAFT_CONFLICT` LGO | `STORM_LEG` BCN | 11: 8 faisable, 3 infaisable | Réduire l'escale de BCN de 4 h, 640913.66 € | 13.40 |
| `calm --situation DRAFT_CONFLICT` | `DRAFT_CONFLICT` LGO | `DRAFT_CONFLICT` LGO | 5: 4 faisable, 1 infaisable | Substituer LGO par CAG, 655010.45 € | 8.96 |
| `mistral_2025_03` (default H_max = 5 m) | `DRAFT_CONFLICT` LGO (not treated) | none ("Aucune situation à traiter") | 0 | none | 7.42 |

The chosen option of each run is the first `faisable` option in the order alerts, calls lost, calls changed, euros (D7), **[H]** for the "calls before euros" tier. Costs below are `Coût (€)` = DAG exact cost + stay tax.

- **`calm --closed BCN`** (closure is a scenario input **[H]**; no closure data exists).
  - KEEP `infaisable`, reason `port fermé : BCN` (hard compliance rule, not evaluated).
  - SKIP_CALL `faisable`, 578364.95 €, 1 call lost, hours ashore 68.60 against 49.00 h in the published plan (the skip moves LGO's arrival forward, so LGO's stay lengthens, D2). The cheapest option, not chosen because it loses a call.
  - PMI `faisable`, 658762.11 €, alert "PMI : plafond de 3 navires/jour non vérifiable" (the seeded Palma cap, `seed/port_constraints.csv`; whether the cap binds on that day is not verified); GOA `faisable`, 611890.45 €, one alert fewer than PMI: chosen.
  - AJA `infaisable`: "passe 1 du point fixe M1 ↔ M2 : trajet 2 (AJA → LGO) : 363.4 nm prennent au plus 36.34 h à 10 kn, ses fenêtres en imposent au moins 37.00 h". 36.34 h is 363.4 nm at `v_min_kn` = 10 kn, the slowest speed the model allows, so the leg cannot take longer; the windows require 37.00 h **[C]**: hours from T0 (MRS departure, 17:00 UTC) are 23.00 h for the BCN slot departure (day 2 18:00 at UTC+2) and 62.00 h for the LGO slot arrival (day 4 08:00 at UTC+1), so with `window_tol_h` = 1 h the latest-arrival bound less the earliest-departure bound is (62.00 − 1) − (23.00 + 1) = 37.00 h; the substitute keeps BCN's slot hours **[H]**, and 363.4 nm in 37.00 h is 9.82 kn **[C]**, below `v_min_kn`.
  - Every option still carries the "LGO : tirant d'eau contradictoire selon les sources" alert, which is why the alert tier does not separate them.
- **`mistral_2025_03 --h-max 4.0`** (E3). `STORM_LEG` at BCN: "leg 1 MRS → BCN : aucune route sous H_max = 4 m / W_max = 45 kn aux heures publiées". This matches the M1 entry: at 4.0 m the Mistral replay has NoRoute on MRS → BCN (pass 2). At the default 5 m the same scenario raised no situation (last row above), so the storm is created by the 4.0 m sensitivity value **[H]**, not by a regulation (spec §2.4).
  - KEEP `infaisable`: "passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN dans le scénario mistral_2025_03 avec Hs ≤ 4.0 m et vent ≤ 45.0 kn (passe M1 2)". NoRoute is not a proof of infeasibility (M1 entry): M1 found no route at its estimated hours.
  - DELAY_DEPARTURE 2 / 4 / 6 h `faisable`: 658858.62, 662206.78, 666550.64 €; max Hs 3.96, 4.00, 3.96 m; max lateness 3.00, 4.75, 6.75 h; pruned arcs 5, 0, 2. SHORTEN_STAY 2 / 4 h `faisable`: 647501.69 and 640913.66 €, max Hs 3.98 and 3.96 m, 23 pruned arcs each. SKIP_CALL `faisable`: 594519.79 €, 1 call lost, ashore 68.60 h. SUBSTITUTE_CALL AJA 588849.64 € and GOA 618685.67 € `faisable` (max Hs 3.04 and 2.86 m, exposure 23.28 and 15.14 h).
  - PMI `infaisable`: "trajet 1 (MRS → PMI) : 307.2 nm demandent 14.09 h à 21.8 kn, ses fenêtres en laissent au plus 14.00 h". 307.2 / 21.8 = 14.09 h **[C]**: even at the top speed 21.8 kn (`v_max`) the leg takes longer than the 14.00 h the windows leave after the substitute inherits BCN's slot hours **[H]**, i.e. a speed above `v_max`.
  - SWAP_CALLS `infaisable`: "trajet 1 (MRS → LGO) : 530.6 nm demandent 24.34 h à 21.8 kn, ses fenêtres en laissent au plus 14.00 h". 530.6 / 21.8 = 24.34 h **[C]**, same mechanism: LGO takes BCN's slot, so leg 1 would need a speed above 21.8 kn.
  - Chosen: SHORTEN_STAY 4 h, 640913.66 €, exposure 50.53 h above H_comf (2.5 m, assumed policy), max Hs 3.96 m, max lateness 3.25 h. Every feasible option has max Hs ≤ 4.00 m. The chosen option has the most exposure of the feasible set (the next, SHORTEN_STAY 2 h, 47.24 h; GOA the least, 15.14 h): the rule ranks calls changed and euros above exposure, so exposure is only reported. Wall time 13.40 s (one run), against 7.3 to 9.0 s for the other `make recover` runs (not profiled further).
- **`calm --situation DRAFT_CONFLICT`** (LGO). KEEP `faisable` 634482.20 € with its own alert (the conflict itself); SUBSTITUTE CAG 655010.45 € and VLT 812369.15 € `faisable` with no alert; SKIP_CALL 657673.54 €, 1 call lost. MSN `infaisable`: "trajet 3 (MSN → PMO) : 366.1 nm demandent 16.79 h à 21.8 kn, ses fenêtres en laissent au plus 16.00 h" (366.1 / 21.8 = 16.79 h **[C]**, a speed above `v_max`). Chosen CAG: the alert tier ranks it above KEEP although KEEP is 20528.25 € cheaper **[C]** (655010.45 − 634482.20) and does not change the sold itinerary; the order is D7, with alerts first.
- **Palma daily cap.** PMI's "plafond de 3 navires/jour non vérifiable" is an alert, never a block: no source gives the day's actual traffic.
- **The `Arcs élagués` column** counts the pruned (τ, τ′) arcs of the option's DAG over all legs: 0 for most options, 5 / 0 / 2 for the three delays and 23 for both stay reductions in the E3 run. It is the effect of the 4.0 m limit on the re-flown arcs; why a longer stay reduction prunes the same number as a shorter one was not investigated.

Files written by the runs: `outputs/recover_calm_PORT_CLOSED_BCN_{options,schedule}.csv`, `outputs/recover_mistral_2025_03_hmax4_STORM_LEG_BCN_{options,schedule}.csv`, `outputs/recover_calm_DRAFT_CONFLICT_LGO_{options,schedule}.csv` (git-ignored). The two runs without a situation write nothing.

## 2026-12-17 — Dashboard walkthrough (P9)

Measured on 2026-12-17 against commit da635a1 (branch `p9-dashboard`), with `make app` and the 28 saved runs in the graph, from the seven-step demo of the spec (§12) in a Chromium browser pane at 1400 × 900. Values are copied from the walkthrough record (`.superpowers/sdd/2026-12-17-p9-dashboard/walkthrough.md`); nothing here was re-run for this entry.

- **Badge rule.** A KPI's status is the weakest of "calculé" and the statuses of the parameters it depends on (order vérifié < calculé < hypothèse, `badges.KPI_PARAMS`). Every KPI is therefore at least "calculé" [C]: it is a model output computed from parameters, never read from a source, so none can be "vérifié" even when all its inputs are (`nm` depends on no parameter and is "calculé"). Only the ship facts of `seed/ship.yaml` carry "vérifié". The energy model showed `k_prop` "calculé" and `n_exp`, `p_hotel`, SFOC "hypothèse".
- **Slider approximation.** The EUA and shore-value sliders re-solve only the M2 LP on the current plan's routes and departure times (taus); routes are not re-flown and M1 is not re-run. Measured on `calm`: EUA 0 gives ETS 0 € and total 468 852 €; EUA 150 gives ETS 231 095 € and total 699 974 €; at w = 0, hours ashore stay at 49.0 and fuel moves by less than 0.1 t across EUA 0–150 (the page captions that the routes stay fixed). The 90 €/tCO₂ base plan shows ETS 138 669 €.
- **Front grouping.** The dashboard groups saved Pareto points into a front by run id with its trailing `:eps<NN.NN>` removed (e.g. `MSC-MERAVIGLIA-2026-07-20:pareto:m2_calm:eps49.00` → `m2_calm`), not by `params_hash`: `params_hash` includes ε, so every point of a front has its own hash (seen in the 28-run list). A re-save overwrites equal-ε points; stale points of an earlier ε grid can survive a seed change. The id-collision item of the P6 follow-ups stays open. Clicking a front point showed ε = 54 h, 628 667 €, dual slope 5 430,2 €/h; choosing ε = 57 h in the "Point du front" selectbox then gave 647 085 €, 7 434,8 €/h (the latest interaction wins).
- **M3 in the page.** Mistral at H_max 5.0: "Aucune situation à traiter : le plan publié reste faisable sous ces hypothèses." At H_max 4.0: STORM_LEG at BCN, chosen "Réduire l'escale de BCN de 4 h", 640 913,66 €, 634,8 t fuel, 1 976,9 t CO₂, 45,0 h ashore, Hs max 3,96 m (shown "4,0"), 50,5 h above H_comf. It matches the P8 CLI file `recover_mistral_2025_03_hmax4_STORM_LEG_BCN_options.csv` (SHORTEN_STAY 4 h, 640913.6632).
- **Network check.** `read_network_requests` listed 268 requests over the session, every one to `localhost:8501`: no CDN, no telemetry, no map tiles. The browser console printed no message at all (errors or otherwise); no uncaught-exception box on any page. The map's colourbar sits at x = 390 px, inside the plot box that starts at 380 px, so it is not clipped. The Méthode & sources page rendered 13 KaTeX formulas with no `.katex-error`, the chapter table as a table, and Q7 for Port LGO as a three-row source table.
- **Times.** In-page `performance.now()` from the action to Streamlit's script state returning to `notRunning` (`.stApp[data-test-script-state]`), one run each, warm container, not benchmarks.

  | Action | Seconds |
  |---|---|
  | Optimisation & Pareto, first calm plan (M1 ↔ M2 fixed point, cache empty) | 4.82 |
  | Carte & itinéraire, calm plan cached | 0.94 |
  | EUA slider 90 → 0 (routes fixed) | 0.32 |
  | EUA slider 0 → 150 | 0.32 |
  | Scénarios comparés (two saved runs) | 0.65 |
  | Alertes, sidebar → Mistral, first Mistral plan (H_max 5.0) | 7.87 |
  | Alertes, H_max 5.0 → 4.0 (plan fails in M1, zone alerts still shown) | 2.15 |
  | M3 "Évaluer les options", Mistral H_max 4.0, first run | 8.15 |
  | Same M3 request from a second browser session (`st.cache_resource` hit) | 2.53 |
  | Méthode & sources | 2.03 |

  The first page load (Fiche navire, cold browser session) was not timed; the page rendered in under 5 s.
- **Not checked.** Browsers other than Chromium; the values inside the canvas-drawn dataframes (the tables are covered by unit tests, not read from the DOM); `--window-tol` variants (the dashboard uses the default 1 h); the Scénarios comparés values beyond "no error". Cosmetic findings are in `docs/superpowers/plans/2026-12-17-p9-followups.md`.

## 2026-12-18 — Experiments E0–E6 (P10)

Measured on 2026-12-18, first with the code of commit 82750d4 (branch `p10-experiments`), then with commit 98c32d0 after the final-review fixes (the reference run), Neo4j already seeded, hybrid scrubber. `make experiments` reads the graph and writes only under `outputs/experiments/` (git-ignored). Results, hypotheses and limits: `docs/experiments.md`; this entry records the runs and what they say about the data.

**Runs.** Wall times are one run each under Docker, taken with `date` around the `make` call (container start included); per-experiment times are the CLI's own `E<N> : <s> s` lines. Not benchmarks.

| Run | Commit | Exit | Wall (s) | E0 | E1 | E2 | E3 | E4 | E5 | E6 |
|---|---|---|---|---|---|---|---|---|---|---|
| `make experiments` (first run; its log was overwritten by the reference run) | 82750d4 | 0 | 107 | 3.4 | 6.1 | 0.2 | 13.8 | 1.5 | 7.5 | 66.9 |
| `make experiments EXP="E0 E2 E4"` (determinism, `outputs/experiments_determinism.log`) | 82750d4 | 0 | 13 | 2.7 | | 2.5 | | 1.4 | | |
| `make experiments EXP="--out outputs/experiments_check"` (second full run, `outputs/experiments_check.log`) | 82750d4 | 0 | 97 | 3.7 | 5.3 | 0.2 | 11.1 | 1.5 | 7.2 | 62.6 |
| `make experiments` (reference, `outputs/experiments_run.log`) | 98c32d0 | 0 | 91 | 2.7 | 4.8 | 0.2 | 10.2 | 1.4 | 6.9 | 58.4 |

E2 takes 0.2 s in a full batch because it reuses the plans E1 built (plans are cached per scenario and H_max inside one batch) and 2.5 s alone. E6 dominates: nine rows (the base and eight perturbations), each a calm plan and an M3 storm recovery. The LP solve times printed by E1 were 0.03 s per scenario in the first run, 0.02 to 0.06 s in the second run and 0.02 s in the reference run.

**Determinism.** After the subset run, `cmp` found the 10 CSV files of E0, E2 and E4 identical to the first run's, and the files of E1, E3, E5 and E6 were not rewritten. The second full run gave all 20 CSV files and all 12 HTML files byte-identical to the first run; its `e<N>.md` files differ only in the duration line and E1's LP solve times. The reference run, compared with `cmp` against a copy of the earlier outputs (`outputs/experiments_before_fix/`), left 18 of the 20 CSV files and all 12 HTML files identical; the two that changed are the ones the fixes target, `e1_published_safety.csv` (three scenarios instead of `calm`) and `e5_summary.csv` (the zones `Détail`).

**What the run says about the data.**
- No new data issue. The run reproduces the known ones: 9 of the 64 published pairs are outside ±8 % of Pub. 151 (median 1.02, min 0.96, max 2.96, the summary of the 2026-11-27 sea-graph entry), none an itinerary leg; every E3 option carries the La Goulette draft conflict ("LGO : tirant d'eau contradictoire selon les sources") and the PMI option the unverifiable Palma cap.
- **Q1 matters for substitutes.** Without the Q1 filter (E5), the nearest substitute candidates include ports that Q1 marks incompatible: CEQ and VFR for a BCN closure, one each for NAP and LIV (BON and PRF, the unfiltered candidates absent from the Q1 list). For BCN the unfiltered choice is VFR. Closures are scenario inputs **[H]**.
- **The published baseline is within the limits at its published hours in every scenario** (E1 `published_safety`, reference run): all 18 published legs re-flown at their published hours and speeds are within Hs ≤ 5 m and wind ≤ 45 kn **[H]**. The highest Hs met is 4.28 m (Mistral, MRS → BCN), then 3.98 m (Mistral, BCN → LGO); `jul_2025` peaks at 1.98 m (LIV → MRS), `calm` at 0.00 m. The Mistral MRS → BCN margin depends on H_safe = 5 m **[H]**: 4.28 m is above the E3 sweep caps of 4.2 and 4.0 m **[H]**.
- **Zone alerts in the E5 ablation.** The zones-ablated plan crosses IT_MPA × 3, FR_3NM × 2 and NWMED_PSSA × 4 (the 9 « Alertes manquées »); the full-context plan crosses FR_3NM × 2 and NWMED_PSSA × 4, and 6 (leg, zone) pairs are common to both. So 6 of the 9 alerts are crossings the full-context plan makes too, and the 3 IT_MPA crossings are the no-go violations.
- **E3 is unchanged since P8.** The 11 storm options, their costs and the choice equal the P8 `make recover` run at H_max = 4.0 m **[H]** (P8 entry above); the E2 `calm` bracket equals the P7 table of `docs/commands.md`.
