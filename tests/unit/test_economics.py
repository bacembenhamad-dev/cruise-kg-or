import dataclasses

import numpy as np
import pytest

from cruise.data.fleet import load_itinerary
from cruise.data.seed_files import SeedError
from cruise.models.arc_cost import cost_model
from cruise.models.economics import FuelMix, call_economics, fuel_t_per_h, leg_economics
from cruise.models.routing import route_leg
from tests.constants import BERTH_2026, ETS_2026, LEGS

P_HOTEL = 12.0


def _route(router, calm_gw, cm, a, b, seq):
    return route_leg(
        router, calm_gw, cm, a, b, t_dep_h=0.0, v_kn=14.0,
        ets_factor=ETS_2026[seq], h_max_m=5.0, w_max_kn=45.0,
    )  # fmt: skip


@pytest.mark.unit
def test_fuel_curve_matches_the_spec_plausibility_check(cm, params):
    ph = params["p_hotel_mw"].value
    assert 24 * fuel_t_per_h(cm, ph, 15.0) == pytest.approx(116.3, abs=0.1)
    assert 24 * fuel_t_per_h(cm, ph, 21.8) == pytest.approx(231.9, abs=0.1)


@pytest.mark.unit
def test_leg_economics_reproduce_m1_fuel_and_cost(router, calm_gw, cm):
    for seq, (a, b) in enumerate(LEGS, start=1):
        r = _route(router, calm_gw, cm, a, b, seq)
        e = leg_economics(cm, r, seq, ETS_2026[seq], P_HOTEL)
        fuel = e.prop_fuel_t(r.nm / r.v_kn)
        assert fuel == pytest.approx(r.fuel_t, rel=1e-9)
        cost = fuel * e.prop.cost_per_t(cm.eua_eur, ETS_2026[seq])
        assert cost == pytest.approx(r.cost_eur - r.comfort_eur, rel=1e-9)
        for mix in (e.prop, e.hotel):  # hybrid: every arc burns HSFO
            assert mix.eur_per_t == pytest.approx(cm.fuel_eur_per_t)
            assert mix.cf == pytest.approx(cm.cf_fuel)
        assert e.hotel_t_per_h == pytest.approx(0.21 * P_HOTEL)


@pytest.mark.unit
def test_open_loop_mixes_sit_between_hsfo_and_mgo(router, calm_gw, params):
    cm_ol = cost_model(params, "open_loop")
    r = _route(router, calm_gw, cm_ol, "MRS", "BCN", 1)
    e = leg_economics(cm_ol, r, 1, ETS_2026[1], P_HOTEL)
    for mix in (e.prop, e.hotel):
        assert cm_ol.fuel_eur_per_t < mix.eur_per_t < cm_ol.compliant_eur_per_t
        assert cm_ol.cf_fuel < mix.cf < cm_ol.cf_compliant
    r = _route(router, calm_gw, cm_ol, "BCN", "LGO", 2)
    e = leg_economics(cm_ol, r, 2, ETS_2026[2], P_HOTEL)
    for mix in (e.prop, e.hotel):
        assert mix == FuelMix(cm_ol.fuel_eur_per_t, cm_ol.cf_fuel)


@pytest.mark.unit
def test_missing_weather_is_calm_in_the_economics(router, calm_gw, cm):
    r = _route(router, calm_gw, cm, "MRS", "BCN", 1)
    calm = leg_economics(cm, r, 1, 1.0, P_HOTEL)
    blind = dataclasses.replace(r, arc_hs=np.full_like(r.arc_hs, np.nan))
    e = leg_economics(cm, blind, 1, 1.0, P_HOTEL)
    assert np.isfinite(e.fuel_coef)
    assert e.fuel_coef == pytest.approx(calm.fuel_coef)


@pytest.mark.unit
def test_call_economics_from_berth_rules(params):
    calls = load_itinerary()
    base = cost_model(params)
    hyb = call_economics(base, BERTH_2026, calls, P_HOTEL)
    assert [c.seq for c in hyb] == [1, 2, 3, 4, 5]
    assert all(c.fuel == FuelMix(base.fuel_eur_per_t, base.cf_fuel) for c in hyb)
    assert hyb[1].port_id == "LGO" and hyb[1].ets_factor == 0.0
    assert all(c.hotel_t_per_h == pytest.approx(0.21 * P_HOTEL) for c in hyb)

    ol = cost_model(params, "open_loop")
    out = call_economics(ol, BERTH_2026, calls, P_HOTEL)
    assert out[0].open_loop_banned
    assert out[0].fuel == FuelMix(ol.compliant_eur_per_t, ol.cf_compliant)
    assert all(c.fuel == FuelMix(ol.fuel_eur_per_t, ol.cf_fuel) for c in out[1:])

    shore = call_economics(base, BERTH_2026, calls, P_HOTEL, shore_power_ports=("BCN",))
    assert shore[0].hotel_t_per_h == 0.0
    assert all(c.hotel_t_per_h == pytest.approx(0.21 * P_HOTEL) for c in shore[1:])


@pytest.mark.unit
def test_call_economics_rejects_rows_off_the_itinerary(cm):
    calls = load_itinerary()
    wrong_port = BERTH_2026.copy()
    wrong_port.loc[0, "port_id"] = "PMI"
    with pytest.raises(SeedError):
        call_economics(cm, wrong_port, calls, P_HOTEL)
    with pytest.raises(SeedError):
        call_economics(cm, BERTH_2026.drop(index=2), calls, P_HOTEL)
