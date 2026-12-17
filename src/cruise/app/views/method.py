import pandas as pd
import streamlit as st

from cruise.app import data
from cruise.app.badges import kpi_provenance, parameter_table
from cruise.app.texts import (
    EQUATIONS,
    LEADS,
    LIMITS,
    METHOD_COLUMNS,
    METHOD_ROWS,
    PROVENANCE_DEFAULTS,
    PROVENANCE_LABELS,
    REPLAY_NOTE,
)
from cruise.weather.snapshot import ATTRIBUTION

SOURCE_CONFIG = {
    "id": "Identifiant",
    "title": "Titre",
    "publisher": "Éditeur",
    "url": st.column_config.LinkColumn("Lien"),
    "retrieved": "Consulté le",
    "licence": "Licence",
}

st.title("Méthode & sources")

st.subheader("Limites")
st.markdown("\n".join(f"- {x}" for x in LIMITS))
st.markdown("**Pistes**")
st.markdown("\n".join(f"- {x}" for x in LEADS))

st.subheader("Modèles et chapitres du cours")
st.table(pd.DataFrame(METHOD_ROWS, columns=METHOD_COLUMNS), hide_index=True)

st.subheader("Équations")
for eq in EQUATIONS:
    st.markdown(f"**{eq.title}** — {eq.chapter}")
    st.latex(eq.latex)

params, sources = data.params(), data.sources()
st.subheader("Indicateurs et hypothèses")
st.caption(
    "Statut d'un indicateur : le plus faible entre « calculé » et les statuts des paramètres "
    "dont il dépend (vérifié < calculé < hypothèse)."
)
st.dataframe(kpi_provenance(params, sources), hide_index=True)

st.subheader("Paramètres")
st.dataframe(parameter_table(params, sources), hide_index=True)

st.subheader("Sources")
st.dataframe(sources, hide_index=True, column_config=SOURCE_CONFIG)

st.subheader("Météo")
st.markdown(f"Attribution : {ATTRIBUTION}")
st.info(REPLAY_NOTE)

st.subheader("Provenance (Q7)")
label = st.selectbox(
    "Type de nœud", list(PROVENANCE_LABELS), format_func=PROVENANCE_LABELS.get, key="prov_label"
)
value = st.text_input(
    "Identifiant du nœud", PROVENANCE_DEFAULTS.get(label, ""), key=f"prov_value_{label}"
)
problem = data.kg_problem()
if problem:
    st.error(problem)
else:
    rows = data.provenance(label, value)
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, column_config=SOURCE_CONFIG)
    else:
        st.info("Aucune source reliée à ce nœud.")
