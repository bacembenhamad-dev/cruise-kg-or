from math import nan

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cruise.app import data, ui
from cruise.app.badges import kpi_status
from cruise.app.model import clicked_run_id, pareto_fronts, resolve_lp, run_legs_table
from cruise.app.texts import FIXED_ROUTES, HIGHS_DUALS, NO_FRONT, WEIGHTED_SUM, fr_num
from cruise.models.m2 import (
    HOUR_LEGEND,
    hour_value_table,
    m2_legs_table,
    m2_totals_table,
    m2_warnings,
)
from cruise.models.runs import TOTAL_LABELS

st.title("Optimisation & Pareto")
ui.stop_on_kg_problem()
ch = ui.choice()
params = data.params()
c = data.context(ch.scenario, ch.egcs)
plan = ui.plan_or_error(ch)

if plan:
    st.subheader("Plan publié vs optimisé (M2-PL)")
    pub, opt = plan.published, plan.optimised
    decimals = {"total_eur": 0, "fuel_t": 1, "co2_t": 1, "ets_eur": 0, "ashore_h": 1}
    for col, key in zip(st.columns(len(decimals)), decimals, strict=True):
        d = decimals[key]
        with col:
            ui.kpi(
                TOTAL_LABELS[key],
                fr_num(float(getattr(opt, key)), d),
                kpi_status(key, params),
                fr_num(float(getattr(opt, key)) - float(getattr(pub, key)), d),
            )
    st.dataframe(m2_totals_table(plan), hide_index=True)
    with st.expander("Trajets : publié vs M2"):
        st.dataframe(m2_legs_table(plan), hide_index=True)
    for line in m2_warnings(plan, ch.h_max_m, c.w_max_kn):
        st.warning(line)

    st.subheader("Valeur d'une heure")
    st.dataframe(hour_value_table(plan, c.ports), hide_index=True)
    st.caption(HOUR_LEGEND)
    st.caption(HIGHS_DUALS)

    st.subheader("Sensibilité : prix EUA et valeur d'une heure à terre")
    left, right = st.columns(2)
    eua = left.slider(
        "Prix de l'EUA (€/tCO₂)",
        0.0,
        150.0,
        float(params["eua_eur"].value),
        5.0,
        key="eua",
    )
    w = right.slider(
        "Valeur d'une heure à terre (€/h)",
        0.0,
        10_000.0,
        float(params["shore_value_eur_per_h"].value),
        250.0,
        key="w",
    )
    sched, cost = resolve_lp(plan, eua_eur=eua, shore_value_eur_per_h=w)
    shown = [
        ("Coût total au curseur (€)", "total_eur", 0),
        ("Coût ETS au curseur (€)", "ets_eur", 0),
        ("Carburant au curseur (t)", "fuel_t", 1),
        ("Heures à terre au curseur", "ashore_h", 1),
    ]
    for col, (label, key, d) in zip(st.columns(len(shown)), shown, strict=True):
        v = float(getattr(cost, key))
        with col:
            ui.kpi(
                label,
                fr_num(v, d),
                kpi_status(key, params),
                fr_num(v - float(getattr(opt, key)), d),
            )
    st.dataframe(
        pd.DataFrame(
            {
                "Leg": [leg.seq for leg in plan.problem.legs],
                "Vitesse M2 (kn)": plan.optimised.v_kn,
                "Vitesse au curseur (kn)": cost.v_kn,
            }
        ),
        hide_index=True,
    )
    st.caption(FIXED_ROUTES)
    if w > 0:
        st.info(WEIGHTED_SUM)

st.subheader("Front de Pareto (ε-contrainte, runs enregistrés)")
fronts = pareto_fronts(data.runs(), ch.scenario)
if not fronts:
    st.info(NO_FRONT.format(ch.scenario))
else:
    name = st.selectbox("Front", list(fronts), key="pareto_front") if len(fronts) > 1 else None
    front = fronts[name or next(iter(fronts))]
    fig = go.Figure(
        go.Scatter(
            x=front["ashore_h"],
            y=front["total_eur"],
            customdata=front["run_id"],
            mode="lines+markers",
            name="Front",
        )
    )
    fig.update_layout(xaxis_title="Heures à terre", yaxis_title="Coût total (€)", margin={"t": 20})
    ids = list(front["run_id"])

    def follow_click() -> None:
        hit = clicked_run_id(st.session_state["pareto_chart"].selection, ids)
        if hit:
            st.session_state["pareto_point"] = hit

    st.plotly_chart(
        fig,
        on_select=follow_click,
        selection_mode="points",
        key="pareto_chart",
    )
    label = {
        r.run_id: f"ε = {r.ashore_h:.2f} h — {fr_num(r.total_eur)} €"
        for r in front.itertuples(index=False)
    }
    if st.session_state.get("pareto_point") not in ids:
        st.session_state.pop("pareto_point", None)
    picked = st.selectbox(
        "Point du front",
        ids,
        index=int(front["total_eur"].to_numpy().argmin()),
        format_func=label.get,
        key="pareto_point",
    )
    rec = data.run(picked)
    cols = st.columns(4)
    for col, key in zip(cols, ("total_eur", "ashore_h", "max_hs_m"), strict=False):
        with col:
            ui.kpi(
                TOTAL_LABELS[key],
                fr_num(rec.totals[key], 1 if key != "total_eur" else 0),
                kpi_status(key, params),
            )
    with cols[3]:
        ui.kpi("Pente duale (€/h)", fr_num(rec.duals.get("ashore", nan), 1), "calculated")
    st.dataframe(run_legs_table(rec), hide_index=True)
