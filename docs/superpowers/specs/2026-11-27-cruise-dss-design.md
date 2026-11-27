# Rapport de recherche & blueprint — Aide à la décision pour la navigation d'un paquebot (Recherche opérationnelle, ESSAI 2A)

*Rédigé le 2026-11-27 · échéance du projet : 2026-12-30 · travail individuel · livrables : code + démo live + poster*

**Légende** — **[F]** fait vérifié (source citée) · **[H]** hypothèse (à assumer et tester en sensibilité) · **[C]** calcul de ma part · **[R]** recommandation · **[NV]** non vérifié.

---

## 0. Inventaire des ressources (point de départ)

### 0.1 Ressources académiques du cours (vault `20-Areas/ESSAI/Year 2/Recherche opérationnelle/`)

| Ressource | Nature | Fiabilité / remarque |
|---|---|---|
| `files/SlidesRO.pdf` (I. Abdeljaoued-Tej, 81 p.) | Slides de la prof : graphes (vocabulaire, Moore-Dijkstra, rang, Bellman/Floyd, PERT, Kruskal/Prim, flots) + PL (alimentaire, simplexe dictionnaire/tableau, dégénérescence, Bland, dualité, complémentarité, prix marginaux, sensibilité, Phase I/II, Big M) | **[F]** Beamer recompilé le 2026-09-08 alors que le titre indique 2018 ; le texte contient des traces de reconstitution (« Recalculons », « Image de polyèdre dans le cours original »). À traiter comme support de la prof, mais **vérifier tout chiffre** contre les decks d'origine. La partie graphes y est très résumée (une slide par sujet). |
| `files/Travaux dirigés Programmation linéaire.pdf` | Série 1 (2017/18), Q1–Q21 | **[F]** Original (pdfTeX 2017). Q20 = seule formulation PLNE ; Q21 = cyclage de Beale. |
| `files/Big M.pdf` (C. Gonzales, cours 5, 2009) | Phase I/II, Big M, alternative, Farkas | **[F]** Original ; même deck que `cours 05` de la bibliothèque. |
| `files/graphes.pdf`, `Bellman-Ford.pdf`, `flots.pdf` (S. Grandcolas, 2024–2025) | DFS, Dijkstra (+ preuve, complexité tas), Bellman-Ford (DP `OPT(i,v)`, version asynchrone), flots (Ford-Fulkerson, résiduel, coupe min) | **[F]** Originaux. Ce sont les supports détaillés de la partie graphes. |
| `files/Simplexe1.ipynb` | `scipy.optimize.linprog`, PuLP sur la Série | **[F]** Le notebook utilise des méthodes SciPy retirées (`simplex`, `revised simplex`). |
| Correction manuscrite Q10 (capture) | Graphique + tableaux du simplexe, $z^*=90$ | **[F]** |
| Plan Moodle (semaines 1–15) | Programme réel : PL (1–6), graphes (7–9), projet (8→12), révisions (15) | **[F]** PLNE annoncée mais pas de séance visible ; Floyd/BFS sans support. |
| Liste Scopus (`lien_utile.txt.doc`) | 8 articles « knowledge graph × contrôle aérien » | **[F]** voir §2.5. |
| Bibliothèque Yahia (Gonzales cours 01–05, examens) | Même cours de PL | **[F]** lien `file:///` uniquement. |

**Notes `ai-draft` (Ch1–Ch9, fiche méthode)** — je les ai écrites cette semaine depuis les PDF ci-dessus. Les exemples chiffrés (Dijkstra, Bellman-Ford, Ford-Fulkerson, simplexe $z^*=13$, Big M) ont été recalculés et concordent avec les PDF, mais elles ne sont **pas validées par toi** ; le projet s'appuie sur les PDF comme référence primaire.

**Ce qui est réellement enseigné (au niveau du contenu, pas des titres)** : formulation ; résolution graphique ; forme standard + variables d'écart ; simplexe (dictionnaire et tableau, plus grand coefficient, test du ratio, dégénérescence, Bland, perturbations/lexicographique) ; dualité construite comme recherche de borne supérieure, faible/forte, complémentarité, **prix marginaux** et **théorème de sensibilité** $z^*(b+t)=z^*+\sum y_i^* t_i$ ; Phase I/II, Big M, alternative, Farkas ; vocabulaire des graphes (adjacence, incidence, degrés, chemin/chaîne) ; DFS ; **Moore-Dijkstra** (notation $\pi$) avec preuve et complexité ; **rang** (détection de circuit) et **plus court chemin sur graphe sans circuit par rangs** ; **Bellman-Ford** comme programmation dynamique $\text{OPT}(i,v)$ ; Floyd (cité seulement) ; PERT, Kruskal/Prim (une slide) ; **Ford-Fulkerson** et coupe min ; transport/affectation (cités) ; outils Python `linprog`/PuLP.

**Lacunes de cours à respecter** : TSP/TSPTW et PLNE ne sont **pas enseignés** ; Floyd et BFS n'ont pas de support détaillé.

### 0.2 Documents préliminaires du projet
- Énoncé officiel (collé par toi) : tableau de bord pour **un type de paquebot**, KG Neo4j (Ship, Port, Regulation, WeatherZone, Route, Leg ; DEPARTS_FROM, ARRIVES_AT, CROSSES, SUBJECT_TO, APPLIES_TO), modèles RO au choix, multi-objectif, OR-Tools/Gurobi/NetworkX, Streamlit/Dash/Shiny, fiche navire, carte, KPI, alertes, scénarios comparables, validation sur des croisières réalistes.
- Plan préliminaire (TSPTW OR-Tools + Dijkstra + PL de vitesse, Genoa, ~12 jours). **Il est remis en cause ci-dessous** sur 4 points : ordre libre des escales (irréaliste pour une croisière vendue), port de départ (le navire de référence ne touche pas Genoa en 2026), rôle artificiel de Bellman-Ford (« bonus panoramique »), et calendrier sous-estimé.

---

## 1. Livrable A — Rapport exécutif

### 1.1 Ce que le projet doit résoudre
Un paquebot vendu sur un **itinéraire commercial fixe** (ordre des escales, heures publiées) doit, avant et pendant le voyage, décider : **quelle route** suivre entre deux ports (météo, zones réglementées), **à quelle heure** arriver et repartir à l'intérieur des créneaux portuaires, donc **à quelle vitesse** naviguer sur chaque *leg*, et, en cas de perturbation (tempête, contrainte portuaire), **quelle mesure de reprise** appliquer (retarder, raccourcir, sauter ou substituer une escale). Ces décisions arbitrent coût (carburant + EU ETS), sécurité (contraintes dures), confort et temps passé à terre.

**Question de recherche proposée [R]** :
> *Dans quelle mesure le couplage d'un graphe de connaissances maritime (navire, ports, réglementation, météo) avec les méthodes de RO du cours — plus courts chemins et programmation linéaire avec dualité — améliore-t-il la décision de navigation d'un paquebot sur une croisière réelle de 7 nuits en Méditerranée occidentale, par rapport au planning publié et par rapport à une optimisation sans contexte ?*

### 1.2 Pourquoi c'est pertinent
- La Méditerranée est une **SOx ECA depuis le 1ᵉʳ mai 2025** et le transport maritime est dans l'**EU ETS** depuis 2024 (100 % des émissions 2026 restituables) : le coût marginal d'un nœud de vitesse a changé.
- La littérature montre que, sur un horaire fixe, l'optimisation de vitesse rapporte **≈ 1–3,5 %** de carburant (Huotari et al. 2021 ; Marashian et al. 2024–2025) : un gain modeste mais réel, et surtout un **outil de décision explicable** — ce qui est l'objet d'un cours de RO.
- La revue de Wang et al. (2016) note que la météo et les aléas modifient les horaires des croisières **sans être modélisés** : la couche « perturbation → mesure » est un trou identifié.

### 1.3 Ce que suggèrent la recherche et les solutions existantes
Décomposition à deux niveaux reconnue (Walther et al. 2016 ; Fagerholt et al. 2010 ; Marashian et al. 2024) : **(1) route dans l'espace** par plus court chemin sur un graphe pondéré par la météo (Dijkstra/A*, VISIR, SIMROUTE en Méditerranée occidentale) ; **(2) horaires/vitesses le long de la séquence d'escales** par **plus court chemin sur un graphe acyclique d'instants discrétisés** (Fagerholt 2010) ou par programme convexe (Hvattum et al. 2013, Huotari et al. 2021). La reprise de planning se fait par actions discrètes « accélérer / sauter / permuter » (Brouer et al. 2013, VSRP). Les KG en décision transport (Peng et al. 2024 ; Deryck et al. 2019 ; Song et al. 2024) servent à **formaliser règles et situations** et, dans les meilleurs cas, à **injecter des contraintes dans un optimiseur**.

### 1.4 Ce qui rend notre approche intéressante
1. **Chaque modèle est une méthode du cours** : Moore-Dijkstra (routage), plus court chemin par **rangs** sur graphe sans circuit (horaires, avec **arcs de coût négatif** — cas naturel où Dijkstra ne s'applique pas), **Bellman-Ford** en vérification, **Floyd** pour la matrice de distances, **PL + dualité** (les prix duaux = valeur en € d'une heure d'escale), **ε-contrainte** dont le dual est la pente du front de Pareto.
2. **Encadrement mathématique** : le PL (approximation tangente, sous-estime) et le graphe temporel (discrétisation, sur-estime) **encadrent l'optimum** du problème continu — une validation rigoureuse, pas cosmétique.
3. **Le KG a un rôle opérationnel mesurable** : il fournit au solveur les ports compatibles (tirant d'eau critique à La Goulette), les coefficients ETS par leg (50 % sur les legs Tunisie), les zones sensibles traversées et les règles « situation → mesure » transposées de l'article de contrôle aérien de la liste Scopus.
4. **Données réelles et traçables** : navire, itinéraire et horaires réels 2026, distances NGA Pub. 151, météo Copernicus/Open-Meteo avec rejeu d'un Mistral documenté.

### 1.5 Inclus / exclu
| Inclus | Exclu (justification) |
|---|---|
| Routage météo (Dijkstra), horaires/vitesses (PL + DAG), reprise de planning par énumération, multi-objectif ε-contrainte, KG Neo4j avec provenance, tableau de bord FR, 6 expériences de validation | **TSPTW libre** (l'ordre est vendu ; non enseigné) · **flots / Ford-Fulkerson** (aucun problème de flot naturel pour un navire seul ; l'ajouter serait décoratif) · **Gurobi** (licence, aucun MILP) · **OR-Tools** (plus nécessaire sans TSPTW) · **RAG/LLM** (hors sujet RO ; optionnel après soutenance) · prévision météo par ML |

---

## 2. Recherche externe vérifiée

### 2.1 Réglementation (vérifiée sur textes officiels, 2026-11-27)

| Règle (source officielle) | Obligatoire ? | Portée / navires | En vigueur | Seuils et obligations | Représentation dans le modèle | Confiance |
|---|---|---|---|---|---|---|
| **SOx ECA Méditerranée** — MARPOL Annexe VI, rég. 14, **MEPC.361(79)** | Oui | **Toute la Méditerranée** (Trafalgar–Spartel → Dardanelles/Suez), eaux tunisiennes comprises ; tous navires | 1ᵉʳ mai 2024, limite applicable au **1ᵉʳ mai 2025** | Combustible ≤ 0,10 % S m/m **ou** épurateur équivalent (rég. 4, certification MEPC.340(77)). **Pas de NECA (NOx)** en Méditerranée (projet REMPEC seulement) | Paramètre de combustible conforme par segment ; s'applique partout ⇒ change le **coût**, pas le **choix de route** | Haute |
| **Rejets d'épurateurs en boucle ouverte** — France : Division 213, art. 213-6.04 §5 ; Barcelone : ordonnance portuaire (BOE 2024-18899) ; Baléares/Palma (BOE 2025-5158) ; Espagne : **RD 1006/2026** | Oui (local) | France : **à moins de 3 nm de la terre** (approche de Marseille) ; Barcelone : à quai (+ zone II et manœuvres) ; Palma : eaux portuaires ; Espagne entière : ports, eaux intérieures, mouillages | France 2022 ; Barcelone 2024 ; Palma 2025 ; **Espagne 1ᵉʳ juillet 2027** | Interdiction des rejets en boucle ouverte | Paramètre de zone $z_a=1$ ⇒ boucle fermée ou MGO ⇒ **surcoût local** dépendant du **type d'épurateur (NV)** | Haute (Italie, Malte, Tunisie : **NV**) |
| **Directive (UE) 2016/802, art. 7** | Oui | Navires à quai dans un port UE | 2016 | ≤ 0,10 % S à quai ; exemption si < 2 h ou courant de quai ; épurateurs admis (art. 8) | Redondant avec l'ECA ; utile pour la journalisation | Haute |
| **EU ETS maritime** — Directive 2003/87/CE modifiée par **(UE) 2023/959**, art. 3ga–3gb ; MRV (UE) 2015/757 modifié par 2023/957 | Oui | Navires ≥ 5 000 GT (paquebots inclus) | 2024 | **100 %** voyages intra-UE et émissions **à quai UE** ; **50 %** voyages UE ↔ hors UE (dans les deux sens) ; **0 %** à quai hors UE. Phase-in : 40 % (2024), 70 % (2025), **100 % des émissions 2026**. CH₄, N₂O inclus dès 2026. Restitution au 30 septembre N+1 ; amende 100 €/tCO₂e. Une escale de croisière est un « port d'escale » (EMSA). Malte = UE. | $\varphi_k\in\{1;\,0{,}5;\,0\}$ **déduit du KG** (attribut `eu` des ports) : **Palerme → La Goulette et La Goulette → Barcelone… à 50 %**, quai de La Goulette à 0 %. Coût = $P_{EUA}\cdot\varphi\cdot C_f\cdot$carburant. À 90 €/EUA : ≈ **280 € par t de HFO**, ≈ 289 € par t de MGO **[C]** | Haute |
| **FuelEU Maritime** — **Règlement (UE) 2023/1805** | Oui, **annuel** | > 5 000 GT ; même couverture 100/50 % que l'ETS | 2025 | Intensité GES (puits-au-sillage) ≤ 91,16 × (1 − 2 %) = **89,34 gCO₂e/MJ** (2025–29), 85,69 (2030)… Pénalité = $\lvert CB\rvert/(\text{GHGIE}\times41\,000)\times2\,400$ €. Banking, borrowing, pooling. **Courant de quai obligatoire dès 2030** (ports AFIR) | **Indicateur de contribution du voyage** au bilan annuel $CB_v=c_v(\text{cible}-\text{GHGIE}_v)E_v$ — **pas un coût certain du voyage**. Équivalent marginal fossile 2025–29 ≈ 62 €/t HFO, 39 €/t MGO **[C, hypothèse de pouvoirs de réchauffement à confirmer]** → scénario seulement | Haute |
| **IMO CII** — MARPOL Annexe VI rég. 28 | Oui (notation) | ≥ 5 000 GT, paquebots inclus | 2023 | Note annuelle A–E | KPI annuel, pas de prix | Haute |
| **PSSA de Méditerranée nord-occidentale** — **MEPC.380(80)** (inclut le **sanctuaire Pelagos**, 87 500 km², accord de 1999) | **Non** (« recommandatoire ») | Navires ≥ 300 GT ; ≈ 38°40'N–42°21'N, 0°E–11°31'E | 2023 | **Réduction volontaire à 10–13 kn** en présence/signalement de grands cétacés ; distance de sécurité ; signalement VHF ; déclaration des collisions | **Contrainte souple** activable : $v\le13$ kn (ou 10 kn) sur les arcs PSSA, scénario « signalement de cétacés ». Les legs Marseille→Barcelone, Barcelone→La Goulette et Livourne→Marseille sont concernés **[C, à confirmer géométriquement]** | Haute |
| **Bouches de Bonifacio** — **MEPC.204(62)** | Oui (signalement) | ≥ 300 GT | 2011 | Route recommandée ; signalement **BONIFREP** obligatoire ; pilotage recommandé ; seuls pétroliers chargés / chimiquiers découragés (A.766(18)) | Arc praticable (hors itinéraire de base) | Haute |
| **Italie, D.M. 2 mars 2012 (« Clini-Passera »)** | Oui | Navires marchands > 500 GT transportant passagers/marchandises | 2012 | **Interdiction de naviguer, mouiller ou stationner dans les parcs/aires marines protégées et à moins de 2 nm de leur périmètre** (exceptions **NV**) | **Polygones interdits** (contrainte dure, élagage d'arcs) — concerne les approches de Livourne (archipel toscan) et de Naples | Moyenne |
| **Barcelone : Llei 2/2026** (taxe de croisière) | Oui | Passagers | 1ᵉʳ avril 2026 | ≈ 6 €/pax si escale ≤ 12 h, 4 € au-delà (**attribution des colonnes à confirmer**) | **Coût en escalier** sur la durée d'escale — non convexe ⇒ traitable par **M2-DAG**, pas par le PL | Moyenne |
| **Plafonds portuaires** (Palma ≤ 3 navires/j dont un seul > 5 000 pax ; Barcelone 7→5 terminaux 2026–2030 ; Cannes : navires > 1 000 pax interdits à quai) | Oui (local) | Ports | 2025–2026 | — | Propriétés `PortConstraint` → filtre de M3 | Moyenne–haute |

**Ce que cela change pour la conception [R]** : (1) l'ECA couvrant toute la Méditerranée, **seul l'ETS différencie les legs** (50 % vers/depuis la Tunisie) ; (2) les interdictions de boucle ouverte et les aires marines italiennes sont des **contraintes géographiques réelles** que le KG matérialise ; (3) le PSSA/Pelagos est **volontaire** et doit apparaître comme tel (scénario, jamais présenté comme obligation) ; (4) FuelEU est **annuel** : on n'affiche qu'une contribution du voyage.

### 2.2 Navire de référence : MSC Meraviglia
| Paramètre | Valeur | Statut / source |
|---|---|---|
| IMO / pavillon / livraison | 9760512 / Malte / 31 mai 2017, STX France | **[F]** Bureau Veritas, Wikipedia (cite BV) |
| Longueur hors-tout | 315,83 m | **[F]** BV (MSC presse : ≈ 315,2 m) |
| Largeur | 43 m | **[F]** |
| Tirant d'eau | 8,75 m (autres : 8,5–9) | **[F]** BV, conflit mineur |
| Jauge brute | 171 598 GT | **[F]** |
| Passagers | 4 488 (occupation double), max ≈ 5 700 | **[F]** MSC / BV |
| Vitesse de service / max | 21,8 / 22,7 kn | secondaire |
| Propulsion | Diesel-électrique, 4 Wärtsilä 46 (2×12V + 2×16V, ≈ 67 MW), 2 Azipods ≈ 2×19,2 MW | secondaire ; puissance des pods en conflit (38,4 vs 40 MW) |
| Épurateurs (EGCS) / courant de quai | Oui (notation BV EGCS-Scrubber) ; type ouvert/fermé/hybride **[NV]** / branchement à quai : oui | **[F]** / **[NV]** |
| Consommation | **Aucun chiffre public** | **[NV]** → modèle calibré ci-dessous |

**Verdict [R]** : Meraviglia est un **bon choix** — dimensions documentées, **itinéraire réel 2026 en Méditerranée occidentale incluant La Goulette**, propulsion diesel-électrique qui sépare proprement charge hôtelière et propulsion, et taille qui rend le filtrage portuaire significatif. Inconvénients : pas de courbe de consommation publique (→ calibration), pas d'escale à Genoa (→ on change de port de départ). Alternative si tu tiens à Genoa : Euribia (mais GNL, modèle carburant différent).

**Modèle énergétique calibré [C]/[H]** :
- Puissance électrique totale $P(v)=P_h + k\,v^n$ (MW). Navire diesel-électrique : toute l'énergie passe par les groupes électrogènes, consommation $=\text{SFOC}\times$énergie.
- $k$ calibré sur la capacité des pods : $P_{prop}(22{,}7\ \text{kn})\approx 38{,}4$ MW **[H]** ⇒ $k\approx 38{,}4/22{,}7^3 = 3{,}28\cdot10^{-3}$ MW·kn⁻³ **[C]**.
- Exposant $n$ : **3** en base ; sensibilité $n\in\{2{,}4;\,3;\,3{,}5\}$. Justification : les mesures d'un navire de classe Voyager (311 m, diesel-électrique, Radonja et al. 2019) donnent $n\approx3{,}0$ entre 13,95 et 17,21 kn et $\approx2{,}4$ entre 13,95 et 18,5 kn **[C]** ; la loi cubique n'est valable qu'aux faibles nombres de Froude (MAN ES ; Adland et al. 2020) — $Fn\approx0{,}13$–$0{,}17$ aux vitesses d'itinéraire **[C]**.
- Charge hôtelière $P_h$ ≈ 12 MW ± 30 % **[H]** (Voyager : 7,9–8,7 MW mesurés, mis à l'échelle des passagers) ; à quai $P_h^{berth}$ = même valeur par défaut, 0 fuel si courant de quai utilisé.
- SFOC = 0,21 t/MWh **[F analogue]** (0,208–0,212 mesuré, Radonja 2019).
- Contrôle de plausibilité **[C]** : à 15 kn ⇒ ≈ 23 MW ⇒ ≈ 116 t/j ; à 21,8 kn ⇒ ≈ 46 MW ⇒ ≈ 232 t/j. Ordre de grandeur cohérent avec un grand paquebot ; il reste une hypothèse, testée en sensibilité ±20 %.

### 2.3 Ports, itinéraire et distances
**Itinéraire réel retenu [F] — MSC Meraviglia, départ 20 juillet 2026, Marseille aller-retour** (Cruisebound) :

| Jour | Escale | Arr. | Dép. | Distance du leg (NGA Pub. 151) | Vitesse implicite [C] |
|---|---|---|---|---|---|
| 1 | Marseille | – | 19:00 | – | – |
| 2 | Barcelone | 08:00 | 18:00 | 189 nm | 14,5 kn |
| 3 | Mer | – | – | – | – |
| 4 | La Goulette (Tunis) | 08:00 | 18:00 | ≈ 487 nm (492 − ≈5) | 12,8 kn |
| 5 | Palerme | 09:00 | 18:00 | ≈ 188 nm | 12,5 kn |
| 6 | Naples | 06:30 | 16:30 | 170 nm | 13,6 kn |
| 7 | Livourne | 09:00 | 19:00 | 267 nm | 16,2 kn |
| 8 | Marseille | non publié **[NV]** | – | 236 nm | – |

Toutes les vitesses implicites (12,5–16,2 kn) sont **bien sous** la vitesse de service : la marge d'optimisation existe, mais elle se joue surtout sur la **répartition du temps** entre legs et escales.

**Compatibilité portuaire (315,8 m / 8,75 m) [F, MedCruise, opérateurs, calendriers]** :
- **Compatibles à quai** (preuve d'escales ≥ 300 m) : Marseille, Barcelone, Palma, Civitavecchia, Naples, Palerme, Messine, La Valette, Cagliari, La Spezia, Livourne (*Alto Fondale* seulement), Genoa.
- **Critique** : **La Goulette** — tirant d'eau admissible 9 m (MedCruise) vs **8,4 m** (GPH, opérateur), alors que Meraviglia y fait escale en 2026 → **données contradictoires**, que le KG doit signaler (cf. §5).
- **Mouillage uniquement / exclus** : Portofino (mouillage, aptitude 315 m inconnue), Villefranche/Nice (mouillage), Cannes (navires > 1 000 pax interdits à quai depuis 2026), **Bonifacio (incompatible : 130 m / 6,5 m)**, Ajaccio (probable mais quai vs mouillage **[NV]**).

**Distances** : NGA Pub. 151 *Distances Between Ports* (source officielle US, 2001) pour toutes les paires de l'itinéraire ; paires absentes = distance orthodromique **marquée comme borne inférieure**. Coordonnées de référence des ports : Pub. 151 (points de référence, pas terminaux).

### 2.4 Données météo-océaniques
| Source | Rôle [R] | Résolution | Accès / licence | Limites |
|---|---|---|---|---|
| **Open-Meteo Marine** (MFWAM 0,08°, ERA5-Ocean 0,5° depuis 1940) | **Primaire** vagues (Hs, direction, période, houle) | MFWAM 3-horaire ; autres horaires | Sans clé, CC BY 4.0, ≤ 1000 points/requête, 10 000 appels/j non commercial | Pas de vent ; précision côtière limitée ; nuls sur terre |
| **Open-Meteo Forecast / Historical** (IFS 9 km, ERA5 0,25°) | Vent 10 m (vitesse, direction, rafales) | horaire | Sans clé, CC BY 4.0 | « best match » change de modèle → **figer `models=`** |
| **Copernicus Marine MEDSEA_MULTIYEAR_WAV_006_012** | Référence scénarios / repli | 1/24° (≈ 4,2 km), horaire, 1985→2026-10 | Compte gratuit, `copernicusmarine`, licence libre avec crédit | Inscription |
| CMEMS In-Situ MED, bouées | Validation ponctuelle | points | gratuit | Puertos del Estado : redistribution interdite |

**Stratégie de reproductibilité [R]** : chaque scénario est **gelé** (réponse brute JSON + fichier rangé NetCDF/Parquet + `manifest.yaml` : URL, modèle figé, horodatage, sha256, DOI). La démo ne lit **que** des fichiers gelés ; le mode « live » écrit un nouveau snapshot. Budget : ~400 nœuds × 7 jours × 12 variables ≈ 0,8 M valeurs (≈ 3 Mo), ≤ 800 appels pondérés.

**Scénario de tempête** : **Mistral/Tramontane du 28–31 mars 2025** — Hs 5,48 m (29/03) au point « Lion » selon MFWAM/Open-Meteo, vent 46 kn, rafales 65 kn **[F, requête Open-Meteo + presse Figaro Nautisme]**. Pertinent car le leg **Marseille → Barcelone traverse le golfe du Lion**. Alternative : 6–8 janvier 2024 (Hs 6,48 m, sans bulletin indépendant). Le scénario est un **rejeu** des champs météo historiques appliqués aux dates de la croisière — à présenter comme tel, jamais comme des conditions observées pendant cette croisière.

**Seuils de confort et de sécurité** : **aucun seuil réglementaire chiffré de Hs** n'existe pour les paquebots (IMO MSC.1/Circ.1417 : « conditions limites à établir ») **[F]**. Les seuils seront des **paramètres de politique de compagnie [H]**, testés en sensibilité. Références de confort : ISO 2631-1 Annexe D (MSDV, mal de mer), critères NORDFORSK 1987 (paquebot : 0,02 g RMS vertical, 2° roulis — source secondaire), MSI ≤ 10 % comme limite de conception usuelle.

### 2.5 Littérature scientifique (sélection, ce qui a été réellement examiné)
**Liste Scopus de la prof** — les 8 articles ont été identifiés. **Recommandation : présenter A1 (Peng et al. 2024), complété par A2 (Deryck et al. 2019).**
- **A1** Peng, Wang, Hou, Zeng, Luo (2024), *Decision support method of ATC special situation disposal based on knowledge graph*, Systems Engineering and Electronics 46(12):4116–4127, doi:10.12305/j.issn.1001-506X.2024.12.20 — *examiné : page éditeur (résumé, figures, tableaux)*. Ontologie descendante (réglementations, check-lists, cas : situation, cause, équipement, instruction, état du vol), extraction BERT-BiLSTM-CRF, fusion Jaccard, **stockage Neo4j**. **Limite** : l'étape d'aide à la décision n'est pas évaluée quantitativement.
- **A2** Deryck et al. (2019), LNCS 11784:52–66, doi:10.1007/978-3-030-31095-0_4 — *examiné : texte intégral*. Règles de séparation ATC formalisées dans deux langages ; la co-exécution **révèle des incohérences** dans les données et une règle ; une inférence d'optimisation choisit l'ordre d'atterrissage. → modèle de la chaîne **règle → contrainte → optimiseur**.
- A3–A8 : transférabilité faible (cybersécurité + métaheuristiques, GraphRAG conceptuel, ML) — à citer comme panorama, pas à appliquer.

**Transposition honnête A1/A2 → maritime** : *situation spéciale* → dépassement Hs/vent, fermeture de port, conflit de données portuaires ; *mesure de traitement* → réduire la vitesse, retirer un arc, retarder, sauter ou substituer une escale ; *règle/check-list* → créneaux, tirant d'eau, ECA, ETS. **Point clé** : chaque `Measure` du KG correspond à une **modification explicite du modèle RO** (retirer un nœud/arc, changer un poids, déplacer une fenêtre), puis on **re-résout** — au lieu d'une recommandation par similarité. **Non transférable** : l'extraction NLP sur des rapports d'incidents (pas de corpus croisière ; l'ontologie est construite à la main), les échelles de temps ATC.

**Recherche opérationnelle maritime** (références vérifiées, niveau d'examen indiqué en bibliographie §12) : Zis, Psaraftis & Ding 2020 (taxonomie du weather routing) ; Walther et al. 2016 ; Grifoll et al. 2022 (A* + CMEMS, Méditerranée occidentale) ; Mannarini et al. 2024 (VISIR-2, Dijkstra à poids dépendant du temps, Python) ; Pennino et al. 2020 (arcs élagués par critères de tenue à la mer) ; Psaraftis & Kontovas 2013, 2014 ; **Fagerholt, Laporte & Norstad 2010** (instants d'arrivée discrétisés → **plus court chemin sur graphe acyclique**) ; Hvattum et al. 2013 (optimum exact du problème convexe de vitesse) ; **Wang, Wang, Zhen & Qu 2017** (*Cruise itinerary schedule design* : énumération des séquences + DP sur les horaires) ; Brouer et al. 2013 (VSRP : accélérer/sauter/permuter) ; Marashian et al. 2024, 2025 (vitesse de paquebot avec météo et charge hôtelière, DP, gains ≈ 3 %) ; Huotari et al. 2021 (convexe, horaire fixe, 1,1–3,5 %) ; Adland et al. 2020 (limites de la loi cubique) ; Taskar & Andersen 2020 (la charge auxiliaire réduit le gain du ralentissement) ; Haimes et al. 1971, Mavrotas 2009 (ε-contrainte), Das & Dennis 1997 (limites de la somme pondérée), Hansen 1980 (chemins bicritères) ; Gan et al. 2023, Zhong et al. 2022, **Song et al. 2024** (seul exemple trouvé d'un KG qui **alimente un planificateur en contraintes**).

---

## 3. Évaluation indépendante des modèles RO

Notation 1 (faible) – 5 (fort).

| Candidat | Lien cours | Intérêt math. | Utilité réelle | Données | Difficulté | Compatibilité | Démo | Décision |
|---|---|---|---|---|---|---|---|---|
| Plus court chemin météo (Moore-Dijkstra) sur graphe maritime | 5 (Ch7) | 3 | 4 | 4 (météo gratuite) | 2 | 5 | 5 | **Retenu — M1** |
| Bellman-Ford | 5 (Ch8) | 3 | 2 (pas de poids négatifs en routage spatial) | – | 1 | 4 | 3 | **Retenu comme vérificateur** du graphe temporel (qui, lui, a des arcs négatifs) — on abandonne le « bonus panoramique » artificiel |
| Floyd-Warshall | 4 (cité Ch8) | 2 | 3 | 5 | 1 | 4 | 2 | **Retenu en appui** : matrice port-à-port et contrôle de l'inégalité triangulaire des distances Pub. 151 |
| Flots / Ford-Fulkerson | 5 (Ch9) | 3 | 1 pour un navire seul | 1 | 2 | 1 | 2 | **Exclu** (décoratif) |
| TSPTW (ordre libre) | 1 (non enseigné) | 4 | 2 (ordre vendu) | 4 | 4 | 3 | 4 | **Exclu** ; remplacé par M3 |
| PL horaires/vitesses + dualité | 5 (Ch1–6) | 5 | 4 | 3 (modèle carburant calibré) | 3 | 5 | 5 | **Retenu — M2-PL** |
| Plus court chemin par rangs sur graphe temporel (Fagerholt 2010) | 5 (Ch7 rangs) | 4 | 5 (météo dépendant du temps) | 3 | 2 | 5 | 4 | **Retenu — M2-DAG** |
| Reprise de planning par énumération d'actions | 3 (formulation + énumération exacte) | 3 | 5 | 4 (KG) | 2 | 5 | 5 | **Retenu — M3 (SHOULD)** |
| Modèle unifié MINLP (route + horaires + vitesse) | 1 | 5 | 4 | 3 | 5 | – | 2 | **Exclu** : hors cours, non nécessaire, inexplicable sur un poster |
| PERT / Kruskal-Prim | 3 | 2 | 1 | – | – | 1 | 1 | Exclus |

### Comparaison des architectures d'intégration
| Option | Avantage | Problème | Décision |
|---|---|---|---|
| Modules indépendants | simple | ignore l'interaction vitesse ↔ heure de passage ↔ météo | ✗ |
| Modèle unifié | optimum global | MINLP non enseigné, lent, opaque | ✗ |
| **Pipeline séquentiel + itération de point fixe** | chaque sous-problème est exact et enseigné ; l'interaction est traitée par 2–3 passes (heures de passage → météo → routes → horaires) ; arrêt quand les heures varient < 15 min | **pas d'optimum global garanti** | **✓ retenu, avec cette limite écrite noir sur blanc** |

---

## 4. Livrable C — Conception mathématique

**Notation commune.** Séquence d'escales $p_0,p_1,\dots,p_m$ avec $p_m=p_0$ (Marseille). Leg $k$ : de $p_{k-1}$ à $p_k$, $k=1..m$. Temps en heures depuis l'appareillage, distances en milles nautiques (nm), vitesses en nœuds (kn), carburant en tonnes (t), coûts en €.

### M0 — Matrice de distances et contrôle de cohérence (Floyd-Warshall) — *appui, Ch8*
- **Problème** : obtenir $\delta(i,j)$ pour tout couple de ports à partir (a) des distances Pub. 151 disponibles et (b) du graphe maritime ; détecter les incohérences.
- **Méthode** : Floyd-Warshall $\delta^{(r)}(i,j)=\min(\delta^{(r-1)}(i,j),\ \delta^{(r-1)}(i,r)+\delta^{(r-1)}(r,j))$ sur le graphe complet des ports (12 nœuds, $O(n^3)$).
- **Sortie** : matrice complétée ; liste des paires où la valeur publiée dépasse un chemin à 2 sauts (→ alerte de donnée) ; écart graphe maritime vs Pub. 151 (tolérance cible ±8 %).
- **Validation** : comparaison avec `networkx.floyd_warshall`.

### M1 — Routage météo d'un leg (Moore-Dijkstra) — *Ch7*
- **Ensembles** : graphe orienté $G=(X,U)$ ; $X$ = ports + nœuds de voies maritimes (réseau SeaRoute/MARNET d'Eurostat **[licence des données NV]**) + grille offshore 0,5° hors terre (polygones Natural Earth, domaine public) ; quelques centaines de nœuds, quelques milliers d'arcs.
- **Paramètres** (par arc $u$) : longueur $d_u$ (nm, haversine) ; $H_u(\tau)$ hauteur significative max sur l'arc à l'instant de passage estimé $\tau$ (m) ; vent $W_u(\tau)$ (kn) ; appartenance aux zones (via le KG) ; vitesse de référence $\bar v$ du leg (sortie de M2).
- **Décision** : chemin $\mu$ de $p_{k-1}$ à $p_k$.
- **Contraintes dures (sécurité et droit)** : $U'=\{u\in U:\ H_u\le H^{safe},\ W_u\le W^{safe},\ u\cap\text{(aires marines italiennes + 2 nm)}=\emptyset\}$ — **élagage d'arcs**, pas une pénalité. Les arcs dans une zone d'interdiction de boucle ouverte restent praticables mais portent le **prix du combustible/mode conforme** (paramètre de zone issu du KG).
- **Objectif** : $\min_\mu \sum_{u\in\mu} c_u$, avec $c_u = \underbrace{(p_k+\text{EF}\cdot P_{EUA}\cdot\varphi_k)\,\text{SFOC}\,k\,\rho_u\,d_u\,\bar v^{\,n-1}}_{\text{carburant + ETS à vitesse }\bar v} + \lambda_C\, \frac{d_u}{\bar v}\,\mathbb 1[H_u>H^{comf}]$, où $\rho_u=1+\kappa H_u^2$ est une majoration de résistance en houle **[H]**.
- **Hypothèses** : poids figés à l'instant de passage estimé (approximation du routage dépendant du temps ; corrigée par l'itération de point fixe) ; $c_u\ge0$ ⇒ **Dijkstra valide** (preuve du cours, étape « les arcs sont de poids positifs »).
- **Algorithme** : Moore-Dijkstra **implémenté à la main** (notation $\pi$ du cours, tas binaire) ; vérifié par `networkx.dijkstra_path_length` et par Bellman-Ford sur 50 graphes aléatoires.
- **Sorties** : géométrie du leg, $d_k$ effectif, $\max H$, heures d'exposition, zones traversées (`CROSSES`).
- **Validation** : météo calme ⇒ $d_k$ ≈ Pub. 151 (±8 %) ; tempête ⇒ contournement ou infaisabilité signalée.

### M2-PL — Horaires et vitesses par programmation linéaire avec dualité — *Ch1–Ch6*
- **Variables** (unités) : $A_i, D_i$ heures d'arrivée / départ à l'escale $i$ (h) ; $t_k$ durée de navigation du leg $k$ (h) ; $y_k$ carburant de propulsion du leg $k$ (t).
- **Paramètres** : $d_k$ (M1) ; $[a_i^-,a_i^+]$, $[b_i^-,b_i^+]$ fenêtres d'arrivée/départ (horaires publiés ± tolérance négociable, **[H]** ±1 h par défaut) ; $s_i^{min}$ durée minimale d'escale ; $v^{min}, v^{max}_k$ (max réduit par la météo/zone) ; $T_0$, $T_{end}$ ; $p_k$ prix du combustible du leg (€/t) ; EF facteur CO₂ (t/t) ; $P_{EUA}$ (€/tCO₂) ; $\varphi_k$ couverture ETS (KG) ; $\varphi_i^{berth}$ ; $P_h$, SFOC, $k$, $n$ (§2.2) ; $w_i$ valeur d'une heure à terre (€/h, **[H]**, ou remplacée par ε-contrainte).
- **Carburant de propulsion** : à vitesse constante $v=d/t$, énergie $=k v^n\cdot t = k\,d^n t^{1-n}$, d'où $f_k(t)=\text{SFOC}\cdot k\,d_k^{\,n}\,t^{\,1-n}$, **convexe et décroissante** pour $t>0$, $n>1$.
- **Approximation linéaire** (cours : PL) : pour des points $\tau_{k,1..J}$ sur $[d_k/v^{max}_k,\ d_k/v^{min}]$,
  $y_k \ \ge\ f_k(\tau_{k,j}) + f_k'(\tau_{k,j})\,(t_k-\tau_{k,j}),\quad j=1..J$ (tangentes, $J=12$).
  Comme on minimise un coût croissant en $y_k$, à l'optimum $y_k=\max_j(\dots)\le f_k(t_k)$ : **sous-estimation bornée**, l'erreur est recalculée en évaluant $f_k$ au point optimal.
- **Charge hôtelière** : la durée totale est fixée ($\sum_k t_k + \sum_i (D_i-A_i) = T_{end}-T_0$), donc **ralentir ne réduit pas la charge hôtelière d'un paquebot**, contrairement à un cargo. Son **coût**, en revanche, dépend de l'endroit où le temps est passé : $h_k=\text{SFOC}\,P_h\,t_k$ en mer (coefficient $\varphi_k$) et $h_i=\text{SFOC}\,P_h^{berth}(D_i-A_i)$ à quai (coefficient $\varphi_i^{berth}$ : 100 % dans un port UE, **0 % à La Goulette**, carburant nul si courant de quai). Ces termes sont **linéaires** en $t_k$ et $(D_i-A_i)$.
- **Objectif** (forme pondérée), avec $c(\varphi)=p+C_f\,P_{EUA}\,\varphi$ le coût d'une tonne de carburant :
  $\min\ \sum_k c(\varphi_k)\,(y_k+h_k)\ +\ \sum_i c(\varphi_i^{berth})\,h_i\ -\ \sum_i w_i\,(D_i-A_i)$
- **Contraintes** :
  $A_k = D_{k-1} + t_k$ ; $\ d_k/v^{max}_k \le t_k \le d_k/v^{min}$ ; $\ a_i^-\le A_i\le a_i^+$ ; $\ b_i^-\le D_i\le b_i^+$ ; $\ D_i-A_i\ge s_i^{min}$ ; $\ D_0=T_0$ ; $\ A_m\le T_{end}$.
- **Lien avec le cours** : la mise en forme standard fait apparaître des contraintes « ≥ » à second membre positif (heures d'ouverture, durée minimale) ⇒ **la base des variables d'écart n'est pas réalisable** ⇒ **Phase I / Big M** (Ch6) — c'est le cas d'école du cours, sur un problème réel.
- **Dualité (Ch5)** : $\pi_i$ (dual de $D_i-A_i\ge s_i^{min}$) = **€ supplémentaires pour une heure d'escale obligatoire de plus à $i$** ; $\pi_{end}$ (dual de $A_m\le T_{end}$) = **valeur d'une heure de croisière en plus**. Les conditions KKT donnent l'interprétation : à l'optimum, le coût marginal du temps s'égalise entre legs non contraints, $(p_k+\text{EF}P_{EUA}\varphi_k)\,(n-1)\,\text{SFOC}\,k\,v_k^{\,n}=\lambda$, donc **les legs à moindre coût carbone (50 % ETS, vers/depuis la Tunisie) sont naviguées plus vite** **[C]** — comportement à vérifier expérimentalement (E4).
- **Solveur** : HiGHS via `scipy.optimize.linprog` (duals dans `res.ineqlin.marginals` / `res.eqlin.marginals`) ; **vérification** par un **simplexe tableau écrit à la main** (Phase I/II, règle de Bland) sur l'instance réelle (~30 variables) — preuve de maîtrise du cours.
- **Taille** : ≈ 30 variables + 6×12 tangentes ⇒ < 100 contraintes, < 50 ms.
- **Sorties** : horaires, vitesses par leg, carburant, CO₂, € (carburant + ETS), prix duaux, écart d'approximation.

### M2-DAG — Horaires et vitesses par plus court chemin sur graphe temporel (rangs) — *Ch7 (rang), Ch8 (Bellman-Ford)*
- **Graphe** : nœuds $(i,\text{arr},\tau)$ et $(i,\text{dep},\tau)$ pour $\tau$ dans les fenêtres discrétisées au pas $\Delta$ (15 min) ; **arcs de navigation** $(i{-}1,\text{dep},\tau)\to(i,\text{arr},\tau')$ si $d_k/(\tau'-\tau)\in[v^{min},v^{max}_k]$, de coût $c^{sail}(\tau,\tau')$ = carburant + ETS du leg avec **météo évaluée au départ $\tau$** (M1 relancé par créneau de départ) ; **arcs d'escale** $(i,\text{arr},\tau)\to(i,\text{dep},\tau'')$ si $\tau''-\tau\ge s_i^{min}$, de coût $-w_i(\tau''-\tau)$ (**négatif**).
- **Propriétés** : le temps croît le long des arcs ⇒ **graphe sans circuit** ; les arcs d'escale sont **négatifs** ⇒ Dijkstra **inapplicable** ; le **plus court chemin par rangs** du cours (traitement par $\tau$ croissant) est **exact** en $O(|U|)$. **Bellman-Ford** sert de vérification (pas de circuit absorbant, par construction).
- **Taille** : 6 legs × ~13 créneaux d'arrivée × ~13 de départ ⇒ quelques milliers d'arcs, < 0,1 s.
- **Apport par rapport au PL** : capture l'**interaction heure de départ ↔ météo** (attendre qu'une dépression passe) ; accepte des **coûts non convexes** que le PL ne peut pas représenter — exemple réel : la **taxe de croisière de Barcelone en escalier** (≈ 6 €/pax si escale ≤ 12 h, 4 € au-delà, à confirmer) portée par les arcs d'escale.
- **Encadrement [C]** : en météo statique, $\text{PL}_{tangentes}\ \le\ \text{OPT}_{continu}\ \le\ \text{DAG}_\Delta$ ⇒ l'écart mesure à la fois l'erreur des tangentes et celle de la discrétisation ; il doit tendre vers 0 quand $J\uparrow$ et $\Delta\downarrow$ (expérience E2).

### M3 — Reprise de planning en cas de perturbation (énumération exacte) — *SHOULD*
- **Déclencheur** : une `Situation` du KG (tempête sur un leg, port fermé, conflit de données tirant d'eau).
- **Ensemble d'options** $\mathcal O$ généré par les `Measure` du KG : {conserver, retarder (élargir la fenêtre), réduire l'escale, sauter l'escale, **substituer** par un port compatible (requête KG : dimensions, plafonds, créneaux), **permuter** deux escales adjacentes}. $|\mathcal O|\le$ ~30.
- **Évaluation** : chaque option = M1 + M2-DAG ; infaisable si une contrainte dure tombe.
- **Choix** : lexicographique *sécurité > conformité réglementaire > coût/satisfaction*, ou ε-contrainte (§6).
- **Exactitude** : optimum **exact sur l'ensemble d'options défini** (et seulement sur lui) — à énoncer ainsi.
- **Inspirations** : Brouer et al. 2013 (actions VSRP), Wang et al. 2017 (énumération des séquences de croisière).

---

## 5. Graphe de connaissances Neo4j

### 5.1 Schéma (noms de la prof conservés ; ajouts marqués *)
| Label | Propriétés clés |
|---|---|
| `Ship` | imo, name, loa_m, beam_m, draft_m, gt, pax_double, pax_max, v_service_kn, v_max_kn, k_prop, n_exp, p_hotel_mw, sfoc_t_mwh, egcs, shore_power, approx |
| `Port` | locode, name, country, eu (bool), location (`point` WGS-84), arr_window, dep_window, min_stay_h, cap_rules, tender_only |
| `PortConstraint`* | type (max_loa, max_draft, max_pax, ships_per_day), value, unit, source_id, verified — **plusieurs valeurs possibles par port** |
| `Regulation` | id, instrument, kind (emission, carbon, access, advisory), binding (bool), min_gt, sulphur_max_pct, coverage_intra, coverage_extra, phase_in_year, in_force_from |
| `RegulatoryZone`* | id, type (ECA, PSSA, SANCTUARY), wkt |
| `WeatherZone` | id, name (Golfe du Lion, Mer Ligure, Baléares, Canal de Sardaigne, Tyrrhénienne…), wkt, scenario_id, hs_max, wind_max, alert_level |
| `Route` | id, scenario_id, kind (published, optimised, recovery), totals (nm, fuel_t, co2_t, eur, exposure_h, ashore_h) |
| `Leg` | id, seq, nm, t_h, v_kn, fuel_t, co2_t, ets_factor, geometry |
| `Waypoint`* | id, location, kind |
| `Situation`*, `Measure`* | type, trigger / action, model_edit (ex. `remove_arc`, `widen_window`, `skip_port`) |
| `Source`* | id, title, publisher, url, retrieved, licence |
| `Scenario`* | id, weather_snapshot, eua_price, fuel_prices, params_hash |

**Relations** : `(Leg)-[:DEPARTS_FROM]->(Port)`, `(Leg)-[:ARRIVES_AT]->(Port)`, `(Route)-[:HAS_LEG {seq}]->(Leg)`, `(Leg)-[:CROSSES {nm_inside, hs_max}]->(WeatherZone|RegulatoryZone)`, `(Ship)-[:SUBJECT_TO]->(Regulation)` (dérivée : gt ≥ min_gt), `(Regulation)-[:APPLIES_TO]->(RegulatoryZone|Port)`, `(Port)-[:HAS_CONSTRAINT]->(PortConstraint)`, `(Waypoint)-[:SEA_LANE {nm}]->(Waypoint)`, `(Waypoint)-[:IN_ZONE]->(…Zone)`, `(Situation)-[:RECOMMENDS]->(Measure)`, `(Situation|Measure)-[:GROUNDED_IN]->(Regulation)`, `(*)-[:SOURCED_FROM]->(Source)`, `(Route)-[:OF_SCENARIO]->(Scenario)`.

**Contraintes/index** : unicité sur `Ship.imo`, `Port.locode`, `Regulation.id`, `RegulatoryZone.id`, `WeatherZone.id`, `Route.id`, `Leg.id`, `Waypoint.id`, `Source.id`, `Scenario.id` ; index `point` sur `Port.location`, `Waypoint.location`. Les tests d'appartenance polygone se font en Python (shapely) et sont **matérialisés** en `IN_ZONE` / `CROSSES` (Neo4j n'a pas de polygones natifs).

**Ce qui reste hors du graphe** : séries météo horaires (Parquet/NetCDF gelés) — seuls les résumés et alertes vont dans `WeatherZone` ; tangentes, DAG et matrices des solveurs (structures Python) ; les solutions reviennent dans le graphe (`Route`, `Leg`, `CROSSES`) pour la comparaison et la traçabilité.

### 5.2 Requêtes qui alimentent les modèles
- **Q1 ports compatibles** (avec marge sous quille $UKC$ et détection de conflits de sources) → candidats de M3, alerte « données contradictoires » (La Goulette 8,4 vs 9 m).
- **Q2 réglementations applicables au navire sur une route** (GT, zones traversées, ports UE/non-UE) → $\varphi_k$, $p_k$, contraintes de zone de M1/M2.
- **Q3 zones sensibles traversées** (WeatherZone en alerte, PSSA/sanctuaire) → alertes + coûts de confort.
- **Q4 export du graphe maritime** → M1.
- **Q5 contraintes portuaires temporelles** (fenêtres, plafonds journaliers) → M2, M3.
- **Q6 situation → mesures → modifications de modèle** → M3.
- **Q7 provenance d'un paramètre ou d'un KPI** (chemin vers `Source`) → panneau « Hypothèses & sources ».

### 5.3 Ce que le graphe apporte vraiment (évaluation honnête)
Les mêmes chiffres pourraient venir de tables : l'apport n'est pas « Neo4j » en soi mais **le contexte structuré et raisonnable** : requêtes multi-sauts (navire → règle → zone → leg), règles explicites et explicables (chemin de justification affiché), **détection de conflits de données** (leçon de A2), et provenance. L'expérience d'ablation (E5) mesure l'effet du **contexte** ; elle ne prétend pas mesurer un avantage du moteur de base de données.

---

## 6. Optimisation multi-objectif

| Objectif de l'énoncé | Traitement [R] | Justification |
|---|---|---|
| Coût carburant | **Objectif $f_1$** (€ carburant + ETS) | |
| Émissions | **KPI** + prix EUA comme paramètre | CO₂ = EF × carburant : **proportionnel** au carburant à type de combustible fixé ⇒ objectif redondant ; déjà monétisé par l'ETS |
| Durée | **Non objectif** | Durée totale fixée par l'itinéraire vendu ; le temps de mer est le complément du temps à terre |
| Satisfaction passagers | **Objectif $f_2$** = heures à terre pondérées $\sum w_i(D_i-A_i)$ | conflit réel avec $f_1$ |
| Confort | **Objectif $f_3$** = Hs maximale rencontrée (goulot) ou heures au-dessus de $H^{comf}$ | conflit réel avec $f_1$ (contournement) |
| Sécurité | **Contrainte dure** (élagage) | jamais compensable par du coût |

**Méthode** : **ε-contrainte** (Haimes 1971 ; Mavrotas 2009) — $\min f_1$ s.c. $f_2\ge\varepsilon_2$ dans M2-PL : chaque $\varepsilon$ est un PL, et **le dual de la contrainte ε est la pente du front de Pareto** (€ par heure à terre) — une lecture directe du Ch5. Pour le confort : la version *goulot* ($\max H\le\varepsilon_3$) se traite **exactement par élagage d'arcs + plus court chemin** (polynomial) ; la version cumulée serait un plus court chemin avec ressource (NP-difficile en général, Hansen 1980) → exclue. La **somme pondérée** reste disponible via des curseurs pour l'exploration, avec l'avertissement de Das & Dennis (1997) : elle ne trouve que les points supportés.

**Tableau de bord** : front de Pareto cliquable ; chaque point = un scénario enregistré (paramètres + `Route` dans le KG) ; comparaison côte à côte (KPI, carte, différences de vitesses, prix duaux).

---

## 7. Livrable D — Architecture du système

```
 Sources gelées (seed/ + data/cache)          Neo4j 5 Community (Docker)
 ship.yaml ports.csv regs.yaml  ───seed──▶  Ship Port Regulation Zones Waypoint Source
 pub151.csv zones.geojson                   Situation Measure  ◀── write-back Route/Leg
 météo snapshot (Parquet+manifest)                 │ Q1–Q7 (Cypher)
                                                   ▼
            ┌──────────────── pipeline Python (point fixe ≤ 3 passes) ───────────────┐
            │ M0 Floyd (distances) → M1 Dijkstra (route/leg, météo à τ estimé)        │
            │   → M2-PL (HiGHS + duals) ‖ M2-DAG (rangs, météo dépendante du temps)   │
            │   → ε-contrainte (Pareto) → M3 reprise (si Situation) → KPI & alertes   │
            └──────────────────────────────────────────────────────────────────────────┘
                                                   ▼
                     Streamlit (FR) : Fiche navire · Carte & itinéraire · Optimisation &
                     Pareto · Scénarios comparés · Alertes & conformité · Méthode & sources
```

**Choix technologiques [R]**
| Besoin | Choix | Justification | Écarté |
|---|---|---|---|
| Exécution | **Docker Compose** (app + neo4j), Python 3.12, `uv` dans l'image (`UV_PROJECT_ENVIRONMENT=/opt/venv`) | Python hôte bloqué par App Control sur D:\ ; reproductible | venv hôte |
| Base de graphe | **Neo4j 5 Community** (heap 512 Mo, pagecache 256 Mo) + driver officiel | exigé ; < 5 000 nœuds | Aura (dépendance réseau) |
| Algorithmes du cours | **Implémentations maison** (Moore-Dijkstra, rangs, Bellman-Ford, Floyd, simplexe Phase I/II) | démontrer la maîtrise | — |
| PL industriel | **SciPy HiGHS** | duals fiables, déjà dans l'écosystème du notebook | OR-Tools (plus nécessaire), Gurobi (licence, aucun MILP) |
| Vérification graphes | **NetworkX** (tests uniquement) | oracle indépendant | — |
| Géométrie | shapely + haversine maison | légers | GeoPandas (lourd) |
| Interface | **Streamlit** + **Plotly** (`Scattergeo` hors ligne, sans tuiles) | rapide, déjà pratiqué ; démo sans internet | Dash/Shiny (plus de code) |
| Figures poster | Plotly → PNG/SVG (kaleido) | même code que l'appli | — |
| Qualité | ruff, pytest (unit/integration/slow), pre-commit via `make lint` dans le conteneur | template base-python | — |

**Arborescence** : partir de `d:/mainy/claude/templates/base-python/` → `src/cruise/{config, kg, data, models, alerts, validation, app}`, `seed/` (données de référence curées, versionnées, avec colonnes `source`/`status`), `data/cache/weather/<scenario>/`, `docs/` (ce document comme design doc), `tests/{unit,integration,e2e}`. Chaque nouvelle dépendance lourde est notée dans `stack-decisions.md`.

---

## 8. Stratégie de données et reproductibilité

Chaque paramètre est une ligne de `seed/parameters.csv` : `name, value, unit, source_id, reference_date, status (verified|calculated|assumed), uncertainty`. Exemples :

| Paramètre | Valeur | Unité | Source | Statut | Incertitude |
|---|---|---|---|---|---|
| LOA / largeur / tirant d'eau | 315,83 / 43 / 8,75 | m | BV | verified | ±0,25 m (draft) |
| $k$ propulsion | 3,28·10⁻³ | MW·kn⁻³ | calcul (pods 38,4 MW à 22,7 kn) | calculated | ±20 % |
| $n$ | 3 | – | MAN ES, Radonja 2019 | assumed | {2,4 ; 3,5} |
| $P_h$ | 12 | MW | Radonja 2019 mis à l'échelle | assumed | ±30 % |
| SFOC | 0,21 | t/MWh | Radonja 2019 (analogue) | assumed | ±5 % |
| Distances legs | Pub. 151 | nm | NGA | verified | gc = borne inf. |
| Fenêtres | horaires publiés ± 1 h | h | Cruisebound + hypothèse | verified/assumed | — |
| Prix carburants (moyenne G20 Ship & Bunker, 26/10/2026) | IFO380 836,5 · VLSFO 935,5 · MGO 1 559,5 | $/t | Ship & Bunker (extrait secondaire, site non accessible) | verified (secondaire) | ±10 % ; conversion €/$ au taux BCE du jour de gel |
| Prix EUA (contrat déc. 2026, 2–13/11/2026) | ≈ 90 | €/tCO₂ | ICE via GMK Center | verified (secondaire) | balayage 0–150 |
| Facteurs $C_f$ | HFO 3,114 · LFO 3,151 · MGO 3,206 | tCO₂/t | IMO **MEPC.364(79)** | verified | — |
| Valeurs FuelEU par défaut (WtT, PCI, CH₄, N₂O) | Annexe II | g/MJ, MJ/g | Règl. (UE) 2023/1805 | verified | — |
| Seuils $H^{safe}$, $H^{comf}$, $W^{safe}$ | 5 / 2,5 / 45 | m, m, kn | politique de compagnie | **assumed** | balayage |

Règles : aucune valeur simulée présentée comme observée ; scénarios déterministes (graine fixée, météo gelée) ; sorties régénérables par `make experiments` ; l'application fonctionne **hors ligne** (snapshot) ; mode live optionnel avec repli automatique.

---

## 9. Livrable F — Plan de validation

### 9.1 Expériences
| # | Conditions initiales | Paramètre modifié | Comportement attendu (hypothèse à tester) | Métriques | Conclusion légitime |
|---|---|---|---|---|---|
| E0 Calibration | itinéraire réel, météo calme | – | distances graphe ≈ Pub. 151 (±8 %) ; consommation dans l'ordre de grandeur §2.2 | écart % | le modèle est plausible, **pas** validé contre la réalité du navire |
| E1 Publié vs optimisé | horaires publiés, vitesse constante par leg | fenêtres ±1 h, M2 | gain modeste (littérature : 1–3,5 %) ; redistribution du temps entre legs | t carburant, €, CO₂, h à terre | gain **sous les hypothèses du modèle** |
| E2 Encadrement | météo statique | $J$ tangentes, pas $\Delta$ | $\text{PL}\le\text{OPT}\le\text{DAG}$, écart → 0 | écart relatif | cohérence mathématique des deux méthodes |
| E3 Tempête (rejeu Mistral 28–31/03/2025) | itinéraire réel | météo de tempête sur Marseille → Barcelone | élagage d'arcs ; contournement, décalage du départ (DAG) ou mesure M3 ; aucune violation de $H^{safe}$ | exposition, max Hs, €, retard, mesure choisie | valeur de la prise en compte de la météo **dans ce scénario** |
| E4 Réglementation | itinéraire réel | $P_{EUA}\in[0,150]$, phase-in 2024 vs 2026, $\varphi$ = 50 % Tunisie | vitesses plus élevées sur les legs à 50 % (KKT §4) ; coût carbone croissant | € ETS, vitesses par leg, prix duaux | sensibilité de la décision aux règles |
| E5 Ablation du contexte (KG) | même pipeline | contexte retiré : pas de filtre portuaire, $\varphi$ uniforme, pas de zones | choix de substitution incompatible, coût ETS mal estimé, alertes manquées | nb de violations, erreur de coût | valeur du **contexte** (pas du SGBD) |
| E6 Sensibilité | itinéraire réel | $n$, $P_h$, $k$, SFOC ±20 % | classement des décisions stable ? | rang des options, € | robustesse des recommandations |

### 9.2 Tests
- **Unitaires** : Dijkstra / Bellman-Ford / Floyd maison vs NetworkX sur 50 graphes aléatoires (longueurs, pas chemins) ; circuit absorbant détecté ; graphe sans chemin ⇒ `NoRoute` ; rangs sur DAG à arcs négatifs vs Bellman-Ford ; tangentes : erreur < 1 % ; $f(v_{service})$ = valeur calibrée ; PL : fenêtres respectées, duaux ≈ différence finie (± 2 %), PL infaisable géré ; simplexe maison = HiGHS (valeur optimale) sur 100 PL aléatoires + instance du projet + exercices de la Série (Q10 : $z^*=90$, Q11 : $z^*=24$) ; ε-contrainte : front monotone.
- **Intégration** (Neo4j en conteneur) : seed → Q1–Q7 retournent les lignes attendues (dont le conflit La Goulette).
- **Bout-en-bout** : `make experiments` régénère tableaux et figures ; tableau de bord testé dans le navigateur (captures).
- **Solveur** : statut, temps (< 2 s pour la démo).

**Aucun résultat chiffré n'est annoncé avant exécution des modèles** ; les attentes ci-dessus sont des hypothèses issues de la théorie ou de la littérature.

---

## 10. Livrable B — Matrice d'alignement académique

| Composant | Chapitre | Méthode enseignée (contenu réel) | Extension externe | Justification |
|---|---|---|---|---|
| Formulation de M2 | Ch1 | variables de décision, objectif, contraintes ; schéma « ressources → ≤ / besoins → ≥ » | approximation tangente d'une fonction convexe | linéariser le coût cubique |
| Lecture géométrique | Ch2 | polyèdre, sommets, cas optimal/infini/non borné | — | figure poster : PL à 2 legs |
| Forme standard | Ch3 | variables d'écart, ≥ → ×(−1) | — | M2 mis en forme standard |
| Résolution | Ch4 | simplexe dictionnaire/tableau, ratio, **Bland** | HiGHS | simplexe maison = vérificateur |
| Démarrage | Ch6 | **Phase I / Big M** (contraintes ≥) | — | les fenêtres créent des ≥ ⇒ Phase I nécessaire |
| Interprétation | Ch5 | dualité forte, **complémentarité**, **prix marginaux**, **sensibilité** | KKT (lecture convexe) | € par heure d'escale ; pente du Pareto |
| Routage | Ch7 | **Moore-Dijkstra** ($\pi$), preuve « poids positifs », complexité tas | dépendance temporelle par point fixe | M1 |
| Horaires | Ch7 | **rang** + plus court chemin sur graphe sans circuit | discrétisation temporelle (Fagerholt 2010) | M2-DAG, arcs négatifs |
| Vérification | Ch8 | **Bellman-Ford** (DP $\text{OPT}(i,v)$, détection de circuit absorbant) | — | oracle du DAG et de M1 |
| Distances | Ch8 | Floyd (cité) | implémentation complète | M0 + contrôle des données |
| Multi-objectif | Ch5 | duals | **ε-contrainte**, Pareto | pente = dual |
| Reprise | Ch1 + énumération | formulation, (PLNE annoncée, Série Q20) | actions VSRP | M3 exact sur un ensemble fini |
| Flots | Ch9 | Ford-Fulkerson, coupe min | — | **non utilisé**, justification §3 |
| Outils | TP Python | `linprog`, PuLP | HiGHS, NetworkX, Neo4j | notebook semaine 4 |

---

## 11. Livrable E — Plan d'implémentation

**Hypothèses de charge** : du 28/11 au 30/12 ≈ 33 jours calendaires ; **≈ 22 jours effectifs** en supposant 5 j/semaine et d'autres cours/DS **[H — à confirmer]**. Estimation totale : **≈ 25 jours** (MUST ≈ 19, SHOULD ≈ 4,5, COULD ≈ 2) ⇒ les SHOULD sont réalisables seulement si le calendrier tient ; gel des fonctionnalités le **19/12**.

| Phase | Jours | Dépend de | Tâches | Sortie démontrable | Priorité |
|---|---|---|---|---|---|
| P0 Socle | 1 | – | copie du template, Docker (app + Neo4j + healthcheck), Makefile conteneurisé, `uv lock`, test fumée, design doc dans `docs/` | page Streamlit + Neo4j Browser | MUST |
| P1 Données | 3 | P0 | `seed/` (navire, ports, contraintes multi-sources, itinéraire réel, Pub. 151, réglementations, paramètres avec statut), M0 Floyd + contrôle triangulaire | rapport de données + alertes de cohérence | MUST |
| P2 KG | 2,5 | P1 | schéma, contraintes, chargeur idempotent, Q1–Q7, tests d'intégration | requêtes Q1–Q3 en direct | MUST |
| P3 Mer & météo | 2,5 | P1 | graphe maritime (SeaRoute/MARNET + grille, masque terre), Open-Meteo figé + manifestes, scénario Mistral | carte Hs, distances vs Pub. 151 | MUST |
| P4 M1 | 2 | P2, P3 | Moore-Dijkstra maison, coûts d'arcs, élagage sécurité/confort, Bellman-Ford/NetworkX en tests | route calme vs tempête | MUST |
| P5 M2-PL | 2,5 | P4 | modèle carburant, tangentes, HiGHS + duaux, différence finie | tableau « valeur d'une heure » | MUST |
| P5b Simplexe maison | 1 | P5 | tableau, Phase I/II, Bland, tests vs HiGHS et Série | concordance affichée | SHOULD |
| P6 Pareto & scénarios | 1,5 | P5 | ε-contrainte, enregistrement/comparaison de scénarios, write-back KG | front + comparaison | MUST |
| P7 M2-DAG | 1,5 | P4, P5 | graphe temporel, rangs, encadrement PL/DAG | E2 | SHOULD |
| P8 M3 + règles | 2 | P2, P7 | Situation/Measure, génération d'options, évaluation | reprise sur tempête | SHOULD |
| P9 Tableau de bord | 3 | P4–P6 | 6 pages FR, panneau sources | démo complète | MUST |
| P10 Expériences | 2 | P5–P9 | E0–E6, figures, tableaux | figures poster | MUST |
| P11 Poster & portfolio | 2,5 | P10 | poster, README anglais, script de démo, répétition, captures de secours | soutenance | MUST |
| Option | 2 | – | mode prévision live, MSI cumulé, calibration de l'exposant | — | COULD |

**Ordre de coupe si retard** : options COULD → M3 (garder alertes seules) → M2-DAG (garder PL) → simplexe maison (garder HiGHS + différence finie) → grille offshore (garder SeaRoute). **Jamais coupé** : KG → modèles, Dijkstra maison, PL + duaux, ε-contrainte, carte, KPI, comparaison de scénarios, E1/E3/E5.

**Risques critiques** : (1) calendrier (≈ 25 j pour 22) → priorités ci-dessus ; (2) calibration carburant sans donnée officielle → sensibilité E6, résultats présentés en relatif ; (3) licence des données SeaRoute/MARNET **[NV]** → repli : grille + points de passage documentés ; (4) disponibilité API → snapshots gelés ; (5) mémoire du portable → plafonds Neo4j ; (6) démo live → scénarios précalculés + captures.

---

## 12. Livrable G — Présentation académique et portfolio

- **Dépôt GitHub** (public **après** la soutenance, ou privé avant — à décider) : `README.md` en anglais (problème, question de recherche, architecture, modèles avec renvoi aux équations, *Quickstart* `make up && make seed && make app`, résultats d'expériences, limites, attributions Open-Meteo/Copernicus) ; `docs/design.md` (ce document) ; `docs/model.md` (formulations) ; `docs/data.md` (sources, statuts).
- **Tableau de bord en français** : 6 pages ; badge « hypothèse / vérifié » sur chaque KPI ; page « Méthode » avec les équations (`st.latex`) et le chapitre du cours correspondant.
- **Poster scientifique** : question de recherche → données (KG) → modèles (3 encadrés reliés aux chapitres) → résultats E1–E5 (figures : carte, Pareto avec pente duale, encadrement PL/DAG, ablation) → limites. Format à décider plus tard (comme tu l'as demandé).
- **Démo live (5 min)** : fiche navire → requête « ports compatibles » (conflit La Goulette) → plan publié vs optimisé → déplacer le curseur EUA → injecter le Mistral → mesure de reprise → front de Pareto.
- **Limites à afficher** : pas d'optimum global (décomposition) ; modèle carburant calibré sans donnée constructeur ; météo rejouée ; seuils de confort/sécurité = politique supposée ; gains attendus modestes. **Pistes** : modèle unifié espace-temps (Wang et al. 2019), calibration sur données AIS, RAO du navire pour le confort réel, courant de quai et FuelEU au niveau flotte.

---

## 13. Bibliographie (niveau d'examen)
*(abrégée ; la liste complète avec ce qui a été lu — résumé, texte intégral ou métadonnées — sera reprise dans `docs/references.md`)*
- Peng et al. 2024, doi:10.12305/j.issn.1001-506X.2024.12.20 (page éditeur) · Deryck et al. 2019, doi:10.1007/978-3-030-31095-0_4 (texte intégral)
- Zis, Psaraftis & Ding 2020, doi:10.1016/j.oceaneng.2020.107697 (résumé) · Walther et al. 2016, doi:10.1016/j.enavi.2016.06.004 · Grifoll et al. 2022, doi:10.1016/j.oceaneng.2022.111427 · Mannarini et al. 2024, doi:10.5194/gmd-17-4355-2024 · Pennino et al. 2020, doi:10.3390/jmse8040270
- Fagerholt, Laporte & Norstad 2010, doi:10.1057/jors.2009.77 (résumé) · Hvattum et al. 2013, doi:10.1002/net.21503 · Psaraftis & Kontovas 2013, doi:10.1016/j.trc.2012.09.012 ; 2014, doi:10.1016/j.trc.2014.03.001
- Wang, Wang, Zhen & Qu 2017, doi:10.1080/24725854.2017.1299954 · Wang et al. 2016, doi:10.1108/MABR-04-2016-0007 (texte intégral) · Brouer et al. 2013, doi:10.1016/j.ejor.2012.08.016 · Marashian et al. 2024, doi:10.23919/ECC64448.2024.10591006 ; 2025, doi:10.1016/j.oceaneng.2025.120387 · Huotari et al. 2021, doi:10.3390/jmse9070730
- Adland, Cariou & Wolff 2020, doi:10.1016/j.tre.2020.101972 · Taskar & Andersen 2020, doi:10.1016/j.trd.2020.102337 · Radonja et al. 2019, doi:10.31217/p.33.2.12 · Ahlgren et al. 2018, doi:10.3390/en11102508 · Simonsen et al. 2018 (Energies 11(5):1059)
- Haimes et al. 1971, doi:10.1109/TSMC.1971.4308298 · Mavrotas 2009, doi:10.1016/j.amc.2009.03.037 · Das & Dennis 1997, doi:10.1007/BF01197559 · Hansen 1980, doi:10.1007/978-3-642-48782-8_9 · Wang, Mao & Eriksson 2019, doi:10.1016/j.oceaneng.2019.106131
- Gan et al. 2023, doi:10.1016/j.ocecoaman.2023.106660 · Zhong et al. 2022, doi:10.3390/jmse10020203 · Song et al. 2024, doi:10.1016/j.oceaneng.2024.118882
- Données : NGA Pub. 151 (2001) ; MedCruise port pages ; Open-Meteo (CC BY 4.0) ; Copernicus Marine (DOI 10.48670/mds-00373) ; Eurostat SeaRoute (github.com/eurostat/searoute).

---

## 14. Questions ouvertes (ce qui n'a pas pu être vérifié)
- **Navire** : consommation réelle (aucune donnée publique) ; **type d'épurateur** (ouvert/fermé/hybride) — il conditionne le surcoût dans les zones d'interdiction de boucle ouverte → traité comme **paramètre de scénario** ; puissance des pods (38,4 vs 40 MW).
- **Itinéraire et ports** : heure d'arrivée finale à Marseille ; tirant d'eau admissible à La Goulette (8,4 vs 9 m) ; coordonnées précises des terminaux ; distances non publiées par Pub. 151 (orthodromies = bornes inférieures).
- **Réglementation** : règles de rejets d'épurateurs en Italie, à Malte et en Tunisie ; exceptions du décret italien de 2012 ; seuils français de REPCET ; attribution exacte de la taxe barcelonaise ; ports de l'itinéraire relevant de l'AFIR (courant de quai 2030) ; facteurs de réchauffement CH₄/N₂O dans les valeurs FuelEU dérivées.
- **Données** : licence des données SeaRoute/MARNET ; prix carburant de novembre et prix à Genoa/Marseille ; polygones officiels des aires marines italiennes (WDPA ou ministère — licence à vérifier).
- **Méthodologie** : corps du texte de Peng et al. 2024 (seuls résumé et figures sont accessibles) ; définitions exactes des nœuds/arcs de Fagerholt et al. 2010 (résumé seulement).

---

## 15. Décisions qui demandent ton accord
1. **Cadrage** : itinéraire commercial fixe ; décisions = routes, horaires/vitesses dans les fenêtres, mesures de reprise ; **abandon du TSPTW et d'OR-Tools**.
2. **Navire et cas réel** : MSC Meraviglia + son itinéraire réel du 20/07/2026 **au départ de Marseille** (et non Genoa).
3. **Jeu de modèles** : M0 Floyd (appui), M1 Moore-Dijkstra, M2-PL + duaux, M2-DAG par rangs (SHOULD), M3 reprise (SHOULD) ; **Ford-Fulkerson exclu**.
4. **Implémentations maison** des algorithmes du cours (Dijkstra, rangs, Bellman-Ford, Floyd, simplexe Phase I/II) vérifiées contre HiGHS/NetworkX.
5. **Article présenté** : A1 (Peng et al. 2024) avec A2 (Deryck et al. 2019) en complément.
6. **Météo** : Open-Meteo figé + rejeu du Mistral du 28–31/03/2025 (attribution CC BY).
7. **Calendrier** : ≈ 22 jours effectifs disponibles ? (examens/DS en décembre ?) — conditionne les SHOULD.
8. **Dépôt** : `d:/mainy/projects/project personel/cruise-kg-or`, GitHub public après la soutenance (ou avant).
9. **Inconnues traitées en scénarios** (et affichées comme telles) : type d'épurateur (hybride par défaut, boucle ouverte en variante), seuils $H^{safe}/H^{comf}$ (politique de compagnie supposée), valeur d'une heure à terre $w_i$ (remplacée par l'ε-contrainte dans les résultats principaux).

**Après ton accord** : je commence par P0 (socle Docker + Neo4j + template) et la rédaction de `docs/design.md` (ce document) dans le dépôt ; aucune note du vault n'est modifiée sans ta demande.
