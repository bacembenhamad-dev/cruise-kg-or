"""French wording of the poster. No data value is typed here: they come from the CSVs and seed/.

Placeholders `{key}` are filled by `build.py` from `poster_numbers` and the seed loaders.
Sources: spec §1.1 (question, verbatim), §4 (models), §5 (KG), §6 (multi-objective), §9.1
(conclusions), §12 (limits, in `cruise.app.texts`), §13 (references);
`docs/experiments.md` (results).
"""

from typing import NamedTuple

HEADINGS: dict[str, str] = {
    "question": "Question de recherche",
    "data": "Données et graphe de connaissances",
    "models": "Modèles",
    "results": "Résultats",
    "answer": "Réponse à la question",
    "limits": "Limites et pistes",
    "references": "Références et sources",
}

# Spec §1.1, verbatim.
QUESTION = (
    "Dans quelle mesure le couplage d'un graphe de connaissances maritime (navire, ports, "
    "réglementation, météo) avec les méthodes de RO du cours — plus courts chemins et "
    "programmation linéaire avec dualité — améliore-t-il la décision de navigation d'un "
    "paquebot sur une croisière réelle de 7 nuits en Méditerranée occidentale, par rapport au "
    "planning publié et par rapport à une optimisation sans contexte ?"
)
DECISIONS_TITLE = "Décisions"
# (icon in art/, title, wording)
DECISIONS: tuple[tuple[str, str, str], ...] = (
    ("route", "Route", "entre deux ports"),
    ("hours", "Heures et vitesse", "de chaque leg, dans les créneaux portuaires"),
    ("recovery", "Reprise", "mesure à prendre en cas de perturbation"),
    ("tradeoff", "Arbitrage", "coût (carburant + EU ETS), sécurité, confort, temps à terre"),
)

STATUS_TAGS: dict[str, str] = {"verified": "[F]", "calculated": "[C]", "assumed": "[H]"}
UNITS: dict[str, str] = {
    "MW/kn^3": "MW/kn³",
    "EUR/tCO2": "€/t CO₂",
    "EUR/h": "€/h",
    "1/m^2": "m⁻²",
    "-": "",
}
PORT_NAMES: dict[str, str] = {
    "MRS": "Marseille",
    "BCN": "Barcelone",
    "LGO": "La Goulette",
    "PMO": "Palerme",
    "NAP": "Naples",
    "LIV": "Livourne",
}

SHIP = (
    '<b>Navire</b> <span class="tag F">[F]</span> : {name} (IMO {imo}), longueur hors-tout '
    "{loa} m, jauge brute {gt} GT, {pax_double} passagers en occupation double ({pax_max} au "
    "maximum)."
)
ITINERARY = (
    '<b>Itinéraire publié</b> <span class="tag F">[F]</span> : {ports}. Arrivée finale '
    'non publiée <span class="tag NV">[NV]</span>, supposée {t_end} après le départ '
    '<span class="tag H">[H]</span>.'
)
SOURCES = (
    "<b>Sources</b> : navire — Bureau Veritas, Wikipedia (BV Fleet), CruiseMapper ; horaires — "
    "Cruisebound ; distances — NGA Pub. 151 ; ports — MedCruise, Global Ports Holding, "
    "CruiseMapper ; réglementation — textes OMI, UE, France, Espagne, Italie ; côtes — Natural "
    "Earth ; aires marines italiennes — OpenStreetMap. <b>Météo figée</b> : {synthetic} ; "
    "champs historiques Open-Meteo rejoués aux dates de la croisière "
    '<span class="tag H">[H]</span> : {replays}.'
)
ENERGY = (
    "<b>Modèle énergétique</b> (diesel-électrique) : aucune consommation publique "
    '<span class="tag NV">[NV]</span>, d\'où P(v) = P<sub>h</sub> + k·v<sup>n</sup> et '
    "carburant = SFOC × énergie ; {params}. Fioul lourd, épurateur supposé hybride "
    '<span class="tag H">[H]</span>.'
)
ENERGY_PARAMS: tuple[tuple[str, str], ...] = (
    ("k_prop", "k"),
    ("n_exp", "n"),
    ("p_hotel_mw", "P<sub>h</sub>"),
    ("sfoc_t_per_mwh", "SFOC"),
)
KG_CAPTION = (
    "Schéma Neo4j (extrait) : labels du cours (rouge) et labels ajoutés pour les modèles (gris, *)."
)
KG_FEEDS = (
    "<b>Le KG alimente les modèles</b> : zones interdites (Q8) → M1 ; φ ETS par leg (Q2) → "
    "M1, M2 ; règles à quai (Q9) → M2 ; taxe d'escale (Q10) → M2-DAG ; ports, mesures et règles "
    "des options (Q1, Q6, Q11) → M3. <b>Et le tableau de bord</b> : zones traversées (Q3) ; page "
    "« Méthode &amp; sources », section « Provenance (Q7) ». "
    "Q1 signale le conflit de sources sur le tirant d'eau de La Goulette."
)


class ModelBox(NamedTuple):
    """One model box: title, course chapter, HTML equations, notes, seed parameters, figure."""

    key: str
    title: str
    chapter: str
    equations: tuple[str, ...]
    notes: tuple[str, ...]
    params: tuple[tuple[str, str, str], ...] = ()  # (parameters.csv name, label, separator)
    figure: str = ""
    figure_title: str = ""  # title of the continuation box when the figure sits apart
    figure_chapter: str = ""


MODELS: tuple[ModelBox, ...] = (
    ModelBox(
        "m1",
        "M1 — Routage météo d'un leg (Moore-Dijkstra)",
        "Ch7",
        (
            "c<sub>u</sub> = (p<sub>k</sub> + <span class=up>EF</span>·P<sub>EUA</sub>·"
            "φ<sub>k</sub>)·<span class=up>SFOC</span>·k·ρ<sub>u</sub>·d<sub>u</sub>·"
            "v̄<sup>n−1</sup> + λ<sub>C</sub>·(d<sub>u</sub>/v̄)·𝟙[H<sub>u</sub> &gt; "
            "H<sup>comf</sup>], ρ<sub>u</sub> = 1 + κH<sub>u</sub><sup>2</sup>",
            "U′ = {u ∈ U : H<sub>u</sub> ≤ H<sup>safe</sup>, W<sub>u</sub> ≤ W<sup>safe</sup>, "
            "u hors des aires marines italiennes et de leur zone tampon}",
        ),
        (
            "Sécurité et droit = élagage d'arcs, pas une pénalité ; c<sub>u</sub> ≥ 0 ⇒ Dijkstra "
            "valide. Écrit à la main (tas binaire), vérifié par NetworkX et Bellman-Ford ; point "
            "fixe avec M2 sur les heures de passage.",
        ),
        (
            ("h_safe_m", "H<sup>safe</sup>", " = "),
            ("w_safe_kn", "W<sup>safe</sup>", " = "),
            ("h_comf_m", "H<sup>comf</sup>", " = "),
            ("kappa_wave_per_m2", "κ", " = "),
            ("lambda_comf_eur_per_h", "λ<sub>C</sub>", " = "),
        ),
    ),
    ModelBox(
        "m2",
        "M2 — Horaires et vitesses : PL + dualité",
        "Ch1–Ch6",
        (
            "f<sub>k</sub>(t) = <span class=up>SFOC</span>·k·d<sub>k</sub><sup>n</sup>·"
            "t<sup>1−n</sup> <span class=up>(convexe, décroissante)</span>",
            "y<sub>k</sub> ≥ f<sub>k</sub>(τ<sub>k,j</sub>) + f′<sub>k</sub>(τ<sub>k,j</sub>)·"
            "(t<sub>k</sub> − τ<sub>k,j</sub>), j = 1..J",
            "<span class=up>min</span> ∑<sub>k</sub> c(φ<sub>k</sub>)(y<sub>k</sub> + "
            "h<sub>k</sub>) + ∑<sub>i</sub> c(φ<sub>i</sub><sup>berth</sup>) h<sub>i</sub> − "
            "∑<sub>i</sub> w<sub>i</sub>(D<sub>i</sub> − A<sub>i</sub>)",
            "A<sub>k</sub> = D<sub>k−1</sub> + t<sub>k</sub> ; d<sub>k</sub>/v<sub>k</sub>"
            "<sup>max</sup> ≤ t<sub>k</sub> ≤ d<sub>k</sub>/v<sup>min</sup> ; a<sub>i</sub>"
            "<sup>−</sup> ≤ A<sub>i</sub> ≤ a<sub>i</sub><sup>+</sup> ; b<sub>i</sub><sup>−</sup>"
            " ≤ D<sub>i</sub> ≤ b<sub>i</sub><sup>+</sup> ; D<sub>i</sub> − A<sub>i</sub> ≥ "
            "s<sub>i</sub><sup>min</sup>",
        ),
        (
            "Tangentes : sous-estimation bornée de f<sub>k</sub>. Contraintes « ≥ » (créneaux, "
            "escale minimale) ⇒ Phase I / Big M (Ch6). HiGHS, vérifié par un simplexe tableau "
            "maison (Phase I/II, règle de Bland, Ch3–Ch4).",
            "Dual π<sub>i</sub> de D<sub>i</sub> − A<sub>i</sub> ≥ s<sub>i</sub><sup>min</sup> = "
            "€ par heure d'escale en plus (Ch5). φ<sub>k</sub> lu dans le KG (Q2) : couverture "
            "ETS réduite vers et depuis la Tunisie.",
        ),
        (
            ("window_tol_h", "créneaux publiés", " ± "),
            ("v_min_kn", "v<sup>min</sup>", " = "),
            ("eua_eur", "P<sub>EUA</sub>", " = "),
        ),
        "e2_lp2d",
        "M2 — Lecture géométrique du PL",
        "Ch2",
    ),
    ModelBox(
        "dag",
        "M2-DAG — Horaires par plus court chemin (rangs)",
        "Ch7–Ch8",
        (
            "(i−1, <span class=up>dep</span>, τ) → (i, <span class=up>arr</span>, τ′) si "
            "d<sub>k</sub>/(τ′ − τ) ∈ [v<sup>min</sup>, v<sub>k</sub><sup>max</sup>], "
            "<span class=up>coût</span> c<sup>sail</sup>(τ, τ′)",
            "(i, <span class=up>arr</span>, τ) → (i, <span class=up>dep</span>, τ″) si "
            "τ″ − τ ≥ s<sub>i</sub><sup>min</sup>, <span class=up>coût</span> "
            "c<sup>quai</sup>·(τ″ − τ) − w<sub>i</sub>(τ″ − τ) + <span class=up>taxe</span>"
            "<sub>i</sub>(τ″ − τ)",
            "<span class=up>PL</span><sub>tangentes</sub> ≤ <span class=up>OPT</span>"
            "<sub>continu</sub> ≤ <span class=up>DAG</span><sub>Δ</sub>",
        ),
        (
            "Instants au pas Δ ; le temps croît le long des arcs ⇒ graphe sans circuit : plus "
            "court chemin par rangs exact quels que soient les signes, en temps linéaire (ordre "
            "du temps), vérifié par Bellman-Ford (Ch8). c<sup>quai</sup> = carburant et ETS à "
            "quai par heure ; un arc d'escale n'est négatif que si w<sub>i</sub> dépasse ce coût, "
            "jamais si w<sub>i</sub> = 0 ; Dijkstra ne s'applique alors plus, les rangs si. "
            "Coût non convexe admis : taxe de croisière de Barcelone en escalier.",
        ),
        (("shore_value_eur_per_h", "w<sub>i</sub>", " = "),),
    ),
    ModelBox(
        "m3",
        "M3 — Reprise de planning (énumération exacte)",
        "Ch1 + énumération",
        ("sécurité ≻ conformité ≻ escales perdues ≻ escales changées ≻ coût",),
        (
            "Une Situation du KG (tempête, port fermé, conflit de tirant d'eau) déclenche les "
            "options de ses Measure (Q6) : conserver, retarder, réduire l'escale, sauter, "
            "substituer par un port compatible (Q1), permuter. Chaque option = M1 + M2-DAG, "
            "infaisable si une contrainte dure tombe ; choix lexicographique ci-dessus, exact "
            "sur l'ensemble d'options défini et seulement sur lui. Avec w<sub>i</sub> = 0, une "
            "heure à terre perdue ne coûte rien dans ce choix : E6 fait varier w<sub>i</sub>.",
        ),
    ),
    ModelBox(
        "eps",
        "Multi-objectif — ε-contrainte",
        "Ch5",
        (
            "<span class=up>min</span> f<sub>1</sub> <span class=up>s.c.</span> f<sub>2</sub> ≥ "
            "ε, f<sub>2</sub> = ∑<sub>i</sub>(D<sub>i</sub> − A<sub>i</sub>)",
        ),
        (
            "f<sub>1</sub> = coût carburant + ETS (€), f<sub>2</sub> = heures à terre. Chaque ε "
            "est un PL ; le dual de la contrainte ε est la pente du front de Pareto (€ par heure "
            "à terre). Sécurité = contrainte dure ; CO₂ proportionnel au carburant ⇒ indicateur.",
        ),
        figure="e1_pareto_calm",
    ),
)

CAPTIONS: dict[str, str] = {
    "e2_lp2d": (
        "Coupe du PL M2 à deux legs autour de La Goulette : bornes de vitesse, créneaux et "
        "escale minimale découpent {shape} ; contours = coût exact ; l'étoile est l'optimum "
        "M2{vertex}."
    ),
    "e1_pareto_calm": (
        "E1 — Front de Pareto coût / heures à terre (scénario calme), étiquettes : pente duale "
        "en €/h."
    ),
    "e3_routes": (
        "Carte — E3, tempête (Mistral rejoué) au seuil de sensibilité {storm_h_max} : route "
        "publiée et route de la mesure retenue {e3_measure}."
    ),
    "e2_bracket_calm": (
        "Encadrement — E2, scénario calme : écart à OPT du PL (J tangentes) et du DAG (pas Δ)."
    ),
    "e5_routes_zones": (
        "Ablation — E5 : routes avec le contexte complet et sans les zones du KG ; zone "
        "interdite IT_MPA en rouge."
    ),
}
STORM_H_MAX = (
    'H<sub>max</sub>\u00a0=\u00a0<span class="n">{value}</span> <span class="tag H">[H]</span>'
)
SAFE_STATUS: dict[str, str] = {"faisable": "<b>faisable</b>", "infaisable": "<b>infaisable</b>"}
# E5 zones ablation: the no-go crossings are also net missed alerts, so never add the two counts.
E5_ZONES_SAME = "{v} legs en zone interdite (IT_MPA), seules alertes nettes manquées"
E5_ZONES_MORE = "{net} alertes nettes manquées, dont {v} legs en zone interdite (IT_MPA)"
E5_ZONES_DASH = "legs en zone interdite (IT_MPA) : {v} ; alertes nettes manquées : {net}"
SHAPE_TRIANGLE = "un triangle"
SHAPE_POLYGON = "un polygone à {n} sommets"
SHAPE_UNKNOWN = "un polygone"
VERTEX_YES = ", l'un de ses sommets"

RESULTS_INTRO = (
    "Valeurs lues dans les sorties de <code>make experiments</code> : résultats du modèle sous "
    "ses hypothèses ; « — » = valeur absente."
)
RESULTS_COLUMNS = ("Exp.", "Résultat mesuré", "Conclusion légitime")


class ResultRow(NamedTuple):
    """One row of the results table: experiment, measured template, conclusion."""

    exp: str
    name: str
    measured: str
    conclusion: str


RESULTS: tuple[ResultRow, ...] = (
    ResultRow(
        "E0",
        "Calibration",
        "Legs dans la tolérance de Pub. 151 : {e0_legs_ok}.",
        "le modèle est plausible, <b>pas</b> validé contre la réalité du navire",
    ),
    ResultRow(
        "E1",
        "Publié vs optimisé",
        "M2 vs publié : {e1_gain_calm} (calme), {e1_gain_jul_2025} (juillet), "
        "{e1_gain_mistral_2025_03} (Mistral) ; carburant {e1_fuel_calm} (calme), sous la "
        "littérature. Selon l'arrivée finale supposée [H] : de {e1_arrival_small} à "
        "{e1_arrival_large}. Legs publiés dans les limites : {e1_pub_in_limits} (Hs max "
        "{e1_pub_hs_max}).",
        "gain <b>sous les hypothèses du modèle</b>",
    ),
    ResultRow(
        "E2",
        "Encadrement",
        "PL ≤ OPT ≤ DAG {e2_bracket_ok} sur {e2_rows} lignes.",
        "cohérence mathématique des deux méthodes",
    ),
    ResultRow(
        "E3",
        "Tempête (Mistral rejoué)",
        "Tempête déclenchée au seuil de sensibilité {storm_h_max} ; à {h_safe}, itinéraire "
        "publié sans mesure : {e3_safe_status}. Mesure retenue : {e3_measure} ; Hs max "
        "{e3_hs_max_u}, retard max {e3_delay_max_u}, {e3_exposure_u} au-dessus de "
        "H<sup>comf</sup>{e3_exposure_rank}.",
        "valeur de la prise en compte de la météo <b>dans ce scénario</b>",
    ),
    ResultRow(
        "E4",
        "Réglementation",
        "Coût total (calme) : {e4_total_eua_0} à EUA\u00a0{eua_low}\u00a0€/t → "
        "{e4_total_eua_150} à {eua_high}\u00a0€/t ; legs couverts à 50\u00a0% par l'ETS qui "
        "accélèrent : {e4_half_legs_faster}{e4_blocked}.",
        "sensibilité de la décision aux règles",
    ),
    ResultRow(
        "E5",
        "Ablation du contexte (KG)",
        "Sans zones : {e5_zones} ; φ uniforme : erreur d'estimation ETS {e5_ets_error}, "
        "mais regret de décision {e5_ets_regret} ; sans filtre portuaire : {e5_incompatible} "
        "choix incompatibles.",
        "valeur du <b>contexte</b> (pas du SGBD)",
    ),
    ResultRow(
        "E6",
        "Sensibilité",
        "τ de Kendall minimal du classement M3 (tempête au seuil {storm_h_max}) : "
        "{e6_tau_min} ({e6_rows} lignes, base comprise) ; stabilité en partie construite "
        "(paliers lexicographiques). {e6_shore}",
        "robustesse au <b>modèle de carburant</b>, pas au prix d'une heure à terre",
    ),
)

# Built from the same CSV values as the table: E1 answers the first comparison, E5 the second.
ANSWER: tuple[tuple[str, str], ...] = (
    (
        "Face au planning publié",
        "Gain modeste : {e1_gain_calm} de coût et {e1_fuel_calm} de carburant (calme), à heures à "
        "terre égales. Le temps est mieux réparti entre les legs.",
    ),
    (
        "Face à une optimisation sans contexte",
        "Le graphe apporte surtout la <b>conformité</b> : sans lui, {e5_violations} legs "
        "traversent une zone interdite et le port de remplacement choisi est incompatible dans "
        "{e5_incompatible} des fermetures testées. Sur le coût, l'écart de décision n'est que de "
        "{e5_ets_regret}.",
    ),
    (
        "Pour décider",
        "Le dual donne le prix d'une heure à terre et M3 classe les mesures de reprise, mais le "
        "choix final dépend de la valeur que la compagnie donne à cette heure.",
    ),
)
E3_MOST_EXPOSED = " (la plus exposée des options faisables)"
E4_BLOCKED = " ; {legs} est déjà au plus court que permettent ses créneaux"
E6_SHORE_CHANGE = (
    "À {w_same} par heure à terre [H], la mesure retenue ne change pas ; à {w_change}, M3 choisit "
    "{measure}."
)
E6_SHORE_SAME = "La mesure retenue ne change pas jusqu'à {w_same} par heure à terre [H]."

LIMITS_TITLE = "Limites"
LEADS_TITLE = "Pistes"


class Reference(NamedTuple):
    """One reference of spec §13 and what it is used for here (spec §2.5)."""

    authors: str
    year: str
    note: str
    doi: str


REFERENCES: tuple[Reference, ...] = (
    Reference(
        "Peng et al.", "2024", "KG de décision, Neo4j", "10.12305/j.issn.1001-506X.2024.12.20"
    ),
    Reference(
        "Deryck et al.", "2019", "règle → contrainte → optimiseur", "10.1007/978-3-030-31095-0_4"
    ),
    Reference(
        "Fagerholt, Laporte & Norstad",
        "2010",
        "horaires sur graphe acyclique",
        "10.1057/jors.2009.77",
    ),
    Reference("Hvattum et al.", "2013", "vitesse, problème convexe", "10.1002/net.21503"),
    Reference("Huotari et al.", "2021", "vitesse sur horaire fixe", "10.3390/jmse9070730"),
    Reference("Brouer et al.", "2013", "reprise de planning", "10.1016/j.ejor.2012.08.016"),
    Reference("Haimes et al.", "1971", "ε-contrainte", "10.1109/TSMC.1971.4308298"),
    Reference("Mannarini et al.", "2024", "VISIR-2, routage météo", "10.5194/gmd-17-4355-2024"),
)
ATTRIBUTIONS = (
    "<b>Données</b> : météo Open-Meteo (CC BY 4.0) ; distances NGA Pub. 151 ; côtes Natural "
    "Earth ; aires marines italiennes © contributeurs OpenStreetMap (ODbL)."
)
LEGEND_TITLE = "Statut des valeurs"
LEGEND: tuple[tuple[str, str], ...] = (
    ("F", "vérifié"),
    ("C", "calcul"),
    ("H", "hypothèse"),
    ("NV", "non vérifié"),
)
HERO_CREDIT = "Illustration, pas à l'échelle"
FOOTER_TAG = "Projet étudiant"
MOTTO = "Le graphe donne le contexte, la recherche opérationnelle prend la décision."
SUPERVISOR = "Encadrement : {supervisor}"
