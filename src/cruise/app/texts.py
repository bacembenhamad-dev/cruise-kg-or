"""French UI strings shared by the dashboard."""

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
