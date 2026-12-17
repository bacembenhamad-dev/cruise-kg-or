import shutil
from pathlib import Path

import pytest

from cruise.data.seed_files import SeedError, load_parameters, load_sources

HEADER = "name,value,unit,source_id,reference_date,status,uncertainty\n"


@pytest.mark.unit
def test_every_parameter_cites_a_known_source():
    params, sources = load_parameters(), load_sources()
    assert {p.source_id for p in params.values()} <= set(sources["id"])


@pytest.mark.unit
def test_status_values_are_restricted():
    assert {p.status for p in load_parameters().values()} <= {"verified", "calculated", "assumed"}


@pytest.mark.unit
def test_unknown_source_raises(tmp_path):
    shutil.copy(Path("seed/sources.csv"), tmp_path / "sources.csv")
    (tmp_path / "parameters.csv").write_text(
        HEADER + "x,1,m,NOPE,2026-11-27,assumed,\n", encoding="utf-8"
    )
    with pytest.raises(SeedError, match="NOPE"):
        load_parameters(tmp_path)


@pytest.mark.unit
def test_bad_status_raises(tmp_path):
    shutil.copy(Path("seed/sources.csv"), tmp_path / "sources.csv")
    (tmp_path / "parameters.csv").write_text(
        HEADER + "x,1,m,ASSUMPTION,2026-11-27,observed,\n", encoding="utf-8"
    )
    with pytest.raises(SeedError, match="observed"):
        load_parameters(tmp_path)


@pytest.mark.unit
def test_source_ids_are_unique():
    assert load_sources()["id"].is_unique


@pytest.mark.unit
def test_cf_hfo_value():
    assert load_parameters()["cf_hfo"].value == pytest.approx(3.114)


@pytest.mark.unit
def test_usd_per_eur_is_the_ecb_rate():
    p = load_parameters()["usd_per_eur"]
    assert p.value == pytest.approx(1.1188)
    assert p.status == "verified"
    assert p.source_id == "ECB_EURFXREF_20261026"


@pytest.mark.unit
def test_dag_parameters_are_seeded():
    p = load_parameters()
    assert p["shore_value_eur_per_h"].value == 0 and p["pax_on_board"].value == 4488
    assert p["pax_on_board"].status == "assumed"
