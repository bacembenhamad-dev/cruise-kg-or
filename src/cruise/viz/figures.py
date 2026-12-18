"""Plotly figures of the experiments (offline, French titles)."""

import pandas as pd
import plotly.graph_objects as go

BAND = (0.92, 1.08)
COLOURS = {"other": "lightsteelblue", "leg": "darkorange", "pl": "royalblue", "dag": "seagreen"}


def distance_ratio_figure(all_pairs: pd.DataFrame, legs: pd.DataFrame) -> go.Figure:
    """Graph / Pub. 151 ratio per published pair, sorted, the itinerary legs highlighted.

    Args:
        all_pairs: `e0.distance_tables` "all_pairs" (De, À, Ratio, ...).
        legs: `e0.distance_tables` "legs" (Paire as "A → B").
    """
    df = all_pairs.assign(label=all_pairs["De"] + " – " + all_pairs["À"]).sort_values("Ratio")
    on_leg = {frozenset(p.split(" → ")) for p in legs["Paire"]}
    is_leg = [frozenset((a, b)) in on_leg for a, b in zip(df["De"], df["À"], strict=True)]
    fig = go.Figure()
    for name, colour, keep in (
        ("Autres paires", COLOURS["other"], [not x for x in is_leg]),
        ("Legs de l'itinéraire", COLOURS["leg"], is_leg),
    ):
        part = df[keep]
        fig.add_bar(x=part["label"], y=part["Ratio"], name=name, marker_color=colour)
    fig.add_hrect(y0=BAND[0], y1=BAND[1], fillcolor="seagreen", opacity=0.15, line_width=0)
    fig.update_layout(
        title="E0 — Distances du graphe marin contre Pub. 151",
        xaxis={
            "title": "Paire de ports",
            "categoryorder": "array",
            "categoryarray": list(df["label"]),
        },
        yaxis={"title": "Graphe / Pub. 151"},
        barmode="overlay",
        template="plotly_white",
    )
    return fig


def bracket_figure(df: pd.DataFrame, scenario: str) -> go.Figure:
    """E2: gap to OPT of the PL (by J) and of the DAG (by Δ), one scenario's `bracket` rows."""
    order = [
        p
        for p, m in zip(df["Paramètre"], df["Méthode"], strict=True)
        if m in ("PL tangentes", "DAG")
    ]
    fig = go.Figure()
    for method, colour in (("PL tangentes", COLOURS["pl"]), ("DAG", COLOURS["dag"])):
        part = df[df["Méthode"] == method]
        fig.add_scatter(
            x=part["Paramètre"],
            y=part["Écart à OPT (€)"],
            name=method,
            mode="lines+markers",
            line={"color": colour},
        )
    fig.add_hline(y=0.0, line={"color": "black", "dash": "dash"})
    fig.update_layout(
        title=f"E2 — Encadrement PL ≤ OPT ≤ DAG ({scenario})",
        xaxis={"title": "Paramètre", "categoryorder": "array", "categoryarray": order},
        yaxis={"title": "Écart à OPT (€)"},
        template="plotly_white",
    )
    return fig
