import numpy as np
import pytest

from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_itinerary
from cruise.models.legs import itinerary_legs
from cruise.models.m1 import COLUMNS, m1_table
from cruise.models.routing import route_itinerary
from tests.constants import ETS_2026


@pytest.fixture(scope="module")
def table(router, calm_gw, cm, zones):
    dm = load_distance_matrix()
    legs = itinerary_legs(load_itinerary(), dm)
    routes = route_itinerary(router, calm_gw, cm, legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0)
    return m1_table(legs, routes, dm, zones), routes


@pytest.mark.unit
def test_m1_table_rows_and_columns(table):
    df, _ = table
    assert list(df.columns) == COLUMNS and len(df) == 6
    assert df.loc[0, "nm / Pub. 151"] == pytest.approx(df.loc[0, "nm"] / 189, rel=1e-3)
    crossed = df.loc[0, "Zones traversées"].split(", ")
    assert "FR_3NM" in crossed and "MED" not in crossed
    assert df["Vitesse supposée"].tolist() == [False] * 5 + [True]


@pytest.mark.unit
def test_m1_table_keeps_full_precision_and_nan_for_missing_arrival(table):
    df, routes = table
    assert df.loc[0, "nm"] == routes[0].nm
    assert np.isnan(df.loc[5, "Arrivée publiée (h)"])
    assert df.loc[0, "Arrivée publiée (h)"] == pytest.approx(13.0)
    assert df["Convergé"].all()
