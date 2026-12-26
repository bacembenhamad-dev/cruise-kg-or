# Model formulations

The mathematical models behind the dashboard, written the way the code implements them. Each section gives the formulation, the course chapter it comes from, the module that holds it and the values it uses. Where the code differs from the design spec (§4 of `docs/superpowers/specs/2026-11-27-cruise-dss-design.md`), this document follows the code and says so; the differences are collected at the end.

**Labels** follow the spec's legend: **[F]** verified fact, **[H]** assumption (tested in sensitivity), **[C]** my own calculation, **[NV]** not verified. In `seed/parameters.csv` the status `verified` reads [F], `calculated` [C] and `assumed` [H].

**Notation.** The itinerary is a sequence of calls $p_0, p_1, \dots, p_m$ with $p_m = p_0$ (Marseille); here $m = 6$ legs and 5 intermediate calls (BCN, LGO, PMO, NAP, LIV). Leg $k$ goes from $p_{k-1}$ to $p_k$. Times are in hours from the first departure, distances in nautical miles (nm), speeds in knots (kn), fuel in tonnes (t), costs in €.

| Model | Course chapter | Module |
|---|---|---|
| [M0](#m0-floyd-warshall) | Ch8 (Floyd, cited in the course) | `src/cruise/models/floyd.py` |
| [M1](#m1-moore-dijkstra-weather-routing) | Ch7 | `dijkstra.py`, `arc_cost.py`, `routing.py`, `m1.py` |
| [M1 and M2 fixed point](#m1-and-m2-fixed-point) | none (decomposition) | `schedule.py` |
| [M2-PL](#m2-pl-schedule-linear-program) | Ch1–Ch6 | `m2_lp.py`, `economics.py`, `m2.py` |
| [M2-DAG](#m2-dag-time-graph-shortest-path) | Ch7 (ranks), Ch8 (Bellman-Ford) | `m2_dag.py`, `ranks.py`, `bellman_ford.py` |
| [ε-constraint](#epsilon-constraint-pareto-front) | Ch5 (duals) | `pareto.py`, `m2_lp.py` |
| [M3](#m3-recovery) | Ch1 + exact enumeration | `recovery.py`, `recovery_eval.py`, `recover.py` |

All modules are under `src/cruise/models/`.

## Values used

Seed parameters are in `seed/parameters.csv` (each row cites `seed/sources.csv`); the model settings are in `conf/config.yaml`.

| Symbol | Value | Label | Where |
|---|---|---|---|
| $k$ (propulsion) | $3.283 \times 10^{-3}$ MW·kn⁻ⁿ | [C] (pods 38.4 MW at 22.7 kn, cube law), ±20 % | `k_prop` |
| $n$ | 3 | [H], sensitivity {2.4, 3.5} (E6) | `n_exp` |
| $P_h$ (hotel load) | 12 MW | [H], ±30 % | `p_hotel_mw` |
| SFOC | 0.21 t/MWh | [H], ±5 % | `sfoc_t_per_mwh` |
| $C_f$ (HFO, MGO) | 3.114, 3.206 tCO₂/t | [F] | `cf_hfo`, `cf_mgo` |
| $P_{EUA}$ | 90 €/tCO₂ (swept 0–150) | [F] (secondary source) | `eua_eur` |
| Fuel price | IFO380 836.5 USD/t, converted at 1.1188 USD/EUR | [F] (secondary source), ±10 % | `price_ifo380_usd`, `usd_per_eur` |
| $\varphi_k$ (ETS share) | 1, 0.5 or 0, read from the KG | [F] | Q2, Q9 |
| $\kappa$ (sea-state drag) | 0.02 m⁻² | [H] | `kappa_wave_per_m2` |
| $\lambda_C$ (comfort penalty) | 0 €/h | [H] | `lambda_comf_eur_per_h` |
| $H^{safe}$, $H^{comf}$, $W^{safe}$ | 5 m, 2.5 m, 45 kn | [H] (company policy) | `h_safe_m`, `h_comf_m`, `w_safe_kn` |
| Window tolerance | ±1 h around the published hours | [H] | `window_tol_h` |
| $v^{min}$ | 10 kn | [H] | `v_min_kn` |
| $v^{max}$ | 21.8 kn (service speed, every leg) | [F] | `seed/ship.yaml` |
| $w_i$ (value of an hour ashore) | 0 €/h | [H] | `shore_value_eur_per_h` |
| Tangents $J$ | 12, plus refinement | modelling choice | `schedule.tangents`, `schedule.refine_tangents` |
| Fixed point | at most 3 passes, stop below 0.25 h | modelling choice | `schedule.max_passes`, `schedule.tol_h` |
| DAG step $\Delta$ | 15 min | modelling choice | `dag.step_min` |
| Passengers (tax) | 4 488 | [H] (double-occupancy berths) | `pax_on_board` |

The final arrival at Marseille is not published [NV]; the last leg takes the mean implied speed of the other legs [H] (`itinerary_legs`).

## M0 Floyd-Warshall

**Problem.** Check the port-to-port distance table for inconsistencies. $\delta(i,j)$ is the shortest distance between ports $i$ and $j$, from the NGA Pub. 151 distances **[F]**.

**Method.** The recurrence of the course, over the 18 ports of the seed:

$$\delta^{(r)}(i,j) = \min\bigl(\delta^{(r-1)}(i,j),\ \delta^{(r-1)}(i,r) + \delta^{(r-1)}(r,j)\bigr)$$

It runs on the **published arcs only**. A pair Pub. 151 does not list gets a great-circle value that is only a lower bound, and a shortcut through a lower bound would prove nothing. The output is the list of published pairs longer than a chain of other published legs (`triangle_violations`), a data-quality alert. On the seed there is none (`docs/data-quality.md`).

**Check.** `tests/unit/test_floyd.py` compares it with `networkx` on random graphs. The comparison of the sea graph with Pub. 151 (tolerance ±8 %) is experiment E0, not M0.

## M1 Moore-Dijkstra weather routing

**Problem.** The route of one leg from $p_{k-1}$ to $p_k$ through a weather and regulation field.

**Graph.** $G = (X, U)$ is the sea graph of `src/cruise/data/sea_graph.py`: the ports plus a 0.2° lattice of sea points, each edge usable in both directions. On the seed it has 2,403 nodes (2,385 lattice points and 18 ports) and 17,206 edges (`docs/data-quality.md`, sea-graph entry). Land comes from Natural Earth 1:10m.

**Arc cost** (`arc_cost.py`), for an arc $u$ of length $d_u$ nm flown at the leg's reference speed $\bar v$:

$$c_u = \bigl(p + C_f\,P_{EUA}\,\varphi\bigr)\,\mathrm{SFOC}\,k\,\rho_u\,d_u\,\bar v^{\,n-1} + \lambda_C\,\frac{d_u}{\bar v}\,\mathbf 1[H_u > H^{comf}],\qquad \rho_u = 1 + \kappa H_u^2$$

with $p$ the fuel price, $\varphi$ the ETS share of the leg and $\rho_u$ the sea-state increase of resistance **[H]**. Inside a zone where open-loop scrubbers are banned the arc burns the compliant fuel: the same fuel in `hybrid` mode (the default, the scrubber type is not public [NV]), MGO in `open_loop` mode.

**Hard constraints.** Arcs are **pruned**, not penalised: $H_u(\tau_u) > H_{max}$, $W_u(\tau_u) > W_{max}$ (with $H_{max} = H^{safe} = 5$ m and $W_{max} = 45$ kn by default **[H]**), and arcs inside a no-go zone, which is the Italian marine protected areas plus 2 nm (decree of 2 March 2012, `seed/regulations.yaml`). $H_u$ and $W_u$ are the maximum over the arc's two end nodes at the hour $\tau_u$ the ship passes its tail (a missing value is ignored, an arc with no weather at all is kept).

**Algorithm.** Moore-Dijkstra with the course's $\pi$ labels and a binary heap (`dijkstra.moore_dijkstra`). The cost is $c_u \ge 0$, so the Ch7 proof holds; a negative weight raises an error. The weights depend on the passage hours, which depend on the route: M1 iterates static-weight passes (the hours of pass 1 come from the great circle, those of later passes from the previous tree) up to `routing.max_passes = 3`, and stops when the arcs' weather at the estimated hours equals the weather at the realised hours. **It is a fixed point of static-weight passes, not a time-dependent optimum.** A `NoRoute` is reported, and is not a proof that no route exists (a later-arriving detour may).

**Output.** Geometry, effective length, maximum Hs, hours above $H^{comf}$, zones crossed. `docs/commands.md` has `make route`.

## M1 and M2 fixed point

The speed $\bar v$ M1 needs comes from M2, and M2's fuel coefficients come from M1's route. `schedule.py` alternates the two: M1 at the published speeds, M2 on those routes, M1 again at the M2 speeds and departure hours, and so on, until no hour moves by $\mathrm{tol} = 0.25$ h or after 3 passes. Each sub-problem is solved exactly, but **no global optimum is guaranteed**; the limit is written in the README.

## M2-PL schedule linear program

**Problem.** Given the routes, choose arrival and departure hours at each call, so the sailing time and speed of each leg, to minimise fuel plus carbon cost inside the port windows.

**Variables** (all $\ge 0$, $4m = 24$ of them):

| Variable | Meaning | Unit |
|---|---|---|
| $D_0, \dots, D_{m-1}$ | departure from call $i$ | h |
| $A_1, \dots, A_m$ | arrival at call $i$ | h |
| $t_1, \dots, t_m$ | sailing time of leg $k$ | h |
| $y_1, \dots, y_m$ | propulsion fuel of leg $k$ | t |

**Propulsion fuel.** At constant speed $v = d_k / t$ the energy is $k v^n t$, so

$$f_k(t) = F_k \left(\frac{d_k}{t}\right)^{n-1},\qquad F_k = \sum_{u \in \mu_k} \mathrm{SFOC}\,k\,\rho_u\,d_u,$$

convex and decreasing in $t$. In calm water $\rho_u = 1$ and this is the spec's $\mathrm{SFOC}\,k\,d_k^{\,n}\,t^{1-n}$. $F_k$ is computed from the M1 route (`economics.leg_economics`), so it carries the route's sea state.

**Linearisation (Ch1).** For points $\tau_{k,1}, \dots, \tau_{k,J}$ on $[d_k / v^{max},\ d_k / v^{min}]$, spaced geometrically (equal ratios, uniform error):

$$y_k \ \ge\ f_k(\tau_{k,j}) + f_k'(\tau_{k,j})\,(t_k - \tau_{k,j}),\qquad j = 1, \dots, J,\quad J = 12.$$

The cost increases with $y_k$, so at the optimum $y_k = \max_j(\cdots) \le f_k(t_k)$: the LP **underestimates** the fuel. With `schedule.refine_tangents` on (the default), a tangent is added at each leg's optimal $t_k^*$ and the LP re-solved until no $t_k^*$ moves by $10^{-6}$ h (at most 30 re-solves), so the LP's slope at the optimum, hence every dual, is exact. Every reported KPI is evaluated on the exact $f_k$ (`evaluate_schedule`); the table column `Écart tangentes (%)` is the difference.

**Hotel load.** The total duration is fixed, so slowing down does not reduce the hotel load of a cruise ship; what changes is the cost of where the time is spent. At sea the hotel burn is $h\,t_k$ with $h = \mathrm{SFOC} \cdot P_h$ (2.52 t/h **[C]**) and the leg's $\varphi_k$; at berth it is $h\,(D_i - A_i)$ with the berth's $\varphi_i^{berth}$ (100 % in an EU port, 0 % at La Goulette) and the compliant fuel where the port bans open-loop discharge. Shore power would zero it; none is assumed (`schedule.shore_power_ports: []`, [H]). Both terms are linear.

**Objective.** With $c(\varphi) = p + C_f P_{EUA}\,\varphi$ the cost of a tonne of fuel:

$$\min\ \sum_{k=1}^{m} \Bigl[c^{prop}_k\,y_k + c^{hotel}_k\,h\,t_k\Bigr] + \sum_{i=1}^{m-1} \bigl(c^{berth}_i\,h - w_i\bigr)\,(D_i - A_i)$$

**Constraints** (row names are those of the code, `m2_lp._lp`):

$$\begin{aligned}
D_0 &= T_0, \qquad A_m = T_{end} && \text{rows } \texttt{dep_0},\ \texttt{t_end}\\
A_k &= D_{k-1} + t_k && \texttt{leg_k}\\
d_k / v^{max} &\le t_k \le d_k / v^{min} && \texttt{vmax_k},\ \texttt{vmin_k}\\
a_i^- &\le A_i \le a_i^+,\qquad b_i^- \le D_i \le b_i^+ && \texttt{arr_lo/hi_i},\ \texttt{dep_lo/hi_i}\\
D_i - A_i &\ge s_i^{min} && \texttt{stay_i}\\
y_k &\ge f_k(\tau_{k,j}) + f_k'(\tau_{k,j})(t_k - \tau_{k,j}) && \texttt{tan_k_j}
\end{aligned}$$

The windows are the published hours $\pm 1$ h **[H]** and $s_i^{min}$ is the published stay. With $m = 6$ there are 8 equality rows and 109 inequality rows before refinement **[C]** (72 tangents, 12 speed bounds, 20 window rows, 5 minimum stays).

**Course link.** The windows and minimum stays are "≥" rows with a positive right-hand side, so the slack basis is not feasible: this is the textbook case for Phase I / Big M (Ch6) on a real problem (Ch3, standard form). HiGHS solves it; the hand simplex below checks it.

**Duals (Ch5).** `value_of_hour` reads them from HiGHS (the dual is the opposite of the marginal) and re-solves the LP with the parameter moved by $\pm\delta$, $\delta = 10^{-3}$ h, to bracket them with one-sided differences:

- the dual of `stay_i` is the € cost of one more compulsory hour at call $i$;
- the dual of `t_end` is the saving of one more cruise hour;
- `active_duals` lists every binding window or speed row with the saving per hour of relaxing it. A binding row can carry a zero dual at a degenerate vertex and still cost money when tightened, so rows are chosen by slack, not by the size of the dual.

By the KKT conditions the marginal cost of time equalises across the legs whose speed and window rows are not binding. Moving an hour between two legs changes the cost by $c^{hotel}_k\,h - c^{prop}_k\,(n-1)\,\mathrm{SFOC}\,k\,\bar\rho_k\,v_k^{\,n}$ for leg $k$ (the derivative of $f_k$ is $-(n-1)\,\mathrm{SFOC}\,k\,\bar\rho_k\,v_k^{\,n}$, with $\bar\rho_k = \sum_u \rho_u d_u / d_k$ the length-weighted sea-state factor of the route). So at the optimum

$$c^{prop}_k\,(n-1)\,\mathrm{SFOC}\,k\,\bar\rho_k\,v_k^{\,n}\ -\ c^{hotel}_k\,h \ =\ \lambda \quad\text{on every such leg,}$$

where $c^{prop}_k$ and $c^{hotel}_k$ are the € per tonne of the leg's fuel mixes (both equal $p + C_f P_{EUA}\varphi_k$ when no open-loop-ban zone changes the mix). The hotel term does not drop out, because $c$ depends on $\varphi_k$; spec §4 writes the condition without it. Since the propulsion term $(n-1)\,\mathrm{SFOC}\,k\,\bar\rho_k\,v_k^{\,n}$ (about 3.8 t/h at 14 kn with $\bar\rho_k = 1$ **[C]**) exceeds $h = 2.52$ t/h, the bracket is positive and a lower $\varphi_k$ still needs a higher $v_k$ to reach the same $\lambda$: legs with a lower carbon share (50 % ETS) should sail faster **[C]**. Experiment E4 tests it.

**Geometric reading (Ch2).** Fix the departure from call $i-1$ and the arrival at call $i+1$ at the optimum and let the two sailing times $x = t_i$ and $y = t_{i+1}$ vary, with $A_i = D_{i-1} + x$ and $D_i = A_{i+1} - y$. The speed bounds, the windows of call $i$ and its minimum stay are half-planes in $(x, y)$, and their intersection is a convex polygon. `lp_slice.py` computes it, and E2 writes it as `e2_lp2d`. Around La Goulette on the calm plan (`experiments.lp_slice_call: LGO`) the polygon is a **triangle**, and the M2 optimum, $(37.00, 14.14)$ h at 607529.43 €, is one of its vertices; the other two are $(37.00, 12.14)$ at 615732.35 € and $(39.00, 12.14)$ at 611363.13 € (`docs/experiments.md`, E2). The contours of the figure are the exact total cost, not the LP's tangents, so the picture shows the cost the KPIs report. Three constraints bind at the optimum: the earliest arrival at La Goulette ($x = 37.00$), the earliest departure from it ($y = 14.14$) and its minimum stay ($x + y = 51.14$ **[C]**). Three binding constraints in two dimensions make it a degenerate vertex.

**Hand simplex check (Ch4, Ch6).** `simplex.py` is a two-phase tableau simplex with Bland's rule, written for the course. `make simplex` runs it on the Série 1 LPs (Q10, Q11, Q21) and on the M2 LP of a scenario and compares $z$ with HiGHS. On the cruise LP it confirms the optimal value and strong duality, not each dual: the LP is dual-degenerate, so the two solvers can end at different optimal duals (`docs/commands.md`, Hand simplex (P5b)). HiGHS stays the solver of the pipeline.

**Solver and size.** `scipy.optimize.linprog` with HiGHS. One solve took 0.02 s per scenario in E1, under the 2 s target.

## M2-DAG time-graph shortest path

**Problem.** The same schedule as a shortest path in a graph of (call, hour) nodes. It captures what the LP cannot: the dependence of a leg's cost on its departure hour (weather) and non-convex costs such as the Barcelona cruise-tax step.

**Graph.** For each intermediate call, nodes $(i, \mathrm{arr}, \tau)$ and $(i, \mathrm{dep}, \tau)$ for $\tau$ on the grid of the call's window with step $\Delta = 15$ min, both window ends kept. The departure from Marseille and the final arrival are single nodes. The windows are the same as the LP's.

- **Sail arc** $(i-1, \mathrm{dep}, \tau) \to (i, \mathrm{arr}, \tau')$ when $d_k / (\tau' - \tau) \in [v^{min}, v^{max}]$. Its cost is the exact fuel, hotel and ETS cost of leg $k$ flown in $\tau' - \tau$ hours.
- **Stay arc** $(i, \mathrm{arr}, \tau) \to (i, \mathrm{dep}, \tau'')$ when $\tau'' - \tau \ge s_i^{min}$. Its cost is the berth fuel and ETS cost of the stay, minus $w_i\,(\tau'' - \tau)$, plus the stay tax.

**Properties.** Time increases along every arc, so the graph has **no circuit**. At the default $w_i = 0$ no arc is negative. The stay arcs become **negative** when an hour ashore is valued above the berth cost per hour ($w_i > 0$ large enough; with `--w 5000` **[H]**, 190 of the 567 arcs on `calm`, `docs/data-quality.md`), and then Moore-Dijkstra does not apply; the **rank algorithm** of the course (Ch7: peel the nodes layer by layer, relax in rank order) is exact in $O(|X| + |U|)$. **Bellman-Ford**, as the dynamic programme $\mathrm{OPT}(i, v)$ (Ch8), checks the result and would detect an absorbing circuit; ranks and Bellman-Ford agree on every run (`dag_check.py`). On the calm scenario at $\Delta = 15$ min the graph has 92 nodes and 567 arcs (`docs/commands.md`, M2-DAG (P7)).

**Stay tax.** The Barcelona cruise tax (Llei 2/2026) is 6 € per passenger for a stay of at most 12 h and 4 € above, 4 488 passengers **[H]**. The assignment of the two columns is inferred from the source row `BOE_2026_6642` (`confidence: medium`), so this tax is not a verified tariff. It is a step in the stay duration, which the LP cannot represent.

**Bracketing.** With static weather (every arc keeps the economics of the fixed point) the tangent LP underestimates the continuous optimum and the discretised graph overestimates it:

$$\mathrm{PL}_J \ \le\ \mathrm{OPT} \ \le\ \mathrm{DAG}_\Delta$$

OPT is the exact cost of the refined LP's schedule. The gaps should fall as $J$ grows and $\Delta$ shrinks; E2 sweeps $J \in \{3, 5, 9, 17, 33\}$ and $\Delta \in \{60, 30, 15, 7.5\}$ min.

## Epsilon-constraint Pareto front

**Problem.** Trade the cost $f_1$ (fuel plus ETS) against the satisfaction $f_2$, the total hours ashore $\sum_i (D_i - A_i)$.

**Method (Ch5, Haimes 1971).** Add one row to M2-PL:

$$\min f_1 \quad \text{subject to} \quad \sum_{i=1}^{m-1} (D_i - A_i) \ \ge\ \varepsilon$$

(the row `ashore`). Each $\varepsilon$ is one LP, solved from the hours ashore of the base plan up to the maximum the windows allow (`max_ashore_h`), at `pareto.points = 11` evenly spaced values. **The dual of the `ashore` row is the slope of the front in € per extra hour ashore**, a direct reading of the Ch5 dual; the one-sided differences re-solved at $\varepsilon \pm \delta$ give the check. The routes are the base plan's, re-timed (not re-routed) at each point.

**Comfort.** The bottleneck version, $\max H \le \varepsilon_3$, is handled by arc pruning and M1's shortest paths (polynomial per pass, with the fixed-point caveat of M1): the comfort front re-plans the whole fixed point at each allowed maximum Hs of `pareto.comfort_h_max_m` = 5.0, 4.5, 4.0, 3.5 m **[H]** (company policy), and a value with no M1 route is reported in its row. The cumulative version would be a resource-constrained shortest path, NP-hard in general (Hansen 1980), and is not implemented.

**Weighted sum.** Available through $w_i$ (`make dag --w`, the dashboard's `Valeur d'une heure à terre` slider). It finds only the supported points of the front (Das & Dennis 1997). The default is $w_i = 0$.

## M3 recovery

**Problem.** When a situation arises (a storm on a leg, a closed port, a data conflict on a port), choose a measure that repairs the published plan.

**Options.** The knowledge graph's `Situation → RECOMMENDS → Measure` rules (query Q6) give, for a situation at call $k$, the measures to try. Each measure is turned into an **edited published plan** (an option):

| Measure | Edit |
|---|---|
| `KEEP` | none |
| `DELAY_DEPARTURE` (2, 4, 6 h) | the departure from call $k-1$ moves by the delay, and the hours of call $k$ with it |
| `SHORTEN_STAY` (2, 4 h) | the arrival at call $k$ moves by the reduction |
| `SKIP_CALL` | call $k$ is removed |
| `SUBSTITUTE_CALL` (3 nearest compatible ports) | call $k$'s port is replaced, keeping the slot's hours **[H]** |
| `SWAP_CALLS` | calls $k$ and $k+1$ exchange ports, each keeping its slot's hours **[H]** |

The values are `recovery.delays_h`, `recovery.shorten_h` and `recovery.substitutes` **[H]**; at most 11 options per situation. The compatibility of each port (Q1) and the tax and ETS rows of an edited itinerary (Q11) come from the graph.

**Evaluation.** Each option runs the M1 ↔ M2 fixed point on its legs, then M2-DAG with per-arc safety, the stay taxes and 4 488 passengers. A hard constraint that breaks (no M1 route, no feasible schedule, a speed above $v^{max}$, a closed or incompatible port) makes the option `infaisable`, with the reason printed.

**Choice.** Among the feasible options, lexicographic minimisation of

$$\bigl(\text{alerts},\ \text{calls lost},\ \text{calls changed},\ \text{cost},\ \text{id}\bigr)$$

Safety is the hard tier (feasibility itself). Alerts are the compliance flags (a contradictory draft, an unverifiable daily cap). "Calls lost, then changed" ranks the sold itinerary above euros **[H]**. The result is **exact on the enumerated option set, and only on it.** The full option table is printed so the trade-offs stay visible. The cost includes the stay tax, and at the default $w_i = 0$ an hour ashore lost to a measure costs nothing: the storm choice moves from « Réduire l'escale de BCN de 4 h » to « de 2 h » between 3000 and 3500 €/h and to « Retarder de 2 h » between 6000 and 8000 €/h (`docs/experiments.md`, E6). `make recover` writes no run to the graph.

## Differences from spec §4

| Model | Spec §4 | Code |
|---|---|---|
| M0 | Floyd on a completed matrix of 12 nodes | Floyd on the published (Pub. 151) arcs of the 18 seeded ports only; the output is the triangle-inequality alert, none found |
| M1 | Graph from SeaRoute/MARNET plus a 0.5° offshore grid | A 0.2° sea lattice with port links; SeaRoute/MARNET is not used (licence [NV]) |
| M1 | Comfort term $\lambda_C > 0$ | $\lambda_C = 0$ [H]; comfort enters through $H_{max}$ (the ε₃ of the comfort front) |
| M2-PL | $A_m \le T_{end}$ | $A_m = T_{end}$ (equality row `t_end`) |
| M2-PL | $v^{max}_k$ reduced by weather and zone | $v^{max}$ is the service speed on every leg; weather acts through M1's pruning and the DAG's per-arc safety |
| M2-PL | $J = 12$ tangents | $J = 12$ geometric tangents plus refinement at the optimum |
| M2-PL | About 30 variables | $4m = 24$ variables |
| M2-PL | $w_i$ replaced by the ε-constraint in the main results | $w_i = 0$ by default; the ε-constraint adds the `ashore` row |
| M2-DAG | "M1 re-run per departure slot" | M1 is not re-run: each leg keeps its fixed-point route and is re-flown at each slot (weather and limits re-read, an unsafe arc pruned) |
| M2-DAG | A few thousand arcs | 92 nodes and 567 arcs on `calm` at $\Delta = 15$ min |
| M2-DAG | Stay arc cost $-w_i(\tau''-\tau)$, hence negative arcs; sail arc cost fuel plus ETS | A stay arc costs berth fuel plus ETS, minus $w_i\,(\tau''-\tau)$, plus the tax, and a sail arc also carries the hotel burn at sea (`m2_dag.py`). With the default $w_i = 0$ no arc is negative; they appear only when $w_i$ is set large (`--w 5000` **[H]**: 190 of 567 arcs) |
| Zones | The cetacean speed advice (Pelagos, PSSA) as a soft constraint of a scenario | Not implemented: `speed_advice_kn` stays in the seed and the PSSA is only an alert zone |
| M3 | "Retarder (élargir la fenêtre)" | A shift of the published hours, not a widened window |
| M3 | Lexicographic choice or ε-constraint | Lexicographic only; one situation at a time; the Palma daily cap is an alert, not a filter; no `GROUNDED_IN` edge (no seeded regulation grounds H_safe, a closure or a data conflict) |
| M3 | Choice « sécurité > conformité > coût/satisfaction » | Safety is the feasibility status, then alerts, then **calls lost, then calls changed**, then cost; there is no satisfaction term (`recovery.ranked`) |

`docs/commands.md` records the same deviations next to the measurements (M2-DAG, deviation D3; M3, deviations from the spec).
