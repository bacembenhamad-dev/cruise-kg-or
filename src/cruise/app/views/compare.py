import plotly.graph_objects as go
import streamlit as st

from cruise.app import data, ui
from cruise.app.model import drop_lp_gap, leg_lines, run_list_fr, speed_table, with_status
from cruise.app.texts import DIFFERENT_LEGS, NO_RUNS, SAME_RUN
from cruise.data.fleet import load_ports
from cruise.models.runs import compare_runs
from cruise.viz.maps import routes_map

st.title("Scénarios comparés")
ui.stop_on_kg_problem()
runs = data.runs()
if runs.empty:
    st.info(NO_RUNS)
    st.stop()

st.dataframe(run_list_fr(runs), hide_index=True)
ids = list(runs["run_id"])
default_a = next((i for i in ids if i.endswith(":optimised:m2_calm")), ids[0])
default_b = next(
    (i for i in ids if i.endswith(":optimised:m2_mistral_2025_03")), ids[min(1, len(ids) - 1)]
)
left, right = st.columns(2)
a = left.selectbox("Run A", ids, index=ids.index(default_a), key="run_a")
b = right.selectbox("Run B", ids, index=ids.index(default_b), key="run_b")
if a == b:
    st.info(SAME_RUN)
    st.stop()

ra, rb = data.run(a), data.run(b)
try:
    cmp = compare_runs(ra, rb)
except ValueError:
    st.error(DIFFERENT_LEGS)
    st.stop()

tabs = st.tabs(["Indicateurs", "Paramètres", "Legs", "Duals"])
tabs[0].dataframe(with_status(drop_lp_gap(cmp["totals"]), data.params()), hide_index=True)
tabs[1].dataframe(cmp["params"], hide_index=True)
tabs[2].dataframe(cmp["legs"], hide_index=True)
tabs[3].dataframe(cmp["duals"], hide_index=True)

stops = {ra.legs[0].a, *(leg.b for leg in ra.legs)}
ports = load_ports()
st.plotly_chart(
    routes_map(
        {f"A : {a}": leg_lines(ra), f"B : {b}": leg_lines(rb)},
        ports[ports["id"].isin(stops)],
        data.land(),
    ),
    key="compare_map",
)
sp = speed_table(ra, rb)
fig = go.Figure(
    [
        go.Bar(name="A", x=sp["Leg"], y=sp["Vitesse A (kn)"]),
        go.Bar(name="B", x=sp["Leg"], y=sp["Vitesse B (kn)"]),
    ]
)
fig.update_layout(
    barmode="group",
    title="Vitesse par leg (kn)",
    xaxis_title="Leg",
    yaxis_title="Vitesse (kn)",
)
st.plotly_chart(fig, key="compare_speeds")
