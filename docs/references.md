# References

The literature behind the models, with the DOI of each paper. The list is the bibliography of the design spec (§13) and the papers its §2.5 discusses. « Examination » is what was actually read, and it is given only where the spec states it; elsewhere it says « not stated » and nothing is assumed. The « Used for » column repeats what the spec says each paper contributes, with the model it feeds (see `docs/model.md`).

Titles are given only where the spec or `seed/sources.csv` gives them; a DOI always identifies the paper (`https://doi.org/<doi>`).

## Knowledge graphs for decision support

A1 and A2 are from the 8 articles of the course's Scopus list; the spec recommends presenting A1, completed by A2. The other six (A3–A8) were identified and judged weakly transferable (cybersecurity with metaheuristics, conceptual GraphRAG, machine learning); the spec cites them as panorama only and does not list them.

| Reference | DOI | Examination | Used for |
|---|---|---|---|
| A1 Peng, Wang, Hou, Zeng & Luo (2024), *Decision support method of ATC special situation disposal based on knowledge graph*, Systems Engineering and Electronics 46(12):4116–4127 | 10.12305/j.issn.1001-506X.2024.12.20 | Publisher page (abstract, figures, tables). The body text was not accessible | Ontology of regulations, checklists and cases, stored in Neo4j; the model for the `Situation → Measure` layer of the KG. Its decision-support step is not evaluated quantitatively |
| A2 Deryck et al. (2019), LNCS 11784:52–66 | 10.1007/978-3-030-31095-0_4 | Full text | Rule → constraint → optimiser chain; co-execution reveals inconsistencies in the data |

Knowledge graphs in maritime decision-making, from the spec's maritime OR paragraph (not from the Scopus list):

| Reference | DOI | Examination | Used for |
|---|---|---|---|
| Song et al. (2024) | 10.1016/j.oceaneng.2024.118882 | Not stated | The only example found of a KG that feeds a planner with constraints |
| Gan et al. (2023) | 10.1016/j.ocecoaman.2023.106660 | Not stated | Listed with Song et al. in the spec; no individual role stated |
| Zhong et al. (2022) | 10.3390/jmse10020203 | Not stated | Listed with Song et al. in the spec; no individual role stated |

## Weather routing (M1)

| Reference | DOI | Examination | Used for |
|---|---|---|---|
| Zis, Psaraftis & Ding (2020) | 10.1016/j.oceaneng.2020.107697 | Abstract | Taxonomy of weather routing |
| Walther et al. (2016) | 10.1016/j.enavi.2016.06.004 | Not stated | Two-level decomposition: route in space, then schedule |
| Grifoll et al. (2022) | 10.1016/j.oceaneng.2022.111427 | Not stated | A* with CMEMS data in the western Mediterranean |
| Mannarini et al. (2024) | 10.5194/gmd-17-4355-2024 | Not stated | VISIR-2: Dijkstra with time-dependent weights, in Python |
| Pennino et al. (2020) | 10.3390/jmse8040270 | Not stated | Arcs pruned by seakeeping criteria (the pruning of M1) |

## Speed and schedule optimisation (M2)

| Reference | DOI | Examination | Used for |
|---|---|---|---|
| Fagerholt, Laporte & Norstad (2010) | 10.1057/jors.2009.77 | Abstract. The exact node and arc definitions were not read | Discretised arrival times, shortest path on an acyclic graph (M2-DAG) |
| Hvattum et al. (2013) | 10.1002/net.21503 | Not stated | Exact optimum of the convex speed problem |
| Psaraftis & Kontovas (2013) | 10.1016/j.trc.2012.09.012 | Not stated | Cited in the spec's maritime OR list; no individual role stated |
| Psaraftis & Kontovas (2014) | 10.1016/j.trc.2014.03.001 | Not stated | Cited in the spec's maritime OR list; no individual role stated |
| Wang, Wang, Zhen & Qu (2017), *Cruise itinerary schedule design* | 10.1080/24725854.2017.1299954 | Not stated | Enumeration of cruise sequences plus dynamic programming on the schedule |
| Wang et al. (2016) | 10.1108/MABR-04-2016-0007 | Full text | Review: weather and disruptions alter cruise schedules without being modelled, the gap M3 addresses |
| Marashian et al. (2024) | 10.23919/ECC64448.2024.10591006 | Not stated | Cruise-ship speed with weather and hotel load, dynamic programming, gains of about 3 % |
| Marashian et al. (2025) | 10.1016/j.oceaneng.2025.120387 | Not stated | Cruise-ship speed with weather and hotel load, dynamic programming, gains of about 3 % (grouped with the 2024 paper in the spec) |
| Huotari et al. (2021) | 10.3390/jmse9070730 | Not stated | Convex formulation on a fixed schedule, 1.1–3.5 % |
| Brouer et al. (2013) | 10.1016/j.ejor.2012.08.016 | Not stated | VSRP recovery actions: speed up, skip, swap (M3) |
| Wang, Mao & Eriksson (2019) | 10.1016/j.oceaneng.2019.106131 | Not stated | Unified space-time model, cited as a direction for future work |

## Fuel model and calibration (E0, E6)

| Reference | DOI | Examination | Used for |
|---|---|---|---|
| Radonja et al. (2019), measured power split of a Voyager-class diesel-electric cruise ship, Sci. J. Maritime Research 33(2):222–231 | 10.31217/p.33.2.12 | Not stated | Exponent $n \approx 3.0$ between 13.95 and 17.21 kn and about 2.4 up to 18.5 kn, SFOC 0.208–0.212 t/MWh, hotel load 7.9–8.7 MW (seed source `RADONJA_2019`) |
| Adland, Cariou & Wolff (2020) | 10.1016/j.tre.2020.101972 | Not stated | Limits of the cubic speed-power law |
| Taskar & Andersen (2020) | 10.1016/j.trd.2020.102337 | Not stated | Auxiliary load reduces the gain of slowing down |
| Ahlgren et al. (2018) | 10.3390/en11102508 | Not stated | No role stated in the spec beyond the bibliography |
| Simonsen et al. (2018), Energies 11(5):1059 | Not given in the spec | Not stated | No role stated in the spec beyond the bibliography |

## Multi-objective optimisation

| Reference | DOI | Examination | Used for |
|---|---|---|---|
| Haimes et al. (1971) | 10.1109/TSMC.1971.4308298 | Not stated | The ε-constraint method |
| Mavrotas (2009) | 10.1016/j.amc.2009.03.037 | Not stated | The ε-constraint method |
| Das & Dennis (1997) | 10.1007/BF01197559 | Not stated | The weighted sum finds only the supported points of a front |
| Hansen (1980) | 10.1007/978-3-642-48782-8_9 | Not stated | Bicriteria paths: the cumulative comfort version is NP-hard in general |

## Data sources cited in the spec

| Source | Identifier | Used for |
|---|---|---|
| NGA, *Distances Between Ports*, Pub. 151 (2001) | none | Port-to-port distances **[F]** |
| MedCruise port pages | none | Port compatibility with the ship |
| Open-Meteo, CC BY 4.0 | https://open-meteo.com/en/licence | Waves (MFWAM) and wind (ECMWF IFS), frozen replays |
| Copernicus Marine Service | DOI 10.48670/mds-00373 | Named in the spec for reference waves; not used, the replays come from Open-Meteo |
| Eurostat SeaRoute | https://github.com/eurostat/searoute | Considered for the sea graph; not used (licence not verified) |

Regulatory texts, port sources and every seed parameter's source are in `seed/sources.csv`, each row with its publisher, URL and retrieval date.
