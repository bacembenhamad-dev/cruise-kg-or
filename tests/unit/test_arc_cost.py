from dataclasses import replace

import numpy as np
import pytest

from cruise.data.seed_files import load_parameters
from cruise.models.arc_cost import CostModel, arc_cost_eur, co2_t, cost_model, fuel_t

CM = CostModel(
    sfoc_t_per_mwh=0.21,
    k_prop=0.003283,
    n_exp=3.0,
    kappa_per_m2=0.02,
    lambda_comf_eur_per_h=0.0,
    h_comf_m=2.5,
    eua_eur=90.0,
    fuel_eur_per_t=700.0,
    cf_fuel=3.114,
    compliant_eur_per_t=1400.0,
    cf_compliant=3.206,
)


@pytest.mark.unit
def test_cost_model_from_parameters():
    p = load_parameters()
    h, o = cost_model(p), cost_model(p, "open_loop")
    assert h.fuel_eur_per_t == pytest.approx(836.5 / 1.1188) and h.cf_fuel == 3.114
    assert (h.compliant_eur_per_t, h.cf_compliant) == (h.fuel_eur_per_t, h.cf_fuel)
    assert o.compliant_eur_per_t == pytest.approx(1559.5 / 1.1188) and o.cf_compliant == 3.206
    with pytest.raises(ValueError, match="scrubber"):
        cost_model(p, "scrubber")


@pytest.mark.unit
def test_fuel_follows_the_spec_formula():
    calm = 0.21 * 0.003283 * 100 * 15.0**2
    assert fuel_t(CM, np.array([100.0]), 15.0, np.array([0.0]))[0] == pytest.approx(calm)
    assert fuel_t(CM, np.array([100.0]), 15.0, np.array([5.0]))[0] == pytest.approx(1.5 * calm)
    assert fuel_t(CM, np.array([100.0]), 15.0, np.array([np.nan]))[0] == pytest.approx(calm)


@pytest.mark.unit
def test_arc_cost_parts():
    nm, hs, no = np.array([100.0]), np.array([0.0]), np.array([False])
    f = fuel_t(CM, nm, 15.0, hs)[0]
    assert arc_cost_eur(CM, nm, 15.0, hs, 0.5, no)[0] == pytest.approx((700 + 3.114 * 90 * 0.5) * f)
    yes = np.array([True])
    assert arc_cost_eur(CM, nm, 15.0, hs, 1.0, yes)[0] == pytest.approx((1400 + 3.206 * 90) * f)
    lam = replace(CM, lambda_comf_eur_per_h=1000.0)

    def comfort_part(h):
        hs_h = np.array([h])
        with_lam = arc_cost_eur(lam, nm, 15.0, hs_h, 1.0, no)[0]
        return with_lam - arc_cost_eur(CM, nm, 15.0, hs_h, 1.0, no)[0]

    assert comfort_part(2.5) == 0
    assert comfort_part(2.6) == pytest.approx(1000 * 100 / 15)  # strict H > H_comf
    assert co2_t(CM, np.array([2.0, 2.0]), np.array([False, True])).tolist() == pytest.approx(
        [6.228, 6.412]
    )


@pytest.mark.unit
def test_arc_costs_are_never_negative():  # Moore-Dijkstra precondition (Ch7)
    rng = np.random.default_rng(5)
    c = arc_cost_eur(
        replace(CM, lambda_comf_eur_per_h=5000.0),
        rng.uniform(0.1, 30, 500),
        12.0,
        np.where(rng.random(500) < 0.1, np.nan, rng.uniform(0, 7, 500)),
        0.5,
        rng.random(500) < 0.2,
    )
    assert (c > 0).all()
