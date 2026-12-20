"""Plotly figures of the experiments (offline, French titles)."""

import pandas as pd
import plotly.graph_objects as go

from cruise.models.lp_slice import LpSlice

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


def speeds_figure(legs: pd.DataFrame, scenario: str) -> go.Figure:
    """E1: published vs M2 speed per leg, one scenario's `legs` rows."""
    fig = go.Figure()
    for name, col, colour in (
        ("Publié", "Vitesse publiée (kn)", COLOURS["other"]),
        ("M2", "Vitesse M2 (kn)", COLOURS["leg"]),
    ):
        fig.add_bar(x=legs["Leg"], y=legs[col], name=name, marker_color=colour)
    fig.update_layout(
        title=f"E1 — Vitesse par leg, publiée contre M2 ({scenario})",
        xaxis={"title": "Leg"},
        yaxis={"title": "Vitesse (kn)"},
        barmode="group",
        template="plotly_white",
    )
    return fig


def pareto_figure(table: pd.DataFrame) -> go.Figure:
    """E1: total cost against hours ashore; each point carries its dual slope (€/h)."""
    slope = table["Pente duale (€/h)"]
    labels = [f"{s:.1f} €/h" for s in slope]
    fig = go.Figure()
    fig.add_scatter(
        x=table["Heures à terre"],
        y=table["Coût total (€)"],
        mode="lines+markers+text",
        text=labels,
        textposition="top center",
        customdata=slope,
        hovertemplate=(
            "Heures à terre : %{x:.2f} h<br>Coût total : %{y:.0f} €"
            "<br>Pente duale : %{customdata:.2f} €/h<extra></extra>"
        ),
        line={"color": COLOURS["pl"]},
        name="Front de Pareto",
    )
    fig.update_layout(
        title="E1 — Front de Pareto coût / heures à terre (pente duale en €/h)",
        xaxis={"title": "Heures à terre"},
        yaxis={"title": "Coût total (€)"},
        template="plotly_white",
    )
    return fig


def tornado_figure(df: pd.DataFrame) -> go.Figure:
    """E6: per perturbed parameter, a horizontal bar from the lowest to the highest M2 cost
    reached (the base cost, at 0, included), relative to the base row."""
    base = float(df.loc[df["Perturbation"] == "base", "Coût M2 (€)"].iloc[0])
    spans: dict[str, list[float]] = {}
    for name, cost in zip(df["Perturbation"], df["Coût M2 (€)"], strict=True):
        if name == "base" or pd.isna(cost):
            continue
        param = name.split(" × ")[0].split(" = ")[0]
        spans.setdefault(param, [0.0]).append(float(cost) - base)
    names = sorted(spans, key=lambda p: max(spans[p]) - min(spans[p]))
    low = [min(spans[p]) for p in names]
    high = [max(spans[p]) for p in names]
    fig = go.Figure(
        go.Bar(
            y=names,
            x=[h - lo for lo, h in zip(low, high, strict=True)],
            base=low,
            orientation="h",
            customdata=list(zip(low, high, strict=True)),
            hovertemplate="%{y} : %{customdata[0]:.0f} à %{customdata[1]:.0f} €<extra></extra>",
            marker={"color": COLOURS["pl"]},
        )
    )
    fig.update_layout(
        title="E6 — Sensibilité du coût M2 aux paramètres carburant (±20 %, n ∈ {2,4 ; 3,5})",
        xaxis={"title": "Écart au coût M2 de base (€)"},
        yaxis={"title": "Paramètre"},
        template="plotly_white",
    )
    return fig


def eua_figure(speeds: pd.DataFrame) -> go.Figure:
    """E4: speed per leg against the EUA price; legs with φ < 1 are dashed, φ in the legend."""
    fig = go.Figure()
    for leg, g in speeds.groupby("Leg", sort=False):
        phi = float(g["φ ETS"].iloc[0])
        fig.add_scatter(
            x=g["EUA (€/t)"],
            y=g["Vitesse (kn)"],
            mode="lines+markers",
            name=f"{leg} (φ = {phi:g})",
            line={"dash": "dash" if phi < 1.0 else "solid"},
        )
    fig.update_layout(
        title="E4 — Vitesse par leg selon le prix de l'EUA (pointillés : φ < 1)",
        xaxis={"title": "Prix de l'EUA (€/t)"},
        yaxis={"title": "Vitesse (kn)"},
        template="plotly_white",
    )
    return fig


def lp_slice_figure(sl: LpSlice) -> go.Figure:
    """E2: the admissible polygon, exact-cost contours, vertices and M2 optimum of an `LpSlice`."""
    closed = [*sl.vertices, sl.vertices[0]]
    fig = go.Figure()
    fig.add_scatter(
        x=[p[0] for p in closed],
        y=[p[1] for p in closed],
        name="Région admissible",
        mode="lines",
        fill="toself",
        fillcolor="rgba(65,105,225,0.12)",
        line={"color": COLOURS["pl"]},
    )
    fig.add_contour(
        x=sl.t_in,
        y=sl.t_out,
        z=sl.cost_eur,
        name="Coût total (€)",
        colorscale="Viridis",
        opacity=0.8,
        colorbar={"title": "Coût total (€)"},
        contours={"showlabels": True},
    )
    fig.add_scatter(
        x=sl.vertices[:, 0],
        y=sl.vertices[:, 1],
        name="Sommets",
        mode="markers",
        marker={"color": COLOURS["pl"], "size": 9, "symbol": "square"},
    )
    fig.add_scatter(
        x=[sl.m2_point[0]],
        y=[sl.m2_point[1]],
        name="Optimum M2",
        mode="markers",
        marker={"color": COLOURS["leg"], "size": 16, "symbol": "star", "line": {"width": 1}},
    )
    fig.update_layout(
        legend={"orientation": "h", "y": -0.15},
        title=f"Lecture géométrique (Ch2) — PL à 2 legs autour de {sl.call}",
        xaxis={"title": f"t {sl.legs[0]} (h)"},
        yaxis={"title": f"t {sl.legs[1]} (h)"},
        template="plotly_white",
    )
    return fig
