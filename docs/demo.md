# Démo live — 5 minutes

## Objectif

Répondre en 5 minutes à la question de recherche, sur le tableau de bord : qu'apporte le graphe de connaissances couplé à la RO, par rapport au planning publié, puis par rapport à une optimisation sans contexte ?

Le fil : données et conflit de sources (1) → plan publié contre plan optimisé (2) → sensibilité au carbone (3) → prix d'une heure à terre (4) → tempête (5) → reprise (6) → réponse (7).

## Avant la démo

1. `make up`, puis `make app`, puis ouvrir http://localhost:8501.
2. Vérifier que les fronts ε enregistrés existent, car l'étape 4 les lit : `make compare ARGS="--list"` doit lister des runs `kind` = `pareto`, `scenario_id` = `calm`. Sinon, lancer `make pareto SCENARIO=calm ARGS="--comfort --save"`. Ne pas lancer `make test-int` avant la démo : il efface les runs enregistrés.
3. Chauffer les caches (une fois, sans recharger la page ensuite : un rechargement remet la barre latérale à zéro) :
   1. Ouvrir « Optimisation & Pareto » avec le scénario « Calme (synthétique) » (premier plan : plusieurs secondes).
   2. Dans la barre latérale, choisir « Mistral 28–31/03/2025 (rejeu) » dans « Scénario météo », puis mettre « Hs maximale admise (m) » à 4,0, dans cet ordre : le plan Mistral à 5,0 m se calcule au passage (le champ est dans la barre latérale, visible sur toutes les pages).
   3. Sur « Alertes & conformité », cliquer une fois sur « Évaluer les options » (à froid : 8 à 22 s mesurées selon la charge du PC ; ensuite 1 s).
   4. Remettre « Scénario météo » sur « Calme (synthétique) » et « Hs maximale admise (m) » sur 5,0, puis revenir sur « Fiche navire ».
4. Ouvrir `outputs/experiments/e5_routes_zones.html` dans un second onglet pour l'étape 7 (hors ligne).
5. Garder `outputs/demo/` ouvert dans l'explorateur : c'est le repli (voir « Si ça plante »).

## Déroulé

Budgets : somme 4:45, soit 15 s de marge sur les 5:00.

Répétition du 2026-12-26 dans le nouvel ordre (étapes 3 à 6, navigateur intégré, 1440 × 900) ; les attentes datées du 2026-12-20 viennent de la répétition précédente. `Mesuré` donne deux temps :

- l'attente de l'application, chronométrée de chaque action jusqu'à `data-test-script-state = notRunning` ;
- le temps de parole du texte « À dire », estimé à 150 mots/min. Il n'a pas été chronométré à voix haute : le faire à la répétition orale.

Parole estimée : ≈ 2:52 au total. Le reste du budget couvre les attentes, les clics, le défilement et les pauses.

| # | Budget | Mesuré | Page | Action (clic exact) | À dire | À l'écran | Capture |
|---|---|---|---|---|---|---|---|
| 1 | 0:35 | app 0,6 s (défilement, 2026-12-20) ; parole ≈ 22 s | « Fiche navire » | Rester sur la page d'ouverture. Faire défiler jusqu'au sous-titre « Ports compatibles (Q1) ». | « Voici le navire et les paramètres du modèle, chacun avec son badge : vérifié, calculé ou hypothèse. Le tableau des ports vient de Neo4j : la requête Q1 donne les ports compatibles. Pour La Goulette, deux sources se contredisent sur le tirant d'eau : le graphe garde les deux et signale le conflit, il ne tranche pas en silence. » | Sous « Caractéristiques », les KPI avec badges (lus dans `seed/`). Sous « Ports compatibles (Q1) », le tableau (colonnes « Compatible (prudent) » et « Compatible (optimiste) », « Sources contradictoires ») et l'avertissement « Sources contradictoires pour … (LGO) : tirant d'eau ». | `01-fiche-navire.png` |
| 2 | 0:45 | app 0,4 s (2026-12-20) ; parole ≈ 27 s | « Optimisation & Pareto » | Cliquer « Optimisation & Pareto » dans la barre latérale (scénario « Calme (synthétique) », « Hs maximale admise (m) » = 5,0). | « Première comparaison : le planning publié. Avec la PL de M2, le coût baisse de 0,92 % (613 141 → 607 529 €) et le carburant de 0,85 %, un peu moins que les 1 à 3,5 % de la littérature. Le temps est redistribué entre les legs ; la durée totale est fixe, donc la charge hôtelière ne baisse pas. Tout est sous hypothèses, y compris l'heure d'arrivée finale, qui n'est pas publiée. » | Sous « Plan publié vs optimisé (M2-PL) », les KPI « Coût total (€) », « Carburant (t) », « CO₂ (t) », « Coût ETS (€) », « Heures à terre » avec leur écart. | `02-publie-vs-optimise.png` |
| 3 | 0:35 | app 1,4 + 1,1 s ; parole ≈ 24 s | « Optimisation & Pareto » | Faire défiler jusqu'à « Sensibilité : prix EUA et valeur d'une heure à terre ». Glisser le curseur « Prix de l'EUA (€/tCO₂) » vers 0, puis vers 150. | « Je ne relance que la PL, avec les routes figées : le coût carbone suit le prix du quota. À 0 €/t, l'ETS tombe à 0 ; à 150 €/t, le coût total passe à 699 974 €. Sur les deux legs couverts à 50 % par l'ETS, ceux de Tunisie, un seul accélère : l'autre est déjà au plus court que permettent ses créneaux. » | « Coût total au curseur (€) », « Coût ETS au curseur (€) », « Carburant au curseur (t) », « Heures à terre au curseur » avec leurs écarts ; tableau « Vitesse M2 (kn) » / « Vitesse au curseur (kn) » (leg 2 : 13,09 partout ; leg 3 : 14,24 → 14,33) ; légende « Routes M1 figées au plan de base ». | `03-curseur-eua.png` |
| 4 | 0:40 | app 0,8 s (point choisi dans « Point du front » ; clic sur la courbe non testé) ; parole ≈ 20 s | « Optimisation & Pareto » | Même page, mêmes réglages : faire défiler jusqu'à « Front de Pareto (ε-contrainte, runs enregistrés) ». Cliquer le 6e point de la courbe (ε = 54 h). | « Et si on donne plus de temps aux passagers ? Chaque point est un plan optimal pour un nombre d'heures à terre imposé. La pente du front est le prix dual : à 54 h, une heure à terre de plus coûte environ 5 430 €. Le dual et la différence finie concordent. » | Le tableau de KPI « Coût total (€) », « Heures à terre », « Hs max (m) » et « Pente duale (€/h) » ; le sélecteur « Point du front » (« ε = 54.00 h — … € », point décimal de l'application). | `04-pareto.png` |
| 5 | 0:45 | app 0,9 s, puis 0,3 s pour le scénario (2026-12-20 ; à froid 8,6 s) ; parole ≈ 25 s | « Alertes & conformité » | Cliquer « Alertes & conformité ». Dans la barre latérale, « Scénario météo » → « Mistral 28–31/03/2025 (rejeu) ». | « Et si la mer se dégrade ? Je rejoue le Mistral de mars 2025 sur les dates de la croisière : c'est un rejeu, pas une observation. Les zones passent en rouge, golfe du Lion et ouest de la Sardaigne, et en jaune. À la limite par défaut de 5 m, le plan publié reste faisable : la houle maximale rencontrée est de 4,28 m. » | Sous « Météo par zone », le tableau d'alertes et les bandeaux rouges (LION 5,6 m, SARDAIGNE_O 6,9 m) et jaunes ; la note « Les scénarios « rejeu » appliquent des champs météo de 2025… ». | `05-mistral-alertes.png` |
| 6 | 0:55 | app 0,8 + 1,0 s (« Évaluer les options » chauffé ; à froid 22 s) ; parole ≈ 33 s | « Alertes & conformité » | Dans la barre latérale, mettre « Hs maximale admise (m) » à 4,0. Faire défiler jusqu'à « Reprise de planning (M3) » ; cliquer « Évaluer les options ». | « 4 mètres n'est pas la limite de sécurité : c'est un seuil de sensibilité [H], là où la route M1 ne passe plus. M3 compare les mesures de reprise et choisit, par ordre lexicographique, de réduire l'escale de Barcelone de 4 h, pour 640 914 €. Ce coût inclut la taxe de Barcelone : il ne se compare pas à celui de M2. Et ce choix compte l'heure à terre à 0 € : à 3 500 €, M3 ne réduirait l'escale que de 2 h. » | Avertissement « Aucune route trouvée par M1 (pas une preuve d'infaisabilité) » ; tableau des options ; encadré vert « Choix lexicographique (sécurité > conformité > escales > coût) : Réduire l'escale de BCN de 4 h — 640 913,66 € ». La KPI « Hs max (m) » affiche 4,0 (valeur 3,96, arrondie à une décimale). | `06-reprise-m3.png` |
| 7 | 0:30 | aucune attente (onglet déjà ouvert) ; parole ≈ 21 s | Carte E5 (`e5_routes_zones.html`) ou poster | Passer à l'onglet de la carte E5, ou montrer la carte « Ablation — E5 » et l'encadré « Réponse à la question » du poster. | « Seconde comparaison : la même optimisation sans le graphe. Sans les zones, trois legs traversent une zone interdite ; sans le filtre portuaire, une fermeture sur cinq mène à un port incompatible. Ma réponse : face au planning publié, le gain est modeste ; face à une optimisation sans contexte, le graphe apporte surtout la conformité. » | Les routes « Contexte complet » et « Sans zones », et la zone interdite IT_MPA. | `07-ablation-e5.png` |
| | 4:45 | | | | | | |

À savoir pendant la démo :

- Le champ « Hs maximale admise (m) » affiche son séparateur décimal selon le navigateur ; saisir 4,0 ou 4.0, les deux marchent.
- Pareto (étape 4) passe avant la tempête : même page et mêmes réglages que l'étape 3. Pour y revenir après l'étape 6, remettre « Calme (synthétique) » et 5,0 : à H_max = 4,0 la page n'a plus de plan.
- Si le clic sur la courbe ne répond pas, choisir le point à la main dans « Point du front » (le sélecteur l'emporte sur le clic).

## Si ça plante

Chaque étape a sa capture de secours dans `outputs/demo/`. La dire telle quelle : « Voici la capture de cette étape, enregistrée en répétition. »

| # | Montrer | Dire |
|---|---|---|
| 1 | `01-fiche-navire.png` | « Le graphe garde les deux sources de La Goulette et signale le conflit de tirant d'eau. » |
| 2 | `02-publie-vs-optimise.png` | « Optimisé contre publié : −0,92 % sur le coût total, sous hypothèses. » |
| 3 | `03-curseur-eua.png` | « Le curseur ne relance que la PL ; les routes restent figées. » |
| 4 | `04-pareto.png` | « La pente du front est le prix dual d'une heure à terre. » |
| 5 | `05-mistral-alertes.png` | « Rejeu du Mistral 2025 ; à 5 m le plan publié reste faisable (Hs max 4,28 m). » |
| 6 | `06-reprise-m3.png` | « À 4,0 m, seuil de sensibilité et non limite de sécurité, M3 choisit de réduire l'escale de BCN de 4 h. » |
| 7 | `07-ablation-e5.png` | « Sans le graphe, trois legs traversent une zone interdite. » |

Si l'application ne démarre pas du tout : `make up` puis `make app` ; si Neo4j est injoignable, le tableau de bord le dit en rouge. Sans rien d'autre, dérouler les sept captures dans l'ordre et dire le même texte.

## Questions probables

**Pourquoi pas un TSPTW ?**
L'ordre des escales est celui d'une croisière vendue, donc fixe ; un TSPTW libre serait irréaliste. Il n'est pas enseigné non plus. Il est remplacé par M3, qui énumère un ensemble fini de mesures de reprise (spec §1.5 et §3).

**Pourquoi le gain n'est-il que d'environ 1 % ?**
Mesuré : −0,92 % de coût et −0,85 % de carburant sur le calme, sous la fourchette de 1–3,5 % de carburant de la littérature (E1). La durée totale est fixée, donc ralentir ne réduit pas la charge hôtelière d'un paquebot, contrairement à un cargo ; seul l'endroit où l'on passe le temps change (spec §4, M2-PL). Le modèle de carburant est de plus calibré sans donnée constructeur. Enfin, l'heure d'arrivée finale à Marseille n'est pas publiée : supposée à 160,8 h, elle fait varier le gain de −0,79 à −1,66 % entre 155,5 et 165 h.

**Pourquoi M3 réduit-il l'escale de Barcelone au lieu de retarder le départ ?**
Parce que l'heure à terre vaut 0 € par défaut [H] : le choix lexicographique finit par le coût, et réduire l'escale de 4 h est l'option la moins chère. C'est aussi la plus exposée à la houle (50,5 h au-dessus de 2,5 m) ; cette exposition est affichée, pas optimisée. E6 fait varier la valeur : à 3 000 €/h le choix ne change pas, à 3 500 et 6 000 €/h M3 ne réduit l'escale que de 2 h, à 8 000 €/h il retarde le départ de 2 h. Cette valeur est une décision de la compagnie, pas un résultat du modèle.

**Qu'apporte le graphe que des tables n'apporteraient pas ?**
Le contexte, pas le moteur de base de données. Ablation E5 : sans le facteur ETS par leg, l'estimation du coût ETS se trompe de 37 057 € mais le regret de décision n'est que de 10,74 € ; sans les zones, 3 legs traversent la zone interdite (IT_MPA), et ce sont les seules alertes nettes manquées ; sans le filtre portuaire, 1 substitution sur 5 est incompatible.

**Pourquoi Pelagos n'est-il pas une contrainte ?**
La zone PSSA de Méditerranée nord-occidentale (MEPC.380(80)), qui inclut le sanctuaire Pelagos, est recommandatoire : la réduction à 10–13 kn est volontaire. Le graphe la garde donc comme une zone d'alerte non contraignante : elle apparaît dans le tableau Q3, mais ne change ni les routes ni les vitesses. En faire une contrainte souple, activée quand des cétacés sont signalés, était prévu par la spec (§2.1) et n'est pas programmé.

**Pourquoi Dijkstra ne remplace-t-il pas les rangs dans M2-DAG ?**
Le graphe temporel est sans circuit, car le temps croît le long des arcs : le plus court chemin par rangs y est exact quels que soient les signes des coûts, en temps linéaire. Moore-Dijkstra, lui, exige des coûts positifs. Un arc d'escale coûte le carburant et l'ETS à quai, moins w·durée, plus la taxe de séjour : il n'est négatif que si w dépasse le coût horaire à quai. À la valeur par défaut w = 0 [H], aucun arc n'est négatif et Dijkstra marcherait aussi ; il échoue si w est élevé (`--w 5000` [H] : 190 des 567 arcs négatifs sur le calme, `docs/data-quality.md`). Les rangs couvrent les deux cas ; Bellman-Ford sert de vérification.
