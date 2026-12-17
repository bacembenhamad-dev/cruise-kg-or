import pandas as pd
import pytest

from cruise.app.model import (
    RUN_LEG_COLUMNS,
    clicked_run_id,
    hour_window,
    pareto_fronts,
    resolve_lp,
    run_legs_table,
)
from cruise.kg.runs import RUN_LIST_COLUMNS
from cruise.weather.snapshot import SnapshotError, index_at

pytestmark = pytest.mark.unit

R = "MSC-MERAVIGLIA-2026-07-20"


def _runs(rows):
    return pd.DataFrame(
        [
            [rid, kind, scen, 1000.0 + eps, eps, 3.0, True, f"hash{i}"]
            for i, (rid, kind, scen, eps) in enumerate(rows)
        ],
        columns=RUN_LIST_COLUMNS,
    )


def test_hour_window_matches_index_at(scen):
    for snap in scen.values():
        lo, hi = hour_window(snap)
        assert index_at(snap, lo) == 0 and index_at(snap, hi) == len(snap.times) - 1
        for h in (lo - 1, hi + 1):
            with pytest.raises(SnapshotError):
                index_at(snap, h)


def test_resolve_lp_reproduces_the_base_plan(calm_plan, params):
    _, cost = resolve_lp(
        calm_plan,
        eua_eur=params["eua_eur"].value,
        shore_value_eur_per_h=params["shore_value_eur_per_h"].value,
    )
    assert cost.total_eur == pytest.approx(calm_plan.optimised.total_eur, abs=0.01)


def test_resolve_lp_without_carbon_price(calm_plan):
    _, cost = resolve_lp(calm_plan, eua_eur=0.0, shore_value_eur_per_h=0.0)
    assert cost.ets_eur == pytest.approx(0.0, abs=1e-6)
    assert cost.total_eur < calm_plan.optimised.total_eur


def test_resolve_lp_higher_carbon_price(calm_plan):
    _, cost = resolve_lp(calm_plan, eua_eur=150.0, shore_value_eur_per_h=0.0)
    assert cost.ets_eur > calm_plan.optimised.ets_eur


def test_resolve_lp_values_time_ashore(calm_plan):
    _, cost = resolve_lp(calm_plan, eua_eur=90.0, shore_value_eur_per_h=5000.0)
    assert cost.ashore_h >= calm_plan.optimised.ashore_h - 1e-6


def test_pareto_fronts_never_mix_configurations():
    runs = _runs(
        [
            (f"{R}:pareto:m2_calm:eps50.00", "pareto", "calm", 50.0),
            (f"{R}:pareto:m2_calm:eps49.00", "pareto", "calm", 49.0),
            (f"{R}:pareto:m2_calm_hmax4:eps49.00", "pareto", "calm", 49.0),
            (f"{R}:optimised:m2_calm", "optimised", "calm", 49.0),
            (f"{R}:pareto:m2_mistral_2025_03:eps49.00", "pareto", "mistral_2025_03", 49.0),
        ]
    )
    fronts = pareto_fronts(runs, "calm")
    assert sorted(fronts) == ["m2_calm", "m2_calm_hmax4"]
    assert fronts["m2_calm"]["ashore_h"].tolist() == [49.0, 50.0]
    assert pareto_fronts(runs, "jul_2025") == {}


def test_run_legs_table(calm_rec):
    df = run_legs_table(calm_rec)
    assert list(df.columns) == RUN_LEG_COLUMNS and len(df) == len(calm_rec.legs)


@pytest.mark.parametrize(
    ("selection", "expected"),
    [
        ({"points": [{"customdata": "a"}]}, "a"),
        ({"points": [{"customdata": ["b"]}]}, "b"),
        ({"points": []}, None),
        ({}, None),
        ({"points": [{"customdata": "zzz"}]}, None),
    ],
)
def test_clicked_run_id(selection, expected):
    assert clicked_run_id(selection, ["a", "b"]) == expected
