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

Measured with `make schedule SCENARIO=<id>` (hybrid scrubber unless stated, H_max = `h_safe_m` = 5 m, W_max = `w_safe_kn` = 45 kn, 2026 ETS factors from Q2 and Q9, `max_passes` 3 for M1). Every number below is copied from the run output. "Published" is the published departure hours at the P4 speeds on the routes of pass 1; "M2" is the LP schedule of the last pass, re-evaluated with the exact cost.

**Assumptions the results rest on (not measurements):**
- T_end = 160.80 h: the final arrival at MRS is not published, so it is the mean speed of the other legs applied to the last leg (printed in the header);
- windows are the published hours ± 1 h;
- minimum stay = published stay;
- v_min 10 kn, v_max 21.8 kn (the ship's service speed);
- no shore power (`courant de quai : aucun`);
- weather ceiling w = 0 in the LP (the schedule does not price Hs or wind; M1 only prunes arcs);
- pass-1 routes are priced at P4's v̄ (Pub. 151 nm over the published hours).

- **Totals, published → M2** (fuel and CO₂ in t, costs in EUR, change in %):

| Scenario | Fuel t | CO₂ t | Fuel € | ETS € | Total € | Total change |
|---|---|---|---|---|---|---|
| `calm` | 632.49 → 627.15 (−0.84) | 1969.56 → 1952.94 (−0.84) | 472,894.59 → 468,903.62 (−0.84) | 140,246.65 → 138,655.82 (−1.13) | 613,141.24 → 607,559.44 | −5,581.80 (−0.91) |
| `jul_2025` | 635.78 → 630.64 (−0.81) | 1979.82 → 1963.82 (−0.81) | 475,358.80 → 471,516.60 (−0.81) | 140,978.64 → 139,431.22 (−1.10) | 616,337.44 → 610,947.82 | −5,389.62 (−0.87) |
| `mistral_2025_03` | 650.64 → 645.41 (−0.80) | 2026.09 → 2009.81 (−0.80) | 486,466.16 → 482,558.01 (−0.80) | 143,659.47 → 142,125.36 (−1.07) | 630,125.62 → 624,683.37 | −5,442.25 (−0.86) |
| `mistral_2025_03 --h-max 4.2` | 655.04 → 647.28 (−1.18) | 2039.80 → 2015.63 (−1.18) | 489,758.69 → 483,956.09 (−1.18) | 144,893.64 → 142,649.41 (−1.55) | 634,652.33 → 626,605.50 | −8,046.83 (−1.27) |
| `calm --egcs open_loop` | 633.58 → 628.39 (−0.82) | 1976.34 → 1960.19 (−0.82) | 497,396.27 → 493,539.43 (−0.78) | 140,856.79 → 139,308.74 (−1.10) | 638,253.06 → 632,848.18 | −5,404.88 (−0.85) |

Hours ashore: 49.00 h in every run, published and M2 (minimum stay = published stay, so M2 cannot change it).

- **Fixed point and LP gap.** All five runs: 2 passes, converged (max hour shift 0.00 h). Signed LP gap (exact − LP) / exact, from the header: `calm` 0.04 %, `jul_2025` 0.05 %, `mistral_2025_03` 0.06 %, `--h-max 4.2` 0.08 %, `open_loop` 0.05 %. The per-leg "Écart tangentes" column is at most 0.38 %. No run printed a warning line.
- **Speeds per leg, `calm`** (published → M2, kn): MRS-BCN 14.47 → 13.43, BCN-LGO 12.42 → 13.09, LGO-PMO 14.38 → 14.38, PMO-NAP 13.84 → 13.84, NAP-LIV 17.38 → 15.50, LIV-MRS 14.78 → 15.72.
  - Binding windows (hours read from the M2 columns against published ± 1 h): in `calm` the departure from BCN (24.00 h) and the arrival at LIV (135.00 h) sit at the latest bound, the arrival at BCN (14.00 h) too; LGO, PMO and NAP arrivals and departures sit at the earliest bound (61/71, 85/94, 106.5/116.5 h); the value table below lists the rows the solver reports as binding.
  - `jul_2025` M2 speeds: 13.43, 13.09, 14.38, 13.84, 15.87, 15.31 kn; LIV moves by +0.57 h (arrival 134.57 h, departure 144.57 h), inside its window. `mistral_2025_03` M2 speeds: 13.45, 13.09, 13.77, 14.58, 15.87, 15.31 kn (published 14.48, 12.42, 14.39, 13.84, 17.38, 14.79); PMO moves by −0.37 h (arrival 85.63 h, departure 94.63 h) and LIV by +0.57 h.
- **KKT note [C].** With the hotel term, c_k·[(n−1)·k·ρ̄·vⁿ − P_h] = λ′ under hybrid, so a cheaper-carbon leg sails faster only above ≈ 12.2 kn, while the published speeds are 12.42–17.38 kn in these runs. On the two 50 % ETS legs of `calm` the tables show BCN-LGO 12.42 → 13.09 kn (faster) and LGO-PMO 14.38 → 14.38 kn (unchanged). Both legs have their end hours on window bounds in `calm` (above), so this run does not isolate the KKT threshold. On the 100 % legs, MRS-BCN and NAP-LIV are slower and LIV-MRS faster. Nothing more is claimed from these runs about the cheaper-carbon ordering.
- **Value of an hour, `calm`** (EUR/h; the table lists the stay rows and the cruise hour, then each binding window row, with the HiGHS dual and both one-sided finite differences +δ and −δ):

| Row | Dual | +δ | −δ |
|---|---|---|---|
| Extra mandatory hour at BCN (cost) | 3217.72 | 3316.74 | 3217.72 |
| Extra mandatory hour at LGO (cost) | 3189.86 | 3189.86 | 2511.47 |
| Extra mandatory hour at PMO (cost) | 4102.21 | 4102.21 | 3896.12 |
| Extra mandatory hour at NAP (cost) | 4102.21 | 5073.69 | 4102.21 |
| Extra mandatory hour at LIV (cost) | 5073.69 | 5073.69 | 5073.69 |
| Extra cruise hour (gain) | 2483.29 | 2483.29 | 2483.29 |
| Arrival at the earliest, LGO | 678.39 | 0.00 | 678.39 |
| Arrival at the earliest, PMO | 206.09 | 0.00 | 206.09 |
| Arrival at the earliest, NAP | 0.00 | 0.00 | 971.48 |
| Arrival at the latest, BCN | 99.02 | 0.00 | 99.02 |
| Arrival at the latest, LIV | −0.00 | 0.00 | −0.00 |
| Departure at the earliest, LGO | 0.00 | 0.00 | 678.39 |
| Departure at the earliest, PMO | 0.00 | 0.00 | 206.09 |
| Departure at the earliest, NAP | 971.48 | 0.00 | 971.48 |
| Departure at the latest, BCN | 0.00 | 0.00 | 99.02 |
| Departure at the latest, LIV | 0.00 | 0.00 | −0.00 |

  - Where the dual differs from a one-sided difference: the stay rows at BCN (dual = −δ 3217.72, +δ 3316.74), LGO (dual = +δ 3189.86, −δ 2511.47), PMO (dual = +δ 4102.21, −δ 3896.12) and NAP (dual = −δ 4102.21, +δ 5073.69). LIV and the cruise hour have three equal values.
  - Among the window rows, the arrival and departure rows of one call share their −δ value (LGO 678.39, PMO 206.09, NAP 971.48, BCN 99.02) while the dual sits on one row of the pair: arrival at the earliest at NAP has dual 0.00 against −δ 971.48, and the departure rows at LGO, PMO and BCN have dual 0.00 against −δ 678.39, 206.09 and 99.02. At this vertex the dual of a window row alone is solver-dependent, so it is not quoted as "this window is worth X EUR/h"; the −δ column carries the information.
- **4.2 m detour (`mistral_2025_03 --h-max 4.2` vs the default run).** The M2 hours are identical (arrivals 14.00, 61.00, 85.63, 106.50, 134.57, 160.80 h). Only leg 1 changes: 192.8 nm against 188.3, M2 speed 13.77 kn against 13.45 (published speed 15.17 against 14.48), M2 fuel 65.44 t against 63.57, M2 cost 67,271.93 against 65,349.80 EUR. M2 total goes from 624,683.37 to 626,605.50 EUR (+1,922.13); the published baseline from 630,125.62 to 634,652.33 (+4,526.71). The row "arrival at the latest, BCN" prices at 1206.23 EUR/h (−δ 1206.23) against 295.32 in the default run. The leg 1 length differs from the 197.3 nm of the P4 M1 probe at the same cap; the P4 run routes with its own hours and M2's last pass with the M2 hours, and the difference was not investigated further.
- **`open_loop` berth cost at BCN (`calm`).** BCN bans the open loop (`Boucle ouverte interdite` True), so the stay burns the compliant fuel: BCN berth cost 42,397.59 EUR against 25,903.99 EUR in the hybrid run (+16,493.60 EUR for the same 25.20 t). The other stays are unchanged. The BCN stay row prices at 4867.09 EUR/h against 3217.72 in the hybrid run. M2 total 632,848.18 EUR against 607,559.44 (hybrid); published 638,253.06 against 613,141.24. Leg 6 measures 250.8 nm in this run against 248.4 in the hybrid run.
- Each run writes `outputs/m2_<scenario>[_hmax<value>][_<egcs>]_{legs,calls,totals,duals}.csv` (git-ignored, full precision). The CLI prints the M1 header lines, the M2 assumption lines, the four tables and the warnings.
