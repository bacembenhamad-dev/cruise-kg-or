import streamlit as st

from cruise.app import data, ui
from cruise.app.texts import COMPAT_LABELS, ENERGY_PARAMS, SHIP_FACTS, fr_num
from cruise.config import load_config


def _decimals(v: float) -> int:
    """Decimals the seed value is written with (0 for whole numbers)."""
    v = float(v)
    return 0 if v.is_integer() else len(repr(v).partition(".")[2])


def _yes(flag: bool) -> str:
    return "oui" if flag else "non"


ship = data.ship()
params = data.params()
src = data.sources()
titles = dict(zip(src["id"], src["title"], strict=True))

st.title("Fiche navire")
st.caption(f"{ship.name} — IMO {ship.imo}")

st.subheader("Caractéristiques")
cols = st.columns(4)
for i, (key, label) in enumerate(SHIP_FACTS.items()):
    value = getattr(ship, key)
    with cols[i % 4]:
        ui.kpi(label, fr_num(value, _decimals(value)), "verified")
st.markdown(
    f"- Laveur de fumées (EGCS) : {_yes(ship.egcs)} (type non vérifié)\n"
    f"- Équipé pour le courant de quai : {_yes(ship.shore_power)}\n"
    "- Sources : " + " ; ".join(titles[s] for s in (ship.source_id, *ship.other_source_ids))
)

st.subheader("Modèle énergétique")
st.caption(
    r"Puissance propulsive $k\,v^n$ (MW, $v$ en kn), charge hôtelière $P_h$ et consommation "
    "spécifique SFOC : équations dans « Méthode & sources »."
)
for col, name in zip(st.columns(len(ENERGY_PARAMS)), ENERGY_PARAMS, strict=True):
    p = params[name]
    with col:
        ui.kpi(f"{name} ({p.unit})", fr_num(p.value, _decimals(p.value)), p.status)

st.subheader("Ports compatibles (Q1)")
problem = data.kg_problem()
if problem:
    st.error(problem)
else:
    q1 = data.compatible_ports()
    ukc = fr_num(load_config()["ukc"]["min_m"], 1)
    st.caption(
        "Prudent : limite la plus stricte entre les sources ; optimiste : la plus favorable. "
        f"Marge sous quille : {ukc} m (hypothèse)."
    )
    st.dataframe(q1.rename(columns=COMPAT_LABELS), hide_index=True)
    for r in q1[q1["conflict"]].itertuples(index=False):
        st.warning(f"Sources contradictoires pour {r.name} ({r.port_id}) : {r.reason}")
