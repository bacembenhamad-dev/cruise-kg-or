import numpy as np
import pytest

from cruise.weather.snapshot import index_at


@pytest.mark.unit
def test_scenarios_load_and_cover_the_cruise(scen):
    assert set(scen) == {"jul_2025", "mistral_2025_03", "calm"}
    for s in scen.values():
        index_at(s, 0)
        index_at(s, 168)  # T0 ... one day after the last departure


@pytest.mark.unit
def test_mistral_is_a_storm_in_the_gulf_of_lion(scen, lion_points):
    s = scen["mistral_2025_03"]
    assert np.nanmax(s.fields["wave_height"][:, lion_points]) >= 5.0
    assert np.nanmax(s.fields["wind_gusts_10m"][:, lion_points]) >= 50.0


@pytest.mark.unit
def test_july_is_much_calmer_than_the_mistral(scen, lion_points):
    jul = np.nanmax(scen["jul_2025"].fields["wave_height"][:, lion_points])
    mis = np.nanmax(scen["mistral_2025_03"].fields["wave_height"][:, lion_points])
    assert jul < 0.6 * mis


@pytest.mark.unit
def test_few_missing_values(scen):
    for s in scen.values():
        for v in s.fields.values():
            assert np.isnan(v).mean() < 0.05


@pytest.mark.unit
def test_replays_share_one_lattice_and_carry_attribution(scen):
    lat, lon = scen["calm"].lat, scen["calm"].lon
    for s in scen.values():
        assert np.array_equal(s.lat, lat) and np.array_equal(s.lon, lon)
    for sid in ("jul_2025", "mistral_2025_03"):
        m = scen[sid].manifest
        assert "Open-Meteo.com (CC BY 4.0)" in m["attribution"]
        assert "open-meteo.com/en/licence" in m["attribution"]
        assert m["models"] == {"marine": "meteofrance_wave", "wind": "ecmwf_ifs"}
        assert m["raw_sha256"] and m["retrieved_at"].endswith("Z")
