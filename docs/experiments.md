# Validation experiments E0–E6 (P10)

The experiments of spec §9.1, run from one command. Every measured number below comes from this run's `outputs/experiments/e<N>.md` and CSV files or from its log; a number computed here from printed values is marked **[C]**. Input values (sweep grids, H_max, the ±20 % perturbations, the spec's calibration constants) come from `conf/config.yaml`, the seed or the spec and keep their labels. Tables are copied from `e<N>.md` (two decimals; a NaN cell shows as "—") and keep their French headers.

## Run

- **Date:** 2026-12-20 (re-run for P11).
- **Code:** branch `p11-poster`, with the P11 Task 1 changes (figure JSON, map titles, E5 zone and net alerts). Neo4j already seeded (no `make seed`); the experiments read the graph and write nothing to it. Hybrid scrubber; sweep values from the `experiments:` block of `conf/config.yaml`.
- **Command:** `make up`, then `make experiments 2>&1 | tee outputs/experiments_run.log`. Exit 0.
- **Total time:** 104 s wall for the `make` call (`time`, container start included). The per-experiment lines sum to 97.5 s **[C]**.

| Experiment | Time (s) |
|---|---|
| E0 | 2.8 |
| E1 | 5.5 |
| E2 | 0.2 |
| E3 | 12.0 |
| E4 | 1.6 |
| E5 | 8.0 |
| E6 | 67.4 |

One run each, not benchmarks. E1 and E6 were re-run on 2026-12-26 after adding the tables `arrival_calm` (E1) and `shore_value` (E6), with 5 more M3 runs in E6; their other values did not change. Plans are cached per (scenario, H_max) inside one batch, so an experiment that reuses an earlier plan is faster: E2 took 0.2 s here because E1 had already built both of its plans; run alone it builds the Mistral plan itself (2.5 s in the subset run below).

The E2 files the poster reads (`e2_bracket.csv`, `e2_bracket_calm.*` and the two-leg slice `e2_lp2d.*`) come from a later, separate `make experiments EXP="E2"` run with the code committed as `1c67ea0` (P11 Task 2), so `e2.md` says `Durée : 5.5 s`, not the 0.2 s above; `cmp` finds its `e2_bracket.csv` identical to the batch before P11 (`outputs/experiments_before_p11/`).

**Determinism.** Before this run, the outputs of the previous batch (commit `82750d4`) were copied to `outputs/experiments_before_fix/`. `cmp` finds 18 of the 20 CSV files identical, among them all 14 of E0, E2, E3, E4 and E6 (for those the fixes change failure handling only), and all 12 HTML figures identical. The two that differ change on purpose: `e1_published_safety.csv` (now three scenarios) and `e5_summary.csv` (the zones `Détail`). P11 re-run (`outputs/experiments` copied to `outputs/experiments_before_p11` first, then `make experiments`, exit 0): `cmp` finds every `.csv` and `.html` identical except `e3_routes.html` and `e5_routes_zones.html` (new title, and the zone drawn on the E5 map) and `e5_summary.csv` (new column); each of the 12 figures now has a `.json` next to its `.html`. Earlier checks, on commit `82750d4`: the 20 CSV files were copied aside, then `make experiments EXP="E0 E2 E4"` (exit 0; E0 2.7 s, E2 2.5 s, E4 1.4 s in `outputs/experiments_determinism.log`) rewrote only the files of E0, E2 and E4, and `cmp` found all 10 identical; a second full batch into another folder (`make experiments EXP="--out outputs/experiments_check"`, exit 0, 97 s wall) gave all 20 CSV files and all 12 HTML figures byte-identical to the first run, its `e<N>.md` files differing only in their `Durée` line and E1's LP solve times.

**Outputs** (git-ignored): `outputs/experiments/e<N>.md`, one `e<N>_<table>.csv` per table, one `e<N>_<figure>.html` per figure (offline Plotly, the library inlined, about 4.8 MB each). The run log is `outputs/experiments_run.log`.

**Labels and limits that hold for every experiment.** Labels follow the spec: **[F]** fact, **[H]** hypothesis or assumed value, **[C]** computed, **[NV]** not verified. The fuel model is calibrated without manufacturer data (spec §2.2: no public consumption figure **[NV]**; k **[C]** from the pod power, n = 3 **[H]**, P_h = 12 MW **[H]**, SFOC 0.21 t/MWh **[F analogue]**, measured on another ship). `jul_2025` and `mistral_2025_03` are replays of 2025 weather fields on the 2026 timeline, not observations of this cruise. H_safe, H_comf and W_safe are assumed company policy **[H]**. M1 is a fixed point of static-weight Dijkstra passes, not a time-dependent optimum, and the M1 ↔ M2 decomposition gives no global optimum (spec §3, *pas d'optimum global garanti*). Every result below holds under these assumptions only.

## Summary

| Exp. | Spec hypothesis | This run |
|---|---|---|
| E0 | met | the six legs inside ±8 % of Pub. 151; calm fuel within 0.28 % of §2.2 |
| E1 | **partly met** | time is redistributed between legs, but the gain is −0.92 % of cost and −0.85 % of fuel (calm), below the 1–3.5 % of fuel of the literature; the published plans stay within the limits at their published hours in all three scenarios |
| E2 | met | PL ≤ OPT ≤ DAG on all 22 rows; the gaps shrink as J grows and Δ falls (not at every DAG step) |
| E3 | met in this scenario | arcs pruned, departure delays and M3 measures found; no feasible option or sweep point exceeds its Hs cap |
| E4 | **partly met** | carbon cost rises with the EUA price; one of the two 50 % legs speeds up, the other does not move |
| E5 | met | an incompatible substitute (BCN closure only, 1 of 5), a misestimated ETS cost and 9 missed zone alerts, of which 3 are the no-go crossings and 6 are crossings the full-context plan also makes (net of those: 3) |
| E6 | met for the fuel model only | the M3 storm ranking is identical under all 8 perturbations (Kendall τ = 1.00), but the chosen measure changes when an hour ashore is worth 3500 €/h or more |

## E0 — Calibration

- **Conditions (spec):** « itinéraire réel, météo calme ». **Parameter changed:** none.
- **What runs:** sea-graph shortest distances (0.2° grid) against NGA Pub. 151 **[F]** for every published pair, the six itinerary legs on the unconstrained graph and on the M1 calm route, and the calm fuel burn per day at 15 and 21.8 kn against spec §2.2.
- **Hypothesis (spec §9.1, to test):** « distances graphe ≈ Pub. 151 (±8 %) ; consommation dans l'ordre de grandeur §2.2 ».

Table `legs` (`e0_legs.csv`):

| Paire | Pub. 151 (nm) | Graphe (nm) | Ratio graphe | M1 calme (nm) | Ratio M1 | Dans ±8 % |
|---|---|---|---|---|---|---|
| MRS → BCN | 189.00 | 188.06 | 1.00 | 188.06 | 1.00 | True |
| BCN → LGO | 487.00 | 484.31 | 0.99 | 484.31 | 0.99 | True |
| LGO → PMO | 188.00 | 194.64 | 1.04 | 201.29 | 1.07 | True |
| PMO → NAP | 170.00 | 172.81 | 1.02 | 173.04 | 1.02 | True |
| NAP → LIV | 267.00 | 275.61 | 1.03 | 286.69 | 1.07 | True |
| LIV → MRS | 236.00 | 248.38 | 1.05 | 248.38 | 1.05 | True |

Table `pairs` (`e0_pairs.csv`):

| Paires | Médiane | Min | Max | Hors ±8 % |
|---|---|---|---|---|
| 64 | 1.02 | 0.96 | 2.96 | 9 |

Table `fuel` (`e0_fuel.csv`):

| Vitesse (kn) | Puissance (MW) | Modèle (t/j) | Spec §2.2 (t/j) | Écart (%) |
|---|---|---|---|---|
| 15.00 | 23.08 | 116.32 | 116.00 | 0.28 |
| 21.80 | 46.01 | 231.90 | 232.00 | -0.04 |

**Result: met.** All six legs lie inside ±8 % on the graph (ratios 0.99 to 1.05) and on the M1 calm route (0.99 to 1.07; LGO → PMO and NAP → LIV are longer because M1 routes around the Italian marine protected areas). Over the 64 published pairs the median ratio is 1.02 and 9 pairs fall outside ±8 % (max 2.96), none of them an itinerary leg. The run does not list those 9 pairs (the figure plots every pair); the median, minimum, maximum and count equal those of the sea-graph entry of 2026-11-27 in `docs/data-quality.md`, where Messina dominates (the 0.2° grid and the 1:10m coastline do not resolve the Strait of Messina). Calm fuel: 116.32 t/j at 15 kn (+0.28 %) and 231.90 t/j at 21.8 kn (−0.04 %).

**Conclusion légitime (spec):** « le modèle est plausible, **pas** validé contre la réalité du navire ».

**What E0 does not show.** The fuel check is circular: the §2.2 values (≈ 116 and ≈ 232 t/j) were computed with the same k, n, P_h and SFOC, so E0 shows that the code reproduces the spec's plausibility arithmetic, not that the model matches the ship. The distance check is against Pub. 151, not against tracks the ship sails.

**Figure:** `e0_ratios.html` (graph / Pub. 151 ratio of every pair, the legs highlighted).

## E1 — Published vs optimised

- **Conditions (spec):** « horaires publiés, vitesse constante par leg ». **Parameter changed:** « fenêtres ±1 h, M2 ».
- **What runs:** on `calm`, `jul_2025` and `mistral_2025_03` at H_max = H_safe = 5 m **[H]**, the published plan (published hours, constant speed per leg, on the first-pass M1 routes) against the M2 plan (the M1 ↔ M2 fixed point, LP schedule inside the published windows ±1 h). In each scenario, the published routes re-flown at their published departure hours and speeds against the limits (Hs ≤ 5 m, wind ≤ 45 kn **[H]**). On `calm` also: the ε-constraint front with its dual slope.
- **Hypothesis (spec §9.1, to test):** « gain modeste (littérature : 1–3,5 %) ; redistribution du temps entre legs ».

Table `totals` (`e1_totals.csv`):

| Scénario | Plan | Carburant (t) | CO₂ (t) | Coût carburant (€) | Coût ETS (€) | Coût total (€) | Heures à terre | Écart total (%) | Statut |
|---|---|---|---|---|---|---|---|---|---|
| calm | Publié | 632.49 | 1969.56 | 472894.59 | 140246.65 | 613141.24 | 49.00 | — | ok |
| calm | M2 | 627.09 | 1952.76 | 468860.45 | 138668.98 | 607529.43 | 49.00 | -0.92 | ok |
| jul_2025 | Publié | 635.78 | 1979.82 | 475358.80 | 140978.64 | 616337.44 | 49.00 | — | ok |
| jul_2025 | M2 | 630.54 | 1963.51 | 471441.63 | 139435.19 | 610876.83 | 49.00 | -0.89 | ok |
| mistral_2025_03 | Publié | 650.64 | 2026.09 | 486466.16 | 143659.47 | 630125.62 | 49.00 | — | ok |
| mistral_2025_03 | M2 | 645.32 | 2009.53 | 482491.98 | 142034.18 | 624526.16 | 49.00 | -0.89 | ok |

Table `legs` (`e1_legs.csv`):

| Scénario | Leg | φ ETS | Vitesse publiée (kn) | Vitesse M2 (kn) | Heures de mer publiées | Heures de mer M2 |
|---|---|---|---|---|---|---|
| calm | MRS → BCN | 1.00 | 14.47 | 13.43 | 13.00 | 14.00 |
| calm | BCN → LGO | 0.50 | 12.42 | 13.09 | 39.00 | 37.00 |
| calm | LGO → PMO | 0.50 | 14.38 | 14.24 | 14.00 | 14.14 |
| calm | PMO → NAP | 1.00 | 13.84 | 14.00 | 12.50 | 12.36 |
| calm | NAP → LIV | 1.00 | 17.38 | 15.60 | 16.50 | 18.38 |
| calm | LIV → MRS | 1.00 | 14.78 | 15.60 | 16.80 | 15.92 |
| jul_2025 | MRS → BCN | 1.00 | 14.47 | 13.43 | 13.00 | 14.00 |
| jul_2025 | BCN → LGO | 0.50 | 12.42 | 13.09 | 39.00 | 37.00 |
| jul_2025 | LGO → PMO | 0.50 | 14.38 | 14.23 | 14.00 | 14.15 |
| jul_2025 | PMO → NAP | 1.00 | 13.84 | 14.01 | 12.50 | 12.35 |
| jul_2025 | NAP → LIV | 1.00 | 17.38 | 15.66 | 16.50 | 18.31 |
| jul_2025 | LIV → MRS | 1.00 | 14.79 | 15.53 | 16.80 | 16.00 |
| mistral_2025_03 | MRS → BCN | 1.00 | 14.48 | 13.45 | 13.00 | 14.00 |
| mistral_2025_03 | BCN → LGO | 0.50 | 12.42 | 13.09 | 39.00 | 37.00 |
| mistral_2025_03 | LGO → PMO | 0.50 | 14.39 | 14.06 | 14.00 | 14.33 |
| mistral_2025_03 | PMO → NAP | 1.00 | 13.84 | 14.22 | 12.50 | 12.17 |
| mistral_2025_03 | NAP → LIV | 1.00 | 17.38 | 15.62 | 16.50 | 18.36 |
| mistral_2025_03 | LIV → MRS | 1.00 | 14.79 | 15.58 | 16.80 | 15.94 |

Table `published_safety` (`e1_published_safety.csv`):

| Scénario | Leg | Départ publié (h) | Hs max (m) | Dans les limites |
|---|---|---|---|---|
| calm | MRS → BCN | 0.00 | 0.00 | True |
| calm | BCN → LGO | 23.00 | 0.00 | True |
| calm | LGO → PMO | 72.00 | 0.00 | True |
| calm | PMO → NAP | 95.00 | 0.00 | True |
| calm | NAP → LIV | 117.50 | 0.00 | True |
| calm | LIV → MRS | 144.00 | 0.00 | True |
| jul_2025 | MRS → BCN | 0.00 | 0.88 | True |
| jul_2025 | BCN → LGO | 23.00 | 1.22 | True |
| jul_2025 | LGO → PMO | 72.00 | 0.62 | True |
| jul_2025 | PMO → NAP | 95.00 | 0.40 | True |
| jul_2025 | NAP → LIV | 117.50 | 0.96 | True |
| jul_2025 | LIV → MRS | 144.00 | 1.98 | True |
| mistral_2025_03 | MRS → BCN | 0.00 | 4.28 | True |
| mistral_2025_03 | BCN → LGO | 23.00 | 3.98 | True |
| mistral_2025_03 | LGO → PMO | 72.00 | 2.80 | True |
| mistral_2025_03 | PMO → NAP | 95.00 | 1.02 | True |
| mistral_2025_03 | NAP → LIV | 117.50 | 0.28 | True |
| mistral_2025_03 | LIV → MRS | 144.00 | 0.98 | True |

Table `pareto_calm` (`e1_pareto_calm.csv`):

| ε (h à terre) | Heures à terre | Coût total (€) | Écart au moins cher (€) | Pente duale (€/h) | Diff. finie +δ (€/h) | Diff. finie −δ (€/h) | Hs max (m) | Dans les limites |
|---|---|---|---|---|---|---|---|---|
| 49.00 | 49.00 | 607529.43 | 0.00 | 3180.39 | 3180.46 | 0.00 | 0.00 | True |
| 50.00 | 50.00 | 610914.12 | 3384.69 | 3555.35 | 3555.43 | 3555.20 | 0.00 | True |
| 51.00 | 51.00 | 614621.60 | 7092.17 | 3864.79 | 3865.13 | 3864.79 | 0.00 | True |
| 52.00 | 52.00 | 618660.86 | 11131.43 | 4290.92 | 4290.92 | 4290.92 | 0.00 | True |
| 53.00 | 53.00 | 623411.73 | 15882.30 | 5050.15 | 5050.29 | 5049.93 | 0.00 | True |
| 54.00 | 54.00 | 628666.53 | 21137.10 | 5430.18 | 5430.30 | 5430.16 | 0.00 | True |
| 55.00 | 55.00 | 634261.68 | 26732.25 | 5791.70 | 5792.17 | 5791.68 | 0.00 | True |
| 56.00 | 56.00 | 640273.19 | 32743.75 | 6273.88 | 6273.88 | 6273.03 | 0.00 | True |
| 57.00 | 57.00 | 647085.02 | 39555.58 | 7434.79 | 7434.79 | 7434.79 | 0.00 | True |
| 58.00 | 58.00 | 655254.77 | 47725.34 | 8968.61 | 8968.61 | 8968.61 | 0.00 | True |
| 59.00 | 59.00 | 665172.50 | 57643.06 | 10955.10 | — | 10955.10 | 0.00 | True |

Table `arrival_calm` (`e1_arrival_calm.csv`), first row the plan's own final arrival, then other hours **[H]** with the routes kept:

| Arrivée finale (h) | Vitesse publiée du dernier leg (kn) | Coût publié (€) | Coût M2 (€) | Écart total (%) | Écart carburant (%) | Statut |
|---|---|---|---|---|---|---|
| 160.80 | 14.78 | 613141.24 | 607529.43 | -0.92 | -0.85 | ok |
| 155.50 | 21.60 | 643047.96 | 632359.68 | -1.66 | -1.56 | ok |
| 157.00 | 19.11 | 629078.54 | 622150.88 | -1.10 | -1.03 | ok |
| 158.00 | 17.74 | 622817.65 | 617411.39 | -0.87 | -0.81 | ok |
| 159.00 | 16.56 | 618267.28 | 613372.48 | -0.79 | -0.74 | ok |
| 160.00 | 15.52 | 615013.49 | 609918.32 | -0.83 | -0.77 | ok |
| 162.00 | 13.80 | 611291.84 | 604729.20 | -1.07 | -1.00 | ok |
| 163.00 | 13.07 | 610447.17 | 603260.68 | -1.18 | -1.10 | ok |
| 165.00 | 11.83 | 610171.27 | 602073.61 | -1.33 | -1.24 | ok |

**Result: partly met.**
- **The gain is below the literature range.** M2 lowers the total cost by 0.92 % on `calm` (613141.24 → 607529.43 €), 0.89 % on `jul_2025` and 0.89 % on `mistral_2025_03`. "Gain modeste" holds, but the size is under the 1–3.5 % the spec quotes from the literature: that part of the hypothesis is not met. The literature range is about fuel, which falls by 0.85 % on `calm`, from 632.49 to 627.09 t (CO₂ from 1969.56 to 1952.76 t).
- **Time is redistributed between legs, as expected.** Hours ashore stay at 49.00 and M2 moves sea time: on `calm`, MRS → BCN 13.00 → 14.00 h, BCN → LGO 39.00 → 37.00 h, NAP → LIV 16.50 → 18.38 h, LIV → MRS 16.80 → 15.92 h. The fast published NAP → LIV leg (17.38 kn) drops to 15.60 kn, the speed M2 also gives LIV → MRS. The three scenarios redistribute in the same way.
- **The published plans are within the limits at their published hours, in all three scenarios.** Each published route re-flown at its published departure hour and speed is `Dans les limites` on all 18 legs, so the totals `Statut` stays `ok` (no « publié hors limites ») and the three published costs are costs of plans inside the limits. The highest Hs met is 4.28 m on the Mistral MRS → BCN leg (3.98 m on BCN → LGO), 1.98 m on `jul_2025` (LIV → MRS) and 0.00 m on `calm`.
- **LP solve time:** 0.02 s per scenario (notes of `e1.md`), under the spec §9.2 target of 2 s.
- **Pareto front (`calm`):** from 49 to 59 h ashore the total cost rises from 607529.43 to 665172.50 € and the dual slope from 3180.39 to 10955.10 €/h. The dual agrees with the finite differences, e.g. at 54 h 5430.18 €/h against +δ 5430.30 and −δ 5430.16. At 49 h the −δ difference is 0.00 (49 h is the base plan's own hours ashore, so lowering ε frees nothing); at 59 h +δ is "—" (no feasible plan beyond).

**Conclusion légitime (spec):** « gain **sous les hypothèses du modèle** ».

**What E1 does not show.**
- The size of the gain depends on the uncalibrated fuel model: under the E6 perturbations it ranges from −0.60 % to −1.15 %.
- The final arrival at Marseille is not published **[NV]**. It is set 160.80 h after departure, from the mean published speed of the other legs **[H]**, so the last leg of the "published" plan is partly assumed. Between 155.5 and 165 h the gain ranges from −0.79 to −1.66 % (table `arrival_calm`): its sign holds, its size does not.
- The published Mistral plan is within the limits because H_safe is 5 m **[H]**: its MRS → BCN leg meets 4.28 m, above the 4.2 and 4.0 m values of the E3 sweep **[H]**, so under either of those caps that leg would be out of the limits. On `calm` (Hs 0 everywhere) the check cannot fail. The table prints Hs only; `Dans les limites` also checks the wind, whose maximum is not printed.
- Hours ashore are equal on both sides because an hour ashore is worth 0 € in the objective (seed `shore_value_eur_per_h` **[H]**); the front is the only place where time ashore is traded against cost.

**Figures:** `e1_pareto_calm.html` (**poster: Pareto with the dual slope**), `e1_speeds_calm.html`, `e1_speeds_jul_2025.html`, `e1_speeds_mistral_2025_03.html` (speed per leg, published vs M2).

## E2 — Bracketing PL ≤ OPT ≤ DAG

- **Conditions (spec):** « météo statique ». **Parameter changed:** « J tangentes, pas Δ ».
- **What runs:** `m2_dag.bracket` on the `calm` and `mistral_2025_03` fixed points, with static slots (each leg's economics are those of the fixed point, not re-read per slot), J ∈ {3, 5, 9, 17, 33} tangents and Δ ∈ {60, 30, 15, 7.5} min (config `dag.bracket_tangents`, `dag.bracket_steps_min`). OPT is the exact cost of the refined LP.
- **Hypothesis (spec §9.1, to test):** « PL ≤ OPT ≤ DAG, écart → 0 ».

Table `bracket` (`e2_bracket.csv`):

| Scénario | Méthode | Paramètre | Coût (€) | Écart à OPT (€) | Écart relatif | Encadrement vérifié |
|---|---|---|---|---|---|---|
| calm | PL tangentes | J = 3 | 602932.83 | -4596.60 | -0.01 | True |
| calm | PL tangentes | J = 5 | 605037.46 | -2491.98 | -0.00 | True |
| calm | PL tangentes | J = 9 | 606601.88 | -927.55 | -0.00 | True |
| calm | PL tangentes | J = 17 | 607395.81 | -133.62 | -0.00 | True |
| calm | PL tangentes | J = 33 | 607505.15 | -24.28 | -0.00 | True |
| calm | PL affiné | J = 12 + affinage | 607529.43 | -0.00 | -0.00 | True |
| calm | OPT | coût exact du PL affiné | 607529.43 | 0.00 | 0.00 | True |
| calm | DAG | Δ = 60 min | 607559.44 | 30.01 | 0.00 | True |
| calm | DAG | Δ = 30 min | 607559.44 | 30.01 | 0.00 | True |
| calm | DAG | Δ = 15 min | 607554.20 | 24.76 | 0.00 | True |
| calm | DAG | Δ = 7.5 min | 607529.58 | 0.14 | 0.00 | True |
| mistral_2025_03 | PL tangentes | J = 3 | 618676.00 | -5850.16 | -0.01 | True |
| mistral_2025_03 | PL tangentes | J = 5 | 621693.64 | -2832.52 | -0.00 | True |
| mistral_2025_03 | PL tangentes | J = 9 | 623567.54 | -958.62 | -0.00 | True |
| mistral_2025_03 | PL tangentes | J = 17 | 624371.71 | -154.45 | -0.00 | True |
| mistral_2025_03 | PL tangentes | J = 33 | 624498.80 | -27.36 | -0.00 | True |
| mistral_2025_03 | PL affiné | J = 12 + affinage | 624526.16 | -0.00 | -0.00 | True |
| mistral_2025_03 | OPT | coût exact du PL affiné | 624526.16 | 0.00 | 0.00 | True |
| mistral_2025_03 | DAG | Δ = 60 min | 624643.50 | 117.34 | 0.00 | True |
| mistral_2025_03 | DAG | Δ = 30 min | 624571.13 | 44.96 | 0.00 | True |
| mistral_2025_03 | DAG | Δ = 15 min | 624543.19 | 17.03 | 0.00 | True |
| mistral_2025_03 | DAG | Δ = 7.5 min | 624528.18 | 2.01 | 0.00 | True |

**Result: met.** `Encadrement vérifié` is True on all 22 rows. The tangent LP gap to OPT shrinks with J, on `calm` from −4596.60 € (J = 3) to −24.28 € (J = 33), on Mistral from −5850.16 to −27.36 €. The DAG gap falls with Δ to 0.14 € (`calm`) and 2.01 € (Mistral) at 7.5 min, though not at every halving: on `calm` Δ = 60 and 30 min give the same 30.01 €. The `Écart relatif` column is a fraction rounded to two decimals in `e2.md`; in the CSV (rounded here) the largest gaps are −0.00757 (`calm`, J = 3) and −0.00937 (Mistral, J = 3). The `calm` rows equal the E2 table of `docs/commands.md` (M2-DAG section, P7), and the Mistral Δ = 15 min gap (17.03 €) equals the one in the P8 entry of `docs/data-quality.md`.

**Conclusion légitime (spec):** « cohérence mathématique des deux méthodes ».

**What E2 does not show.** OPT is optimal for the LP on the fixed point's routes, not for the cruise (M1 is not a global optimum). The slots are static: with per-arc re-flying, the main `make dag` run has a different DAG − LP gap (`docs/commands.md`, M2-DAG section).

**Coupe à 2 legs (Ch2).** Table `lp2d` (`e2_lp2d.csv`) and figure `e2_lp2d.html` (**poster: lecture géométrique**) slice the `calm` M2 problem around La Goulette (config `experiments.lp_slice_call: LGO`, `lp_slice_grid: 81`). The departure from BCN and the arrival at PMO are fixed at the M2 optimum; the two sailing times t BCN → LGO and t LGO → PMO vary, and the speed bounds, the LGO windows and the minimum stay cut out a convex polygon. The contours are the exact total cost (`evaluate_schedule`), not the LP's tangents. Measured (`e2_lp2d.csv`, hours and € rounded here): the polygon is a triangle with vertices (37.00, 12.14) at 615732.35 €, (39.00, 12.14) at 611363.13 € and (37.00, 14.14) at 607529.43 €. The M2 optimum (37.00, 14.14) at 607529.43 € is the third vertex, and the minimum of the 81 × 81 grid lies at that vertex too: the two points differ by 1.2e-11 h (0 h on the first axis), and their costs agree to the cent. Three constraints of the slice (`lp_slice.py`) bind at that vertex: the earliest LGO arrival (x = 37.00 h, the lower end of the LGO arrival window less the fixed BCN departure), the earliest LGO departure (y = 14.14 h, the fixed PMO arrival less the lower end of the LGO departure window) and the minimum LGO stay (x + y = 51.14 h **[C]**). Three binding constraints in two dimensions make it a degenerate vertex.

**What the slice does not show.** It is one slice of one calm schedule: only two sailing times vary and the other hours stay at the M2 optimum, so it says nothing about the other legs or calls, nor about the Mistral plan. The contours use the exact fuel curve, so the picture is the cost the KPIs report, not the polyhedron of the LP, whose objective is piecewise linear through the tangents.

**Figures:** `e2_bracket_calm.html` (**poster: PL/DAG bracketing**), `e2_bracket_mistral_2025_03.html` (gap to OPT per J and Δ), `e2_lp2d.html` (**poster: lecture géométrique**, two-leg slice around LGO).

## E3 — Storm (Mistral replay)

- **Conditions (spec):** « itinéraire réel ». **Parameter changed:** « météo de tempête sur Marseille → Barcelone ».
- **What runs:** on `mistral_2025_03`, (a) the full M1 ↔ M2 fixed point at each H_max of the sweep [5.0, 4.5, 4.2, 4.0, 3.8, 3.5] m **[H]**; (b) M3 recovery of the `STORM_LEG` situation at H_max = 4.0 m, a sensitivity value **[H]**, not a company limit (no regulation fixes an Hs limit, spec §2.4); (c) a map of the published route and the chosen option's route.
- **Hypothesis (spec §9.1, to test):** « élagage d'arcs ; contournement, décalage du départ (DAG) ou mesure M3 ; aucune violation de H^safe ».

Table `h_max_sweep` (`e3_h_max_sweep.csv`):

| Hs max autorisée (m) | Hs max rencontrée (m) | Heures au-dessus de H_comf | Coût total (€) | Écart au moins contraint (€) | Convergé | Statut |
|---|---|---|---|---|---|---|
| 5.00 | 4.28 | 45.49 | 624526.16 | 0.00 | True | faisable |
| 4.50 | 4.28 | 45.49 | 624526.16 | 0.00 | True | faisable |
| 4.20 | 4.14 | 45.59 | 626446.92 | 1920.76 | True | faisable |
| 4.00 | — | — | — | — | False | aucune route M1 : passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN dans le scénario mistral_2025_03 avec Hs ≤ 4.0 m et vent ≤ 45.0 kn (passe M1 2) |
| 3.80 | — | — | — | — | False | aucune route M1 : passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN dans le scénario mistral_2025_03 avec Hs ≤ 3.8 m et vent ≤ 45.0 kn (passe M1 1) |
| 3.50 | — | — | — | — | False | aucune route M1 : passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN dans le scénario mistral_2025_03 avec Hs ≤ 3.5 m et vent ≤ 45.0 kn (passe M1 1) |

Table `options` (`e3_options.csv`):

| Situation | Option | Mesure | Statut | Motif | Alertes conformité | Escales perdues | Escales changées | Coût (€) | dont taxe (€) | Carburant (t) | CO₂ (t) | Distance (nm) | Heures à terre | Hs max (m) | Exposition (h) | Retard max (h) | Arcs élagués | Choix |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| STORM_LEG | STORM_LEG:BCN:KEEP | Conserver le plan | infaisable | passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN dans le scénario mistral_2025_03 avec Hs ≤ 4.0 m et vent ≤ 45.0 kn (passe M1 2) | LGO : tirant d'eau contradictoire selon les sources | 0 | 0 | — | — | — | — | — | — | — | — | — | 0 |  |
| STORM_LEG | STORM_LEG:BCN:DELAY_DEPARTURE:2h | Retarder de 2 h le départ de MRS | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 0 | 658858.62 | 26928.00 | 653.11 | 2033.77 | 1595.57 | 49.00 | 3.96 | 37.43 | 3.00 | 5 |  |
| STORM_LEG | STORM_LEG:BCN:DELAY_DEPARTURE:4h | Retarder de 4 h le départ de MRS | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 0 | 662206.78 | 26928.00 | 656.78 | 2045.20 | 1595.64 | 49.00 | 4.00 | 36.40 | 4.75 | 0 |  |
| STORM_LEG | STORM_LEG:BCN:DELAY_DEPARTURE:6h | Retarder de 6 h le départ de MRS | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 0 | 666550.64 | 26928.00 | 661.61 | 2060.26 | 1596.42 | 49.00 | 3.96 | 33.87 | 6.75 | 2 |  |
| STORM_LEG | STORM_LEG:BCN:SHORTEN_STAY:2h | Réduire l'escale de BCN de 2 h | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 0 | 647501.69 | 26928.00 | 641.41 | 1997.36 | 1591.17 | 47.00 | 3.98 | 47.24 | 2.75 | 23 |  |
| STORM_LEG | STORM_LEG:BCN:SHORTEN_STAY:4h | Réduire l'escale de BCN de 4 h | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 0 | 640913.66 | 26928.00 | 634.83 | 1976.86 | 1591.17 | 45.00 | 3.96 | 50.53 | 3.25 | 23 | ✓ |
| STORM_LEG | STORM_LEG:BCN:SKIP_CALL | Sauter BCN | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 1 | 0 | 594519.79 | 0.00 | 637.12 | 1983.98 | 1381.76 | 68.60 | 3.94 | 34.32 | 0.75 | 0 |  |
| STORM_LEG | STORM_LEG:BCN:SUBSTITUTE_CALL:PMI | Substituer BCN par PMI | infaisable | passe 1 du point fixe M1 ↔ M2 : trajet 1 (MRS → PMI) : 307.2 nm demandent 14.09 h à 21.8 kn, ses fenêtres en laissent au plus 14.00 h | PMI : plafond de 3 navires/jour non vérifiable ; LGO : tirant d'eau contradictoire selon les sources | 0 | 1 | — | — | — | — | — | — | — | — | — | 0 |  |
| STORM_LEG | STORM_LEG:BCN:SUBSTITUTE_CALL:AJA | Substituer BCN par AJA | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 1 | 588849.64 | 0.00 | 605.20 | 1884.59 | 1472.80 | 49.00 | 3.04 | 23.28 | 1.00 | 0 |  |
| STORM_LEG | STORM_LEG:BCN:SUBSTITUTE_CALL:GOA | Substituer BCN par GOA | faisable |  | LGO : tirant d'eau contradictoire selon les sources | 0 | 1 | 618685.67 | 0.00 | 637.94 | 1986.54 | 1588.96 | 49.00 | 2.86 | 15.14 | 1.00 | 0 |  |
| STORM_LEG | STORM_LEG:BCN:SWAP_CALLS | Permuter BCN et LGO | infaisable | passe 1 du point fixe M1 ↔ M2 : trajet 1 (MRS → LGO) : 530.6 nm demandent 24.34 h à 21.8 kn, ses fenêtres en laissent au plus 14.00 h | LGO : tirant d'eau contradictoire selon les sources | 0 | 2 | — | — | — | — | — | — | — | — | — | 0 |  |

Table `choice` (`e3_choice.csv`):

| Situation | Port | Mesure choisie | Coût total (€) | Hs max (m) | Exposition (h) | Retard max (h) |
|---|---|---|---|---|---|---|
| STORM_LEG | BCN | Réduire l'escale de BCN de 4 h | 640913.66 | 3.96 | 50.53 | 3.25 |

**Result: met in this scenario.**
- **Sweep.** At 5.0 and 4.5 m nothing changes (Hs met 4.28 m, 624526.16 €). At 4.2 m the plan keeps Hs to 4.14 m for 1920.76 € more. At 4.0, 3.8 and 3.5 m M1 finds no route MRS → BCN; each row names that leg and the batch goes on. A NoRoute is not a proof of infeasibility: M1 prunes arcs at estimated passage hours (`docs/data-quality.md`, M1 entry).
- **M3 at 4.0 m.** `STORM_LEG` at BCN, 11 options: 8 `faisable`, 3 `infaisable` (KEEP by the same NoRoute; PMI and the BCN ↔ LGO swap because the inherited slot hours **[H]** would need more than 21.8 kn). The departure delays of 2, 4 and 6 h are feasible (the DAG shift of the hypothesis), with 5, 0 and 2 arcs pruned; both stay reductions prune 23 arcs. Chosen: « Réduire l'escale de BCN de 4 h », 640913.66 € (of which 26928.00 € stay tax), Hs max 3.96 m, 50.53 h above H_comf, 3.25 h max lateness.
- **Safety.** Every feasible option has Hs max ≤ 4.00 m and every feasible sweep point stays under its cap, so nothing exceeds H_max, a fortiori H_safe = 5 m.
- The options and the choice are the same as in the P8 `make recover` run (`docs/commands.md`, M3 section).

**Conclusion légitime (spec):** « valeur de la prise en compte de la météo **dans ce scénario** ».

**What E3 does not show.**
- The storm situation appears only below the default limit: in the sweep M1 finds no route MRS → BCN at 4.0, 3.8 and 3.5 m and finds one at 4.2, 4.5 and 5.0 m; at the default 5 m the published plan stays feasible (sweep row 5.00). M3 runs at the assumed 4.0 m.
- The weather is a replay of 2025 fields, not the cruise's weather, and the result covers one storm on one leg.
- The chosen option is the most exposed feasible one (50.53 h above H_comf = 2.5 m **[H]**; GOA 15.14 h): the lexicographic rule ranks calls kept and euros above exposure **[H]**, and exposure is only reported.
- The option `Coût (€)` is the DAG exact cost plus the stay tax; the sweep's `Coût total (€)` is the M2-PL plan without tax. The two columns are not comparable.
- The sweep table has no route length, so the detour behind the lower Hs at 4.2 m is not measured here.

**Figure:** `e3_routes.html` (**poster: the map**; published route and chosen option's route, ports; titled « E3 — Tempête (Mistral rejoué) : route publiée et mesure retenue », no Hs field).

## E4 — Regulation

- **Conditions (spec):** « itinéraire réel ». **Parameter changed:** « P_EUA ∈ [0,150], phase-in 2024 vs 2026, φ = 50 % Tunisie ».
- **What runs:** an EUA price sweep from 0 to 150 €/t in steps of 15 on `calm` and on `mistral_2025_03`, re-solving only the LP with the plan's tangents (routes fixed, as the dashboard slider does), the binding rows' duals on `calm`, and the full fixed-point plan on `calm` for the phase-in years 2024 and 2026. Hybrid scrubbers only.
- **Hypothesis (spec §9.1, to test):** « vitesses plus élevées sur les legs à 50 % (KKT §4) ; coût carbone croissant ».

Totals, `calm` (`e4_totals_calm.csv`):

| EUA (€/t) | Carburant (t) | Coût ETS (€) | Coût total (€) | Heures à terre |
|---|---|---|---|---|
| 0.00 | 627.08 | 0.00 | 468852.39 | 49.00 |
| 15.00 | 627.08 | 23115.36 | 491967.75 | 49.00 |
| 30.00 | 627.08 | 46230.72 | 515083.11 | 49.00 |
| 45.00 | 627.08 | 69346.08 | 538198.47 | 49.00 |
| 60.00 | 627.08 | 92449.43 | 561305.67 | 49.00 |
| 75.00 | 627.09 | 115559.57 | 584417.76 | 49.00 |
| 90.00 | 627.09 | 138668.98 | 607529.43 | 49.00 |
| 105.00 | 627.10 | 161776.60 | 630640.81 | 49.00 |
| 120.00 | 627.10 | 184887.54 | 653751.75 | 49.00 |
| 135.00 | 627.10 | 207997.16 | 676862.53 | 49.00 |
| 150.00 | 627.12 | 231094.85 | 699974.41 | 49.00 |

Totals, `mistral_2025_03` (`e4_totals_mistral_2025_03.csv`):

| EUA (€/t) | Carburant (t) | Coût ETS (€) | Coût total (€) | Heures à terre |
|---|---|---|---|---|
| 0.00 | 645.31 | 0.00 | 482482.49 | 49.00 |
| 15.00 | 645.31 | 23678.30 | 506160.79 | 49.00 |
| 30.00 | 645.31 | 47356.59 | 529839.08 | 49.00 |
| 45.00 | 645.31 | 71034.89 | 553517.38 | 49.00 |
| 60.00 | 645.32 | 94693.71 | 577180.43 | 49.00 |
| 75.00 | 645.32 | 118365.49 | 600853.61 | 49.00 |
| 90.00 | 645.32 | 142034.18 | 624526.16 | 49.00 |
| 105.00 | 645.33 | 165704.21 | 648198.31 | 49.00 |
| 120.00 | 645.34 | 189368.47 | 671870.25 | 49.00 |
| 135.00 | 645.34 | 213039.53 | 695541.31 | 49.00 |
| 150.00 | 645.34 | 236710.54 | 719212.37 | 49.00 |

Speeds per leg, `calm` (`e4_speeds_calm.csv`), extract at EUA 0, 90 and 150 €/t (every price in `e4.md`):

| EUA (€/t) | Leg | φ ETS | Vitesse (kn) |
|---|---|---|---|
| 0.00 | MRS → BCN | 1.00 | 13.43 |
| 0.00 | BCN → LGO | 0.50 | 13.09 |
| 0.00 | LGO → PMO | 0.50 | 14.11 |
| 0.00 | PMO → NAP | 1.00 | 14.15 |
| 0.00 | NAP → LIV | 1.00 | 15.60 |
| 0.00 | LIV → MRS | 1.00 | 15.60 |
| 90.00 | MRS → BCN | 1.00 | 13.43 |
| 90.00 | BCN → LGO | 0.50 | 13.09 |
| 90.00 | LGO → PMO | 0.50 | 14.24 |
| 90.00 | PMO → NAP | 1.00 | 14.00 |
| 90.00 | NAP → LIV | 1.00 | 15.60 |
| 90.00 | LIV → MRS | 1.00 | 15.60 |
| 150.00 | MRS → BCN | 1.00 | 13.43 |
| 150.00 | BCN → LGO | 0.50 | 13.09 |
| 150.00 | LGO → PMO | 0.50 | 14.33 |
| 150.00 | PMO → NAP | 1.00 | 13.89 |
| 150.00 | NAP → LIV | 1.00 | 15.60 |
| 150.00 | LIV → MRS | 1.00 | 15.60 |

Speeds per leg, `mistral_2025_03` (`e4_speeds_mistral_2025_03.csv`), same extract:

| EUA (€/t) | Leg | φ ETS | Vitesse (kn) |
|---|---|---|---|
| 0.00 | MRS → BCN | 1.00 | 13.45 |
| 0.00 | BCN → LGO | 0.50 | 13.09 |
| 0.00 | LGO → PMO | 0.50 | 13.89 |
| 0.00 | PMO → NAP | 1.00 | 14.42 |
| 0.00 | NAP → LIV | 1.00 | 15.62 |
| 0.00 | LIV → MRS | 1.00 | 15.58 |
| 90.00 | MRS → BCN | 1.00 | 13.45 |
| 90.00 | BCN → LGO | 0.50 | 13.09 |
| 90.00 | LGO → PMO | 0.50 | 14.06 |
| 90.00 | PMO → NAP | 1.00 | 14.22 |
| 90.00 | NAP → LIV | 1.00 | 15.62 |
| 90.00 | LIV → MRS | 1.00 | 15.58 |
| 150.00 | MRS → BCN | 1.00 | 13.45 |
| 150.00 | BCN → LGO | 0.50 | 13.09 |
| 150.00 | LGO → PMO | 0.50 | 14.10 |
| 150.00 | PMO → NAP | 1.00 | 14.17 |
| 150.00 | NAP → LIV | 1.00 | 15.62 |
| 150.00 | LIV → MRS | 1.00 | 15.58 |

Duals of the binding rows, `calm` (`e4_duals_calm.csv`), same extract:

| EUA (€/t) | Contrainte | Dual (€/h) |
|---|---|---|
| 0.00 | arr_lo_2 | 635.66 |
| 0.00 | arr_lo_4 | 0.00 |
| 0.00 | arr_hi_1 | 186.88 |
| 0.00 | dep_lo_2 | 0.00 |
| 0.00 | dep_lo_4 | 965.86 |
| 0.00 | dep_hi_1 | 0.00 |
| 90.00 | arr_lo_2 | 788.21 |
| 90.00 | arr_lo_4 | 0.00 |
| 90.00 | arr_hi_1 | 337.12 |
| 90.00 | dep_lo_2 | 0.00 |
| 90.00 | dep_lo_4 | 1493.80 |
| 90.00 | dep_hi_1 | 0.00 |
| 150.00 | arr_lo_2 | 909.08 |
| 150.00 | arr_lo_4 | 0.00 |
| 150.00 | arr_hi_1 | 437.28 |
| 150.00 | dep_lo_2 | 0.00 |
| 150.00 | dep_lo_4 | 1826.60 |
| 150.00 | dep_hi_1 | 0.00 |

Phase-in years, `calm` (`e4_phase_in.csv`):

| Année | φ par leg | Coût ETS (€) | Coût total (€) | Carburant (t) | Statut |
|---|---|---|---|---|---|
| 2024 | 0.4 / 0.2 / 0.2 / 0.4 / 0.4 / 0.4 | 55471.48 | 524325.36 | 627.08 |  |
| 2026 | 1.0 / 0.5 / 0.5 / 1.0 / 1.0 / 1.0 | 138668.98 | 607529.43 | 627.09 |  |

**Result: partly met.**
- **Carbon cost rises with the price: met.** On `calm` the ETS cost goes from 0.00 to 231094.85 € and the total from 468852.39 to 699974.41 €; on Mistral the ETS cost reaches 236710.54 €. Fuel hardly moves (627.08 to 627.12 t on `calm`).
- **Higher speeds on the 50 % legs: partly met.** As the price rises, LGO → PMO (φ = 0.50) speeds up from 14.11 to 14.33 kn on `calm` (13.89 to 14.10 kn on Mistral) and the next leg, PMO → NAP (φ = 1.00), slows from 14.15 to 13.89 kn (14.42 to 14.17 kn): time moves to the leg where carbon costs more, the direction the KKT reading predicts. The other 50 % leg, BCN → LGO, stays at 13.09 kn at every price, the slowest leg of the plan, and the other legs do not move. It cannot sail faster: M2 already leaves Barcelona at the end of its window (24.00 h, `dep_hi_1` binds) and reaches La Goulette at the start of its own (61.00 h, `arr_lo_2` binds), so its 37.00 h are the shortest the windows allow, even at 0 €/t. The effect is small and the 50 % legs are not faster than the others in absolute terms.
- **Duals (the dual, not a one-sided slope, as the P5 follow-up asked).** Three binding rows carry a dual that grows with the price on `calm`: `arr_lo_2` from 635.66 to 909.08 €/h, `dep_lo_4` from 965.86 to 1826.60 €/h, `arr_hi_1` from 186.88 to 437.28 €/h. Three more rows bind with a 0.00 dual at every price (`arr_lo_4`, `dep_lo_2`, `dep_hi_1`). Row names: `arr` / `dep` arrival / departure, `lo` / `hi` earliest / latest window bound, the index the call (1 BCN, 2 LGO, 4 NAP). A binding row with a zero dual is a degenerate vertex: tightening it can still cost money (`active_duals`); E4 does not print the one-sided slopes that would show it.
- **Phase-in.** 2024 (φ 0.4 / 0.2 / 0.2 / 0.4 / 0.4 / 0.4) gives an ETS cost of 55471.48 € against 138668.98 € in 2026, with the same fuel (627.08 and 627.09 t).

**Conclusion légitime (spec):** « sensibilité de la décision aux règles ».

**What E4 does not show.** The sweep keeps the routes and tangents of the 90 €/t plan; routes are not re-flown at other prices. Only the hybrid scrubber runs: the 2024 phase-in under `open_loop` waits for the Q9 `in_force_from` fix (P5 follow-ups). The EUA price is a swept parameter, not a forecast. The sensitivity shown is that of this LP on this itinerary.

**Figures:** `e4_eua_calm.html`, `e4_eua_mistral_2025_03.html` (speed per leg against the EUA price, φ < 1 dashed).

## E5 — Ablation of the KG context

- **Conditions (spec):** « même pipeline ». **Parameter changed:** « contexte retiré : pas de filtre portuaire, φ uniforme, pas de zones ».
- **What runs:** on `calm`, one ablation at a time: (a) the port filter: Q1 replaced by a frame where every port is compatible, in M3 for a closure **[H]** of each intermediate call (BCN, LGO, PMO, NAP, LIV); (b) φ = 1 on every leg and berth; (c) routing with no zones (no no-go zone, no open-loop ban).
- **Hypothesis (spec §9.1, to test):** « choix de substitution incompatible, coût ETS mal estimé, alertes manquées ».

Table `summary` (`e5_summary.csv`):

| Ablation | Contexte retiré | Violations | Erreur de coût (€) | Alertes manquées | Alertes manquées nettes | Détail |
|---|---|---|---|---|---|---|
| Filtre portuaire | Compatibilité port ↔ navire (Q1) | 1 | — | 1 | 1 | substituts incompatibles : BCN → VFR |
| φ ETS uniforme | Facteur ETS par leg (φ = 1) | 0 | 37057.14 | 0 | 0 | regret : 10.74 € |
| Zones | Zones d'exclusion et rejet ouvert | 3 | -8133.67 | 9 | 3 | legs en zone interdite : 3 (LGO → PMO), 4 (PMO → NAP), 5 (NAP → LIV) ; passages sans zones : FR_3NM × 2, IT_MPA × 3, NWMED_PSSA × 4 ; passages du plan complet : FR_3NM × 2, NWMED_PSSA × 4 ; communs aux deux : 6 |

Table `ports` (`e5_ports.csv`):

| Port fermé | Candidats (Q1) | Candidats (sans filtre) | Candidats incompatibles | Option choisie (sans filtre) | Choix incompatible |
|---|---|---|---|---|---|
| BCN | PMI, AJA, GOA | PMI, CEQ, VFR | 2 | VFR | True |
| LGO | CAG, VLT, MSN | CAG, VLT, MSN | 0 | CAG | False |
| PMO | MSN, CAG, VLT | MSN, CAG, VLT | 0 | CAG | False |
| NAP | CIV, MSN, AJA | CIV, MSN, BON | 1 | — | False |
| LIV | SPE, GOA, AJA | SPE, PRF, GOA | 1 | SPE | False |

**Result: met, one effect per ablation.**
- **Port filter.** Without Q1, closing BCN makes M3 choose VFR, a port Q1 marks incompatible (1 violation). This happens for the BCN closure only: for the other 4 of the 5 closures the unfiltered choice is not an incompatible port. For BCN, 2 of the 3 unfiltered candidates are incompatible (CEQ, VFR); NAP and LIV have 1 each, but the choice there is not an incompatible port. The La Goulette draft conflict goes undetected (1 missed alert).
- **Uniform φ.** The ablated plan's ETS cost is 37057.14 € above its ETS cost re-evaluated with the true φ, so the cost is misestimated; but the plan it picks costs only 10.74 € more than the full-context plan in reality (regret). The error is in the estimate, hardly in the decision.
- **Zones.** Without zones, 3 legs cross a no-go zone (LGO → PMO, PMO → NAP, NAP → LIV) and the plan looks 8133.67 € cheaper than the full-context plan.
- **What the 9 missed alerts are.** « Alertes manquées » counts the (leg, zone) crossings of the ablated plan in the regulatory zones other than the ECA: alerts the full context raises and the ablated system, which no longer knows the zones, cannot. By zone (`Détail`) they are IT_MPA × 3, FR_3NM × 2 and NWMED_PSSA × 4. The 3 IT_MPA crossings are the no-go crossings (IT_MPA is the no-go zone), so they are also the 3 `Violations`. The full-context plan itself crosses FR_3NM × 2 and NWMED_PSSA × 4, and 6 (leg, zone) pairs are common to the two plans: all of the full plan's 6 crossings **[C]**. « Alertes manquées nettes » counts only the crossings the full-context plan does not make: `len(set(cut) - set(full))` = 3 for the Zones row, the IT_MPA ones (the port-filter row repeats its count, the φ row is 0). So 6 of the 9 are crossings the full-context plan makes too, which the ablation does not cause; the ablated routing adds only 9 − 6 = 3 crossings **[C]**, the IT_MPA ones already counted as violations.

**Conclusion légitime (spec):** « valeur du **contexte** (pas du SGBD) ».

**What E5 does not show.** It measures the context, not the database: the same rules could come from tables (spec §5.3). The closures are scenario inputs **[H]**, and only `calm` runs. At NAP, "—" means the choice made without the filter substitutes no port, or no option was feasible; the table does not say which option was chosen. "Alertes manquées" for zones counts (leg, zone) crossings, not distinct zones, and the net column removes the crossings the full-context plan also makes (6 of the 9 here, leaving 3).

**Figure:** `e5_routes_zones.html` (**poster: the ablation**; routes with the full context and without zones; titled « E5 — Routes avec et sans les zones du KG »; the no-go zone IT_MPA is drawn as a filled red area, trace « Zone interdite : IT_MPA »).

## E6 — Sensitivity

- **Conditions (spec):** « itinéraire réel ». **Parameter changed:** « n, P_h, k, SFOC ±20 % ».
- **What runs:** `k_prop`, `sfoc_t_per_mwh` and `p_hotel_mw` × 0.8 and × 1.2, and n ∈ {2.4, 3.5} (the range of spec §8, not ±20 %) with k recalibrated so the propulsion power at 22.7 kn is unchanged **[C]**; all values **[H]**. For each: the `calm` published and M2 costs, and the ranking of the feasible M3 options of the Mistral storm at H_max = 4.0 m **[H]**, with Kendall's τ against the base ranking.
- **Hypothesis (spec §9.1, to test):** « classement des décisions stable ? »

Table `sensitivity` (`e6_sensitivity.csv`):

| Perturbation | Coût publié (€) | Coût M2 (€) | Gain (%) | Option choisie (M3) | Classement M3 | τ de Kendall | Statut |
|---|---|---|---|---|---|---|---|
| base | 613141.24 | 607529.43 | -0.92 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| k_prop × 0.8 | 568664.82 | 564305.07 | -0.77 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| k_prop × 1.2 | 657617.67 | 650750.73 | -1.04 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| sfoc_t_per_mwh × 0.8 | 490512.99 | 486023.55 | -0.92 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| sfoc_t_per_mwh × 1.2 | 735769.49 | 729035.32 | -0.92 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| p_hotel_mw × 0.8 | 534989.42 | 529244.60 | -1.07 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| p_hotel_mw × 1.2 | 691293.06 | 685811.32 | -0.79 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| n_exp = 2.4 | 679840.53 | 675752.31 | -0.60 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |
| n_exp = 3.5 | 570166.68 | 563621.64 | -1.15 | Réduire l'escale de BCN de 4 h | Réduire l'escale de BCN de 4 h > Réduire l'escale de BCN de 2 h > Retarder de 2 h le départ de MRS > Retarder de 4 h le départ de MRS > Retarder de 6 h le départ de MRS > Substituer BCN par AJA > Substituer BCN par GOA > Sauter BCN | 1.00 | ok |

**Result: met for this decision.** τ = 1.00 under every perturbation: the same 8 feasible options in the same order, « Réduire l'escale de BCN de 4 h » first every time. The `calm` M2 cost ranges from 486023.55 € (SFOC × 0.8) to 729035.32 € (SFOC × 1.2). The gain of M2 over the published plan ranges from −0.60 % (n = 2.4) to −1.15 % (n = 3.5); it reaches the literature's 1 % only under k × 1.2 (−1.04 %), P_h × 0.8 (−1.07 %) and n = 3.5 (−1.15 %), and SFOC ± 20 % leaves it at −0.92 %.

**Conclusion légitime (spec):** « robustesse des recommandations ».

**The value of an hour ashore changes the choice.** The seed sets it to 0 €/h **[H]**, so M3 gives no price to the hours a measure takes from the passengers, while the E1 front prices them at 3180.39 €/h or more. Table `shore_value` (`e6_shore_value.csv`), same storm; `Coût hors valeur (€)` leaves out the value credited to the hours ashore:

| Valeur d'une heure à terre (€/h) | Option choisie (M3) | Coût hors valeur (€) | Heures à terre | Exposition (h) | Statut |
|---|---|---|---|---|---|
| 0.00 | Réduire l'escale de BCN de 4 h | 640913.66 | 45.00 | 50.53 | ok |
| 3000.00 | Réduire l'escale de BCN de 4 h | 640913.66 | 45.00 | 50.53 | ok |
| 3500.00 | Réduire l'escale de BCN de 2 h | 650894.27 | 48.00 | 46.63 | ok |
| 6000.00 | Réduire l'escale de BCN de 2 h | 668943.72 | 51.75 | 44.82 | ok |
| 8000.00 | Retarder de 2 h le départ de MRS | 698610.04 | 56.25 | 35.71 | ok |

The recommendation is therefore robust to the fuel model, not to this company choice.

**What E6 does not show.** Part of the stability is built in: the lexicographic tiers (alerts, calls lost, calls changed **[H]**) split the 8 options into blocks no fuel parameter can reorder (the five that keep the itinerary, then the two substitutes, then the skip); only the order inside a block depends on euros. The perturbations are one at a time, not joint, and cover one storm situation. They test the model's internal sensitivity, not its accuracy.

**Figure:** `e6_tornado.html` (range of the M2 cost per parameter, relative to the base).

## Poster figures

The spec (§12) names four result figures for the poster:

| Spec §12 | File (`outputs/experiments/`) | JSON |
|---|---|---|
| Carte | `e3_routes.html` | `e3_routes.json` |
| Pareto avec pente duale | `e1_pareto_calm.html` | `e1_pareto_calm.json` |
| Encadrement PL/DAG | `e2_bracket_calm.html` (Mistral: `e2_bracket_mistral_2025_03.html`) | `e2_bracket_calm.json` |
| Ablation | `e5_routes_zones.html` | `e5_routes_zones.json` |

Every figure is also written as Plotly JSON (`e<N>_<key>.json`); the poster restyles these without Neo4j and prints to PDF through headless Edge (decision D1), so no kaleido and no Chromium in the image.

**Browser check.** `e2_bracket_calm.html`, `e1_pareto_calm.html` and `e5_routes_zones.html` were opened in a browser: they render offline with 0 network requests other than the local file, and their titles and axes are in French. The E5 map now has a title and draws the no-go zone, and the E3 map has a title but draws no zone; that check was made before the change, and the other HTML files are byte-identical to the previous batch's (`cmp`, see Run). `e2_lp2d.html` was rendered offline with headless Edge (own profile) at 1200 × 900: the triangle, the contour bands with their labels, the four legend entries, the M2 star and the French titles and axes show.

**Poster (P11).** After `make experiments`:

- `make poster` runs in Docker with no Neo4j. It reads the experiment CSV and JSON files in `outputs/experiments/` and the seed files, and writes `outputs/poster/poster.html`: one French A0 portrait page, about 5.2 MB, with plotly.js inlined once and no network request. Every number on it comes from those files at build time. A missing input stops the build with one line naming the file and exit code 1.
- `make poster-pdf` prints that page to `outputs/poster/poster.pdf` with the host's Microsoft Edge in headless mode (`--print-to-pdf`). Edge uses its own profile, `outputs/poster/.edge-profile`, so an Edge window the user already has open does not get in the way. Run from Git Bash, `msedge.exe` can return before the file exists, so the recipe waits until the PDF is written and its size stops changing.

Check on 2026-12-20, with Edge already running (its processes unchanged afterwards, and no headless process left): the PDF has 1 page of 2383.9 × 3370.1 pt (A0), its fonts are embedded (Segoe UI, Cambria Math, Consolas), and a 15 dpi render shows the five figures with nothing cut off.

## Deviations from the spec table

- E4: hybrid scrubber only (the 2024 `open_loop` run waits for the Q9 fix).
- E6: n takes the values {2.4, 3.5} of spec §8 instead of ±20 %, with k recalibrated **[C]**.
- E5: the port filter is ablated inside M3 on closures chosen as scenario inputs **[H]**; no closure data exists.

Follow-ups: `docs/superpowers/plans/2026-12-18-p10-followups.md`.
