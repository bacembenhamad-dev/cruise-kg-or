import streamlit as st

from cruise.app import data, ui
from cruise.app.badges import kpi_status
from cruise.app.model import cruise_hours, zone_alerts_table
from cruise.app.texts import (
    CHOICE,
    CONFLICT_WARNING,
    M3_PROMPT,
    NO_FEASIBLE,
    OTHERS_CLOSED,
    Q3_LABELS,
    REPLAY_NOTE,
    SITUATION_LABELS,
    SNAPSHOT,
    UNKNOWN_SCENARIO,
    ZONE_WIDE_NOTE,
    fr_num,
)
from cruise.data.fleet import load_ports
from cruise.data.recovery_rules import SITUATION_IDS
from cruise.models.m2 import m2_warnings
from cruise.models.recover import (
    NOTHING_REQUESTED,
    NOTHING_WITH_STORMS,
    option_table,
    schedule_table,
    situation_table,
)
from cruise.models.runs import TOTAL_LABELS
from cruise.viz.maps import routes_map
from cruise.weather.snapshot import SnapshotError
from cruise.weather.summaries import zone_conditions

st.title("Alertes & conformité")
ui.stop_on_kg_problem()
ch = ui.choice()
params = data.params()
c = data.context(ch.scenario, ch.egcs)

st.subheader("Météo par zone")
st.caption(ZONE_WIDE_NOTE)
weather_zones = {k: z for k, z in c.kg_zones.items() if k not in c.zones}
cond = zone_conditions(c.snap, weather_zones, cruise_hours(c), c.params)
st.dataframe(zone_alerts_table(cond), hide_index=True)
for r in cond.itertuples(index=False):
    line = (
        f"{r.zone_id} : Hs max {fr_num(r.hs_max, 1)} m, vent max {fr_num(r.wind_max)} kn, "
        f"{r.hours_hs_above_comf} h au-dessus de H_comf"
    )
    if r.alert_level == "rouge":
        st.error(line)
    elif r.alert_level == "orange":
        st.warning(line)
if c.snap.kind == "replay":
    st.caption(REPLAY_NOTE)

st.subheader("Zones traversées par l'itinéraire publié (Q3)")
try:
    st.dataframe(data.zones_crossed(ch.scenario).rename(columns=Q3_LABELS), hide_index=True)
except ValueError:
    st.warning(UNKNOWN_SCENARIO)

st.subheader("Conformité portuaire (Q1)")
q1 = data.compatible_ports()
for r in q1[q1["conflict"]].itertuples(index=False):
    st.warning(CONFLICT_WARNING.format(**r._asdict()))

st.subheader("Avertissements du plan")
plan = ui.plan_or_error(ch)
if plan:
    lines = m2_warnings(plan, ch.h_max_m, c.w_max_kn)
    for line in lines:
        st.warning(line)
    if not lines:
        st.success("Aucun avertissement M2.")

st.subheader("Reprise de planning (M3)")
inner = list(dict.fromkeys(x.port_id for x in c.calls[1:-1]))
situations = st.multiselect(
    "Situations à traiter",
    SITUATION_IDS,
    default=["STORM_LEG", "PORT_CLOSED"],
    format_func=SITUATION_LABELS.get,
    key="m3_situations",
)
closed = st.multiselect("Ports fermés", inner, key="m3_closed")
current = (ch, tuple(closed), tuple(situations))
if st.button("Évaluer les options", type="primary", key="m3_run"):
    st.session_state["m3_request"] = current
if st.session_state.get("m3_request") != current:
    st.info(M3_PROMPT)
    st.stop()

try:
    with st.spinner("Évaluation des options (M1 + M2-DAG)…"):
        run = data.recovery(ch.scenario, ch.egcs, ch.h_max_m, tuple(closed), tuple(situations))
except SnapshotError as exc:
    st.error(SNAPSHOT.format(exc))
    st.stop()

if run.found:
    st.dataframe(situation_table(run, situations), hide_index=True)
if not run.solved:
    st.info(NOTHING_WITH_STORMS if "STORM_LEG" in situations else NOTHING_REQUESTED)

ports = load_ports()
for k, s in enumerate(run.solved):
    st.subheader(f"{SITUATION_LABELS[s.situation.rule_id]} à {s.port} : {s.situation.detail}")
    if s.others_closed:
        st.info(OTHERS_CLOSED.format(" ".join(s.others_closed)))
    st.dataframe(option_table(s.results, s.chosen), hide_index=True)
    best = s.chosen
    if best is None:
        st.error(NO_FEASIBLE)
        continue
    st.success(CHOICE.format(best.option.label, fr_num(best.total_eur, 2)))
    shown = (("total_eur", 0), ("fuel_t", 1), ("co2_t", 1))
    shown += (("ashore_h", 1), ("max_hs_m", 1), ("exposure_h", 1))
    for col, (key, d) in zip(st.columns(len(shown)), shown, strict=True):
        with col:
            ui.kpi(TOTAL_LABELS[key], fr_num(getattr(best, key), d), kpi_status(key, params))
    st.dataframe(schedule_table(best), hide_index=True)
    stops = {x.port_id for x in c.calls} | {x.port_id for x in best.option.calls}
    st.plotly_chart(
        routes_map(
            {
                "Publié": data.published_lines(ch.scenario, ch.egcs),
                "Option choisie": [r.line for r in best.routes],
            },
            ports[ports["id"].isin(stops)],
            data.land(),
        ),
        key=f"m3_map_{k}",
    )
