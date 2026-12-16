"""Run records: identifiers, parameter hash, record totals and the two-run comparison."""

import dataclasses

import pytest

from cruise.models.runs import compare_runs, params_hash, run_id, run_params


@pytest.mark.unit
def test_run_id_format():
    assert (
        run_id("MSC-MERAVIGLIA-2026-07-20", "pareto", "m2_calm", 47.5)
        == "MSC-MERAVIGLIA-2026-07-20:pareto:m2_calm:eps47.50"
    )


@pytest.mark.unit
def test_calm_record_adds_up(calm_rec, calm_plan):
    assert [leg.seq for leg in calm_rec.legs] == [1, 2, 3, 4, 5, 6]
    assert calm_rec.totals["total_eur"] == calm_plan.optimised.total_eur
    fuel = sum(leg.fuel_t for leg in calm_rec.legs) + calm_plan.optimised.berth_fuel_t.sum()
    assert fuel == pytest.approx(calm_plan.optimised.fuel_t, rel=1e-12)
    assert set(calm_rec.duals) >= {"stay_1", "t_end"}


@pytest.mark.unit
def test_params_hash_follows_every_input(params, settings):
    p = run_params(
        settings,
        scenario_id="calm",
        egcs="hybrid",
        h_max_m=5.0,
        w_max_kn=45.0,
        eua_eur=90.0,
        ashore_min_h=None,
    )
    h = params_hash(p, params, "abc")
    assert len(h) == 64 and h == params_hash(dict(p), params, "abc")
    assert h != params_hash({**p, "ashore_min_h": 47.5}, params, "abc")
    assert h != params_hash(p, params, "abd")
    name = sorted(params)[0]
    assert h != params_hash(p, {**params, name: dataclasses.replace(params[name], value=-1)}, "abc")


@pytest.mark.unit
def test_compare_with_itself_and_with_other_legs(calm_rec):
    c = compare_runs(calm_rec, calm_rec)
    assert c["params"].empty and (c["totals"]["B − A"] == 0).all()
    assert (c["legs"]["Δ vitesse (kn)"] == 0).all()
    with pytest.raises(ValueError, match="mêmes trajets"):
        compare_runs(calm_rec, dataclasses.replace(calm_rec, legs=calm_rec.legs[:-1]))


@pytest.mark.unit
def test_bad_kind_rejected(calm_rec):
    with pytest.raises(ValueError, match="kind"):
        dataclasses.replace(calm_rec, kind="recovery")
