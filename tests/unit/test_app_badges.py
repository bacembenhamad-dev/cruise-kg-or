import pytest

from cruise.app.badges import (
    KPI_PARAMS,
    KPI_PROVENANCE_COLUMNS,
    kpi_provenance,
    kpi_status,
    parameter_table,
    weakest,
)
from cruise.data.seed_files import load_parameters, load_sources
from cruise.models.runs import TOTAL_KEYS

pytestmark = pytest.mark.unit


def test_weakest_status():
    assert weakest(["verified", "assumed", "calculated"]) == "assumed"
    assert weakest(["verified"]) == "verified"
    with pytest.raises(ValueError):
        weakest(["guessed"])


def test_kpi_params_cover_the_totals_and_exist():
    assert set(KPI_PARAMS) == set(TOTAL_KEYS) - {"lp_gap"}
    names = load_parameters()
    assert all(p in names for ps in KPI_PARAMS.values() for p in ps)
    total = KPI_PARAMS["total_eur"]
    assert len(total) == len(set(total)) and total[-1] == "shore_value_eur_per_h"
    assert set(total) == {*KPI_PARAMS["fuel_eur"], *KPI_PARAMS["ets_eur"], total[-1]}


def test_kpi_status():
    params = load_parameters()
    assert kpi_status("nm", params) == "calculated"
    assert kpi_status("fuel_t", params) == "assumed"
    assert kpi_status("total_eur", params) == "assumed"


def test_parameter_table():
    params = load_parameters()
    df = parameter_table(params, load_sources())
    assert len(df) == len(params)
    assert df.set_index("Paramètre").loc["k_prop", "Statut"] == "calculé"
    assert set(df["Statut"]) <= {"vérifié", "calculé", "hypothèse"}
    assert df["Source"].isin(load_sources()["title"]).all()


def test_kpi_provenance():
    df = kpi_provenance(load_parameters(), load_sources())
    assert len(df) == sum(len(v) for v in KPI_PARAMS.values())
    assert list(df.columns) == KPI_PROVENANCE_COLUMNS
