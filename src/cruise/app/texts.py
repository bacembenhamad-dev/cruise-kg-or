"""French UI strings shared by the dashboard."""

import math
from typing import NamedTuple


class PageSpec(NamedTuple):
    """One dashboard page: file under `app/`, sidebar title and icon."""

    path: str
    title: str
    icon: str


PAGES: tuple[PageSpec, ...] = (
    PageSpec("views/ship.py", "Fiche navire", ":material/directions_boat:"),
    PageSpec("views/map.py", "Carte & itinéraire", ":material/map:"),
    PageSpec("views/optimise.py", "Optimisation & Pareto", ":material/tune:"),
    PageSpec("views/compare.py", "Scénarios comparés", ":material/compare_arrows:"),
    PageSpec("views/alerts.py", "Alertes & conformité", ":material/warning:"),
    PageSpec("views/method.py", "Méthode & sources", ":material/menu_book:"),
)

SCENARIO_LABELS: dict[str, str] = {
    "calm": "Calme (synthétique)",
    "jul_2025": "Juillet 2025 (rejeu)",
    "mistral_2025_03": "Mistral 28–31/03/2025 (rejeu)",
}

EGCS_LABELS: dict[str, str] = {"hybrid": "Hybride", "open_loop": "Boucle ouverte"}

SIDEBAR_NOTE = "Résultats de modèle sous hypothèses : voir « Méthode & sources »."

KG_DOWN = "Neo4j injoignable ({}) : lancez `make up` puis `make seed`."
KG_HINT = " Si le graphe est vide, lancez ensuite `make seed`."
KG_EMPTY = "Graphe de connaissances vide : lancez `make seed`."
NO_ROUTE = "Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : {}"
INFEASIBLE = "M2 : aucun horaire ne respecte les fenêtres : {}"
NO_FRONT = (
    'Aucun front enregistré pour ce scénario : lancez `make pareto SCENARIO={} ARGS="--save"`.'
)
FIXED_ROUTES = "Routes M1 figées au plan de base : seule la PL M2 est re-résolue."
WEIGHTED_SUM = (
    "Somme pondérée : elle ne trouve que les points supportés du front (Das & Dennis, 1997). "
    "Le front exact est celui de l'ε-contrainte ci-dessous."
)
HIGHS_DUALS = "Duals de la PL résolue par HiGHS (SciPy), pas par le simplexe maison."
REPLAY_NOTE = (
    "Les scénarios « rejeu » appliquent des champs météo de 2025 aux dates de la croisière : "
    "ce ne sont pas des conditions observées pendant cette croisière."
)


def fr_num(x: float, decimals: int = 0) -> str:
    """French number: narrow no-break space (U+202F) for thousands, comma decimals, NaN as —."""
    if math.isnan(x):
        return "—"
    if round(x, decimals) == 0:
        x = 0.0
    return f"{x:,.{decimals}f}".translate(str.maketrans({",": " ", ".": ","}))


# Spec §12, "Limites à afficher" and "Pistes", plus the two assumptions E1 and E6 test.
LIMITS: tuple[str, ...] = (
    "Pas d'optimum global (décomposition).",
    "Modèle carburant calibré sans donnée constructeur.",
    "Météo rejouée.",
    "Seuils de confort/sécurité = politique supposée.",
    "Gains attendus modestes.",
    "Arrivée finale à Marseille non publiée, donc supposée (E1).",
    "Heure à terre comptée 0 € par défaut : le choix de M3 en dépend (E6).",
)
LEADS: tuple[str, ...] = (
    "Modèle unifié espace-temps (Wang et al. 2019).",
    "Calibration sur données AIS.",
    "RAO du navire pour le confort réel.",
    "Courant de quai et FuelEU au niveau flotte.",
)

# Spec §10, academic alignment matrix (Markdown cells, rendered by st.table).
METHOD_COLUMNS = [
    "Composant",
    "Chapitre",
    "Méthode enseignée",
    "Extension externe",
    "Justification",
]
METHOD_ROWS: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "Formulation de M2",
        "Ch1",
        "variables de décision, objectif, contraintes ; schéma « ressources → ≤ / besoins → ≥ »",
        "approximation tangente d'une fonction convexe",
        "linéariser le coût cubique",
    ),
    (
        "Lecture géométrique",
        "Ch2",
        "polyèdre, sommets, cas optimal/infini/non borné",
        "—",
        "figure poster : PL à 2 legs",
    ),
    ("Forme standard", "Ch3", "variables d'écart, ≥ → ×(−1)", "—", "M2 mis en forme standard"),
    (
        "Résolution",
        "Ch4",
        "simplexe dictionnaire/tableau, ratio, **Bland**",
        "HiGHS",
        "simplexe maison = vérificateur",
    ),
    (
        "Démarrage",
        "Ch6",
        "**Phase I / Big M** (contraintes ≥)",
        "—",
        "les fenêtres créent des ≥ ⇒ Phase I nécessaire",
    ),
    (
        "Interprétation",
        "Ch5",
        "dualité forte, **complémentarité**, **prix marginaux**, **sensibilité**",
        "KKT (lecture convexe)",
        "€ par heure d'escale ; pente du Pareto",
    ),
    (
        "Routage",
        "Ch7",
        r"**Moore-Dijkstra** ($\pi$), preuve « poids positifs », complexité tas",
        "dépendance temporelle par point fixe",
        "M1",
    ),
    (
        "Horaires",
        "Ch7",
        "**rang** + plus court chemin sur graphe sans circuit",
        "discrétisation temporelle (Fagerholt 2010)",
        "M2-DAG ; arcs négatifs possibles si $w_i$ est élevé",
    ),
    (
        "Vérification",
        "Ch8",
        r"**Bellman-Ford** (DP $\text{OPT}(i,v)$, détection de circuit absorbant)",
        "—",
        "oracle du DAG et de M1",
    ),
    ("Distances", "Ch8", "Floyd (cité)", "implémentation complète", "M0 + contrôle des données"),
    ("Multi-objectif", "Ch5", "duals", "**ε-contrainte**, Pareto", "pente = dual"),
    (
        "Reprise",
        "Ch1 + énumération",
        "formulation, (PLNE annoncée, Série Q20)",
        "actions VSRP",
        "M3 exact sur un ensemble fini",
    ),
    ("Flots", "Ch9", "Ford-Fulkerson, coupe min", "—", "**non utilisé**, justification §3"),
    ("Outils", "TP Python", "`linprog`, PuLP", "HiGHS, NetworkX, Neo4j", "notebook semaine 4"),
)


class Equation(NamedTuple):
    """One model equation: Markdown title, course chapter and LaTeX body for st.latex."""

    title: str
    chapter: str
    latex: str


# Equations as coded; docs/model.md lists where they differ from spec §4 and §6.
EQUATIONS: tuple[Equation, ...] = (
    Equation(
        "M1 — coût d'arc",
        "Ch7",
        r"\begin{gathered} c_u = \underbrace{(p_k+\text{EF}\cdot P_{EUA}\cdot\varphi_k)\,"
        r"\text{SFOC}\,k\,\rho_u\,d_u\,\bar v^{\,n-1}}_{\text{carburant + ETS à vitesse }\bar v}"
        r" + \lambda_C\, \frac{d_u}{\bar v}\,\mathbb 1[H_u>H^{comf}] \\"
        r" \rho_u=1+\kappa H_u^2 \end{gathered}",
    ),
    Equation(
        "M2-PL — carburant de propulsion $f_k(t)$",
        "Ch1",
        r"f_k(t)=\text{SFOC}\cdot k\,d_k^{\,n}\,t^{\,1-n}",
    ),
    Equation(
        "M2-PL — coupe tangente",
        "Ch1",
        r"y_k \ \ge\ f_k(\tau_{k,j}) + f_k'(\tau_{k,j})\,(t_k-\tau_{k,j}),\quad j=1..J",
    ),
    Equation(
        "M2-PL — objectif",
        "Ch1",
        r"\begin{gathered} \min\ \sum_k c(\varphi_k)\,(y_k+h_k)\ +\ \sum_i c(\varphi_i^{berth})"
        r"\,h_i\ -\ \sum_i w_i\,(D_i-A_i) \\ c(\varphi)=p+C_f\,P_{EUA}\,\varphi \end{gathered}",
    ),
    Equation(
        "M2-PL — contraintes",
        "Ch1, Ch6",
        r"\begin{gathered} A_k = D_{k-1} + t_k \ ;\ d_k/v^{max}_k \le t_k \le d_k/v^{min}"
        r" \ ;\ a_i^-\le A_i\le a_i^+ \\ b_i^-\le D_i\le b_i^+ \ ;\ D_i-A_i\ge s_i^{min}"
        r" \ ;\ D_0=T_0 \ ;\ A_m=T_{end} \end{gathered}",
    ),
    Equation("Sensibilité $z^*(b+t)$", "Ch5", r"z^*(b+t)=z^*+\sum y_i^* t_i"),
    Equation(
        "ε-contrainte",
        "Ch5",
        r"\min f_1 \quad \text{s.c.} \quad f_2\ge\varepsilon_2,\qquad f_2=\sum_i (D_i-A_i)",
    ),
    Equation(
        "M2-DAG — arcs de navigation et d'escale",
        "Ch7",
        r"\begin{gathered} (i{-}1,\text{dep},\tau)\to(i,\text{arr},\tau')\ \text{si}\ "
        r"d_k/(\tau'-\tau)\in[v^{min},v^{max}_k],\ \text{coût}\ c^{sail}(\tau,\tau') \\"
        r" (i,\text{arr},\tau)\to(i,\text{dep},\tau'')\ \text{si}\ \tau''-\tau\ge s_i^{min},"
        r"\ \text{coût}\ (c^{quai}_i-w_i)(\tau''-\tau)+\text{taxe}_i(\tau''-\tau) \end{gathered}",
    ),
    Equation(
        "M3 — choix lexicographique",
        "Ch1 + énumération",
        r"\text{sécurité} \succ \text{conformité} \succ \text{escales perdues} \succ "
        r"\text{escales changées} \succ \text{coût}",
    ),
)

SHIP_FACTS: dict[str, str] = {
    "loa_m": "Longueur hors-tout (m)",
    "beam_m": "Largeur (m)",
    "draft_m": "Tirant d'eau (m)",
    "gt": "Jauge brute (GT)",
    "pax_double": "Passagers (occupation double)",
    "pax_max": "Passagers (maximum)",
    "v_service_kn": "Vitesse de service (kn)",
    "v_max_kn": "Vitesse maximale (kn)",
}
ENERGY_PARAMS = ("k_prop", "n_exp", "p_hotel_mw", "sfoc_t_per_mwh")

COMPAT_LABELS: dict[str, str] = {
    "port_id": "Port",
    "name": "Nom",
    "ok_conservative": "Compatible (prudent)",
    "ok_optimistic": "Compatible (optimiste)",
    "conflict": "Sources contradictoires",
    "reason": "Motif",
    "ships_per_day": "Navires/jour max",
}

PROVENANCE_LABELS: dict[str, str] = {
    "Ship": "Navire",
    "Port": "Port",
    "PortConstraint": "Contrainte portuaire",
    "Regulation": "Réglementation",
    "Route": "Route",
    "Leg": "Leg",
}
PROVENANCE_DEFAULTS: dict[str, str] = {
    "Ship": "9760512",
    "Port": "LGO",
    "Regulation": "EU_ETS",
    "Route": "MSC-MERAVIGLIA-2026-07-20",
}

CONFLICT_WARNING = "Sources contradictoires pour {name} ({port_id}) : {reason}"
SITUATION_LABELS: dict[str, str] = {
    "STORM_LEG": "Tempête sur un leg",
    "PORT_CLOSED": "Port fermé",
    "DRAFT_CONFLICT": "Conflit de tirant d'eau",
}
NO_RUNS = (
    'Aucun run enregistré : lancez `make schedule SCENARIO=<id> ARGS="--save"` '
    'ou `make pareto SCENARIO=<id> ARGS="--save"`.'
)
DIFFERENT_LEGS = "Ces deux runs n'ont pas les mêmes trajets : comparaison impossible."
SAME_RUN = "Choisissez deux runs différents."
M3_PROMPT = (
    "Choisissez les situations et les ports fermés, puis cliquez sur « Évaluer les options »."
)
SNAPSHOT = "Météo hors de la fenêtre du scénario : {}"
CHOICE = "Choix lexicographique (sécurité > conformité > escales > coût) : {} — {} €"
NO_FEASIBLE = "Aucune option faisable pour cette situation."
OTHERS_CLOSED = (
    "Les autres ports fermés restent fermés dans chaque option "
    "(situations combinées non traitées) : {}"
)
UNKNOWN_SCENARIO = "Scénario absent du graphe : relancez `make seed`."
Q3_LABELS: dict[str, str] = {
    "seq": "Leg",
    "zone_id": "Zone",
    "zone_label": "Famille",
    "zone_type": "Type",
    "nm_inside": "Distance dedans (nm)",
    "binding": "Contraignante",
    "regulations": "Réglementations",
    "hs_max": "Hs max (m)",
    "wind_max": "Vent max (kn)",
    "alert_level": "Alerte",
    "window_start_h": "Début (h)",
    "window_end_h": "Fin (h)",
}

FRONT_CAPTION = "Front enregistré : scénario {}, H_max = {} m, EGCS {}."
FRONT_MISMATCH_PREFIX = "Ce front ne suit pas la barre latérale"
FRONT_MISMATCH = (
    f"{FRONT_MISMATCH_PREFIX} : il a été enregistré à H_max = {{}} m, EGCS {{}} "
    "(barre latérale : H_max = {} m, EGCS {})."
)
ZONE_WIDE_NOTE = (
    "Alertes par zone : maxima sur toute la fenêtre de la croisière, que l'itinéraire "
    "traverse la zone ou non. La vue le long de l'itinéraire est le tableau Q3 ci-dessous."
)
