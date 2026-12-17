import streamlit as st

from cruise.app import data, ui
from cruise.app.model import hour_window
from cruise.app.texts import EGCS_LABELS, REPLAY_NOTE, SCENARIO_LABELS, fr_num
from cruise.models.m2 import m2_calls_table, m2_legs_table
from cruise.viz.maps import hs_map

st.title("Carte & itinéraire")
ui.stop_on_kg_problem()
ch = ui.choice()
st.caption(
    f"{SCENARIO_LABELS[ch.scenario]} · H_max = {fr_num(ch.h_max_m, 1)} m · {EGCS_LABELS[ch.egcs]}"
)
c = data.context(ch.scenario, ch.egcs)
if c.snap.kind == "replay":
    st.caption(REPLAY_NOTE)

plan = ui.plan_or_error(ch)
lo, hi = hour_window(c.snap)
hour = st.slider("Heure depuis T0 (h)", lo, hi, min(max(9, lo), hi), key="hour")
left, right = st.columns(2)
reg = left.checkbox("Zones réglementaires", value=True, key="zones_reg")
met = right.checkbox("Zones météo", value=False, key="zones_met")
zones = {}
if reg:
    zones.update(c.zones)
if met:
    zones.update({k: z for k, z in c.kg_zones.items() if k not in c.zones})

fig = hs_map(
    c.snap,
    hour,
    data.published_lines(ch.scenario, ch.egcs),
    zones=zones,
    routes=[r.line for r in plan.routes] if plan else None,
    land=data.land(),
)
st.plotly_chart(fig, key="hs_map")

if plan:
    st.subheader("Escales")
    st.dataframe(m2_calls_table(plan), hide_index=True)
    st.subheader("Trajets")
    st.dataframe(m2_legs_table(plan), hide_index=True)
