# P3 follow-ups (deferred review findings)

Minor findings from the P3 task reviews and the final whole-branch review, deferred by the reviewers' triage. The final review marked these as fixable before P10:

- `write_snapshot` silently overwrites a committed snapshot (`make weather` re-fetch): add a `--force` guard.
- Replace the `_requested_lattice` shim in `fetch.py` by rebuilding the request lattice from kept + dropped points (do not just delete it: `--from-cache` needs it).

## All deferred items

Task 1: minor (deferred): build_geo SIMPLIFY_DEG = 0.0 makes the simplify branch dead code.
Task 1: minor (deferred): zones.py PSSA ring raises bare KeyError (not SeedError) if a point is missing from the CSV.
Task 1: minor (deferred): geometry_from_shapes keeps non-polygon parts make_valid may return.
Task 1: minor (deferred): build_geo._download leaves a stale .part on non-ContentTooShortError failures.
Task 1: minor (deferred): `import json` inside test_it_mpa_only_when_file_exists.
Task 2: review clean (Approved). minor (deferred): no test for the sea-graph cache key (load twice equal; key changes with cfg).
Task 2: minor (deferred): port_clearance_overrides_nm keys matching no port are silently ignored (should raise SeedError).
Task 2: minor (deferred): fixed temp cache file name (concurrent builds) and stale cache files accumulate.
Task 2: minor (deferred): _haversine_nm_vec duplicates geo.haversine_nm in vector form; belongs in geo.py.
Task 2: minor (deferred): real-graph test checks only edges[0] nm; no direct adjacency() symmetry test.
Task 2: minor (deferred): shapely.prepare(land) mutates the shared land geometry (document).
Task 3: minor (deferred): moore_dijkstra docstring overstates negative-weight detection (only arcs actually scanned).
Task 3: minor (deferred): numpy scalar reads in the Dijkstra inner loop (lists would be faster if P4 loops heavily).
Task 3: minor (deferred): route_geometry rebuilds adjacency() per call (~28 ms); accept a precomputed adj in P4.
Task 3: minor (deferred): in-function imports in test_sea_distances; exact float equality on ratio; no test of the unreachable (ratio inf) branch.
Task 4: minor (deferred): fetch_json does not retry/wrap OSError or http.client.HTTPException raised mid-read.
Task 4: minor (deferred): loaded manifest holds ndarray values (returned_lat/lon) — breaks ==/YAML dumps.
Task 4: minor (deferred): synthetic snapshots record returned_lat = lat, an invented "returned" cell (prefer NaN for non-replay).
Task 4: minor (deferred): write_snapshot not atomic, silently overwrites a frozen snapshot; zero-hour snapshot IndexError.
Task 4: minor (deferred): malformed manifest → AttributeError/KeyError not SnapshotError; kind not validated.
Task 4: minor (deferred): field names could collide with reserved npz keys; test uses type(snap)(**__dict__) instead of replace.
Task 4: minor (deferred): lattice test does not assert the lon_min + i·step positions; no assertion on manifest.yaml content.
Task 4: minor (deferred): test name test_index_at_offset_and_off_grid now misleading; recovery test does not assert sleep count.
Task 5: minor (deferred): _requested_lattice migration shim (459-point lattice) in production code, fallback untested — delete once frozen files are final.
Task 5: minor (deferred): calm branch depends on replays being frozen first (reads their dropped_points).
Task 5: minor (deferred): only all-NaN marine points dropped; partial NaN or NaN wind passes through.
Task 5: minor (deferred): reported maxima are over the 192 h window, not the replayed cruise span 0..168 h.
Task 5: minor (deferred): migration-only imports (box, yaml) in fetch.py.
Task 5: minor (deferred): from_cache parses a batch before hashing it — corrupt batches fail with gzip/JSON errors, not SnapshotError (hash before parse for uniform integrity errors).
Task 6: minor (deferred): applies_to ids matching neither a Port nor a zone are silently dropped (typo risk; allow-list BONIFACIO_STRAIT).
Task 6: minor (deferred): IN_ZONE MATCH (z) WHERE (z:RegulatoryZone OR z:WeatherZone) cannot use the id indexes; split by label.
Task 6: minor (deferred): prune loop reads keys from two dicts (merge geo keys once).
Task 6: minor (deferred): hard-coded weather-zone count 8 in test; SEA_LANE direction test trivially true; no ORDER BY in export; load_regulations parsed twice.
Task 7: minor (deferred): no test compares stored CONDITIONS values (wind/gust/hours/alert) with zone_conditions; gust_max asserted nowhere; seeded check uses collect(DISTINCT)[0].
Task 7: minor (deferred): 0.1 nm rounding of nm_inside not asserted.
Task 7: minor (deferred): "inconnu" only when both Hs and wind are NaN — Hs-only NaN with calm wind reads "vert" (hides missing data); all-NaN branch untested.
Task 7: minor (deferred): NaN check r.x != r.x repeated (use pd.isna helper); zone-count not asserted in per-zone point test; load_scenarios ignores seed_dir.
Task 8: minor (deferred): make_valid/set_precision may leave non-polygonal parts in it_mpa_osm.geojson; Overpass "remark" (partial answer) not checked.
Task 8: minor (deferred): in-function urllib.parse import; chr(10) instead of "\n"; lambda with noqa E731; reference-site test pins only 2 of the 6 present sites; reachable_without runs a Dijkstra per port; shapely.prepare mutates zone geometry.
Task 9: minor (deferred): legend overlaps the colourbar on the right (cosmetic, fix in P9 dashboard). — **done in P9** (colourbar moved to the left of the dashboard maps, `hs_map` / `routes_map`; the CLI maps keep their layout)
Task 9: minor (deferred): CLI bare IndexError/ValueError/KeyError on missing args or unknown scenario (use argparse); _rings and main untested.
Final: minor (deferred): wind returned cells not stored (only max offset 0.18°); no guard on returned-cell distance.
Final: minor (deferred): SeedError text "no sea node within 15 nm" misleading when segments are blocked; CACHE_VERSION bumped by hand.
Final: minor (deferred): TYRRH_N box includes Adriatic lattice point 42.5N 14.5E (does not set the max today).
Final: fix wave re-review: all 9 addressed, 5 beyond-brief decisions agreed; controller re-ran lint, test 160, test-int 47, check-clean 160, seed, map h9 (subtitle + credit render). minor (deferred): viz imports NOGO_ZONE from kg.seed_geo (layering); orange Hs with all-NaN wind reads inconnu.

## Modelling limits to carry into P4

- Q3 weather is zone-level within each leg window (worst value anywhere in a crossed box); along-track exposure is M1's output.
- TYRRH_N box still contains Adriatic lattice points (no effect on today's maxima).
