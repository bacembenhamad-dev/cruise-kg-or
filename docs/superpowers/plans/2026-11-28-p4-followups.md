# P4 follow-ups (deferred review findings)

Minor findings from the P4 task reviews and the final whole-branch review, deferred by the reviewers' triage, and the final review's I1 item, deferred by the controller's ruling to P7.

## Before P10

- **Exact time-expanded M1 routing, or an infeasibility check for NoRoute (I1).** Today a NoRoute means that M1 found no route with the arcs pruned at its estimated passage hours of pass p. It is not a proof of infeasibility: an independent time-expanded check found later-arriving detours where M1 reports NoRoute. Plan it with P7, which builds the same acyclic (node, t) graph, solved with the Ch7 rank algorithm. → P7: `ranks.py` exists; the (node, hour) graph is still to build, see the P7 follow-ups.
- A NoRoute on one leg aborts the whole itinerary run (no table, no map). For E3, print the other legs and mark the infeasible one. — **partly done in P10**: the E3 sweep names the failing leg; the itinerary run still aborts
- The column "Coût carburant + ETS (€)" includes the comfort penalty when lambda_C > 0. Rename or split it before the P6 sweep.
- Missing weather is costed as calm (rho = 1), so Dijkstra can be drawn into data gaps.
- Review Focus 5 is only nominal today: seeding already drops unknown applies_to ids, so routing_context's SeedError cannot be reached from a real seed. Keep the P3 typo item open (P3 Task 6: applies_to ids matching neither a Port nor a zone are silently dropped).
- Q2's (dep, arr) per seq is not checked against the itinerary legs.

## All deferred items

Lines copied verbatim from the P4 ledger; the ones the final fix wave fixed are marked at the end of the line.

Task 1: minor (deferred): bellman_ford inner loop indexes numpy arrays per element (lists would be faster for P7's time graph).
Task 1: minor (deferred): cycle test does not check the named node lies on the circuit when the improved node is downstream (0->1, 1<->2, 2->3), nor a cycle through the source.
Task 1: minor (deferred): pred checked only on a 3-node example; random oracles compare pi only.
Task 1: minor (deferred): n=0 or out-of-range source gives a bare IndexError.
Task 2: minor (deferred): boundary test compares scalar haversine_nm to the vector result exactly (<= d) — platform flake risk; use haversine_nm_vec or d + 1e-9.
Task 2: minor (deferred): in-function import in test_sampling boundary test.
Task 2: minor (deferred): haversine_nm_vec has no argument type hints. — **fixed in the final fix wave**
Task 2: minor (deferred): time_indices: a huge finite hour overflows astype(int64) before the clip.
Task 2: minor (deferred): _at_nodes np.maximum(pts, 0) trick undocumented; arc_weather does not check tails/heads/hours lengths.
Task 3: minor (deferred): np.where(compliant, cf_compliant, cf_fuel) computed in both co2_t and arc_cost_eur (carbon part = co2 * eua * phi).
Task 3: minor (deferred): no guards on array length mismatch, v_kn <= 0 (division by zero) or ets_factor outside [0, 1] in arc_cost functions (route_leg validates v_kn).
Task 3: minor (deferred): no direct test that a NaN-hs arc gets no comfort part when lambda > 0.
Task 4: minor (deferred): _route_adjacency kept (route_geometry/reachable_without need an adjacency list) but its docstring was dropped.
Task 4: minor (deferred): test_router asserts arc_mask for MRS-BCN only; backward arcs and arc_nm not asserted; no check that lane_keep removed at least one lane; two-zone mask test does not assert access links stay False.
Task 4: minor (deferred): LegRouter builds edge segments twice (edge_lines + lane_mask).
Task 4: minor (deferred): no guard against a zone listed twice or under both rules.
Task 5: minor (deferred): route_leg/LegRoute docstrings do not say a converged=False route may exceed h_max/w_max at realised hours (flag and maxima are honest) — carried to Task 7 (table shows Convergé; CLI should make it visible). — **fixed in the final fix wave**
Task 5: minor (deferred): relies on unique (tail, head) in arc_id without an assert (true by construction).
Task 5: minor (deferred): NaN h_max_m / w_max_kn silently disables pruning (no ValueError). — **fixed in the final fix wave**
Task 5: minor (deferred): final pass evaluates arc_weather at real hours twice (_same_weather + totals).
Task 5: minor (deferred): docstring "cheapest route" should say fixed point under weights at estimated hours, not a time-dependent optimum. — **fixed in the final fix wave**
Task 5: minor (deferred): **_route_totals dict spread escapes static checking.
Task 5: minor (deferred): no test of the NoRoute "(pass p)" text for p > 1.
Task 6: minor (deferred): Q8 CASE drops a binding regulation of an unmapped kind silently (fine for today's seed; Review Focus 5 spirit).
Task 6: minor (deferred): itinerary_legs pos[a] gives a bare KeyError for a port missing from the distance matrix.
Task 6: minor (deferred): hours <= 0 guard in itinerary_legs untested (unreachable after load_itinerary checks).
Task 6: minor (deferred): missing-ETS test does not prove validation happens before any routing.
Task 6: minor (deferred): pass-through test's exact ETS gap relies on the hybrid identity cf_compliant == cf_fuel (no comment/guard).
Task 7: minor (deferred): CLI-only behaviour (_hmax stem, NoRoute exit 1, unconverged line, rounding) has no unit test; main mixes loading/printing/writing. — **partly fixed in the final fix wave** (output_stem and leg_warnings are unit-tested; NoRoute exit 1 and rounding are not, and main still mixes them)
Task 7: minor (deferred): docs Mistral paragraph says "the rest equal" while LGO-PMO is 201.4 vs 201.3 (within the stated 0.2 nm). — **fixed in the final fix wave**
Task 7: minor (deferred): m1.main docstring stem description vague; argparse description is the English module docstring in a French CLI. — **fixed in the final fix wave**
Final: minor (deferred): "Coût carburant + ETS (€)" includes the comfort penalty when lambda_C > 0 (rename/split before the P6 sweep).
Final: minor (deferred): a NoRoute on one leg aborts the whole itinerary run (no table, no map).
Final: minor (deferred): missing weather costs as calm (rho = 1) so Dijkstra can be drawn into data gaps; fmax treats a half-unknown arc as known.
Final: minor (deferred): Review Focus 5 is nominal: seed time already drops unknown applies_to ids, so routing_context's SeedError is unreachable from a real seed.
Final: minor (deferred): Q2 (dep, arr) per seq not checked against the itinerary legs.
Final: minor (deferred): egcs_mode and weather_max_nm assumptions live only in config (not visible to Q7 provenance).
Final: minor (deferred): CLI lives in models/ with lazy kg/viz imports; Path("seed")/Path("outputs") relative to cwd.

## Modelling limits to carry into P5+

- v̄ comes from the published schedule: Pub. 151 nm divided by the published sailing time, LIV-MRS the assumed mean of the other five legs. M2 (P5) replaces these speeds.
- Weather is read at the hourly nearest index (`index_at` rounding, floor(offset + 0.5)), at each node's nearest lattice point within 40 nm.
- Departure hours are fixed. Waiting belongs to M2-DAG / M3. → P7: departure hours inside the windows are now chosen by M2-DAG (`make dag`); D_0 stays fixed.
