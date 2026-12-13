from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_itinerary
from cruise.models.legs import itinerary_legs
from cruise.models.m1 import (
    COLUMNS,
    _printable,
    leg_warnings,
    m1_table,
    output_stem,
    run_header,
)
from cruise.models.routing import RoutingContext, route_itinerary, routing_context
from tests.constants import ETS_2026, KG_RULES


@pytest.fixture(scope="module")
def table(router, calm_gw, cm, zones):
    dm = load_distance_matrix()
    legs = itinerary_legs(load_itinerary(), dm)
    routes = route_itinerary(router, calm_gw, cm, legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0)
    return m1_table(legs, routes, dm, zones), routes, legs


@pytest.mark.unit
def test_m1_table_rows_and_columns(table):
    df, *_ = table
    assert list(df.columns) == COLUMNS and len(df) == 6
    assert COLUMNS.index("Limites respectées") == COLUMNS.index("Convergé") + 1
    assert df.loc[0, "nm / Pub. 151"] == pytest.approx(df.loc[0, "nm"] / 189, rel=1e-3)
    crossed = df.loc[0, "Zones traversées"].split(", ")
    assert "FR_3NM" in crossed and "MED" not in crossed
    assert df["Vitesse supposée"].tolist() == [False] * 5 + [True]


@pytest.mark.unit
def test_m1_table_keeps_full_precision_and_nan_for_missing_arrival(table):
    df, routes, _ = table
    assert df.loc[0, "nm"] == routes[0].nm
    assert np.isnan(df.loc[5, "Arrivée publiée (h)"])
    assert df.loc[0, "Arrivée publiée (h)"] == pytest.approx(13.0)
    assert df["Convergé"].all() and df["Limites respectées"].all()


@pytest.mark.unit
def test_leg_warnings_name_unconverged_and_out_of_limit_legs(table):
    _, routes, legs = table
    assert leg_warnings(legs, routes, 5.0, 45.0) == []
    bad = replace(routes[0], passes=3, converged=False, within_limits=False, max_hs_m=np.nan)
    lines = leg_warnings(legs[:1], [bad], 5.0, 45.0)
    assert len(lines) == 2 and all(s.startswith("Trajet 1 (MRS → BCN)") for s in lines)
    assert "non convergé après 3 passes" in lines[0]
    assert "limites non respectées" in lines[1] and "inconnu" in lines[1]


@pytest.mark.unit
def test_run_header_labels_a_replay_its_limits_scrubber_and_q8_zones(scen, zones):
    ctx = routing_context(KG_RULES, zones)
    text = "\n".join(run_header(scen["mistral_2025_03"], 5.0, 45.0, "hybrid", ctx))
    assert "mistral_2025_03" in text and "Rejeu des champs du 29/03/2025" in text
    assert "Hs ≤ 5 m" in text and "vent ≤ 45 kn" in text and "hybrid" in text
    assert "IT_MPA" in text and "FR_3NM" in text and "make seed" not in text


@pytest.mark.unit
def test_run_header_labels_synthetic_and_warns_without_no_go_zone(scen):
    lines = run_header(scen["calm"], 4.2, 45.0, "open_loop", RoutingContext())
    text = "\n".join(lines)
    assert "Scénario synthétique" in text and "Hs ≤ 4.2 m" in text and "open_loop" in text
    assert "make seed" in lines[-1]


@pytest.mark.unit
def test_output_stem_carries_non_default_cap_and_scrubber():
    assert output_stem("calm", None, "hybrid", "hybrid") == "m1_calm"
    assert output_stem("calm", 4.2, "hybrid", "hybrid") == "m1_calm_hmax4.2"
    assert output_stem("calm", None, "open_loop", "hybrid") == "m1_calm_open_loop"
    assert output_stem("calm", 3.5, "open_loop", "hybrid") == "m1_calm_hmax3.5_open_loop"


@pytest.mark.unit
def test_comfort_penalty_has_its_own_column(table):
    df, routes, _ = table
    assert COLUMNS.index("Pénalité confort (€)") == COLUMNS.index("Coût carburant + ETS (€)") + 1
    assert df["Coût carburant + ETS (€)"].tolist() == [r.cost_eur - r.comfort_eur for r in routes]
    assert df["Pénalité confort (€)"].tolist() == [r.comfort_eur for r in routes]


@pytest.mark.unit
def test_output_stem_takes_a_prefix():
    assert output_stem("calm", None, "hybrid", "hybrid", prefix="m2") == "m2_calm"


@pytest.mark.unit
def test_printable_rounds_without_negative_zero():
    df = pd.DataFrame(
        {"nm": [188.14], "nm M2": [-0.04], "x": [-0.001], "y": [float("nan")], "n": [3]}
    )
    out = _printable(df)
    assert out.loc[0, "nm"] == 188.1 and out.loc[0, "y"] != out.loc[0, "y"]
    assert not np.signbit(out.loc[0, "nm M2"]) and not np.signbit(out.loc[0, "x"])
    assert "-0.0" not in out.to_string(index=False)
    assert out["n"].tolist() == [3]


@pytest.mark.unit
def test_printable_keeps_m1_ratio_and_calm_length_at_two_decimals():
    df = pd.DataFrame(
        {"nm / Pub. 151": [1.0444], "nm sans météo": [12.3456], "nm publié": [197.26]}
    )
    out = _printable(df)
    assert out.loc[0, "nm / Pub. 151"] == 1.04
    assert out.loc[0, "nm sans météo"] == 12.35
    assert out.loc[0, "nm publié"] == 197.3
