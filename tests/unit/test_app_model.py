import dataclasses
from types import SimpleNamespace

import pandas as pd
import pytest
from shapely.geometry import LineString

from cruise.app.model import (
    RUN_LEG_COLUMNS,
    RUN_LIST_LABELS,
    ZONE_ALERT_COLUMNS,
    clicked_run_id,
    cruise_hours,
    drop_lp_gap,
    hour_window,
    leg_lines,
    pareto_fronts,
    resolve_lp,
    run_legs_table,
    run_list_fr,
    speed_table,
    zone_alerts_table,
)
from cruise.app.texts import SITUATION_LABELS
from cruise.data.distances import load_distance_matrix
from cruise.data.recovery_rules import SITUATION_IDS
from cruise.kg.runs import RUN_LIST_COLUMNS
from cruise.models.runs import TOTAL_LABELS, compare_runs
from cruise.weather.snapshot import SnapshotError, index_at
from cruise.weather.summaries import zone_conditions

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


def test_run_list_fr():
    df = run_list_fr(
        _runs(
            [
                (f"{R}:optimised:m2_calm", "optimised", "calm", 0.0),
                (f"{R}:pareto:m2_calm:eps49.00", "pareto", "calm", 49.0),
            ]
        ).assign(params_hash=lambda d: d["params_hash"] + "0123456789")
    )
    assert list(df.columns) == list(RUN_LIST_LABELS.values())
    assert df["Empreinte"].str.len().max() == 8
    assert set(df["Type"]) <= {"optimisé", "Pareto"}


def test_leg_lines(calm_rec):
    lines = leg_lines(calm_rec)
    assert len(lines) == len(calm_rec.legs)
    assert all(isinstance(x, LineString) for x in lines)


def test_speed_table(calm_rec):
    legs = tuple(dataclasses.replace(x, v_kn=x.v_kn + 1.0) for x in calm_rec.legs)
    df = speed_table(calm_rec, dataclasses.replace(calm_rec, legs=legs))
    assert list(df.columns) == ["Leg", "Vitesse A (kn)", "Vitesse B (kn)", "Écart (kn)"]
    assert df["Écart (kn)"].tolist() == pytest.approx([1.0] * len(calm_rec.legs))


def test_drop_lp_gap(calm_rec):
    totals = compare_runs(calm_rec, calm_rec)["totals"]
    out = drop_lp_gap(totals)
    assert len(out) == len(totals) - 1
    assert TOTAL_LABELS["lp_gap"] not in out["Indicateur"].tolist()


def test_zone_alerts_table(scen, wzones, params):
    df = zone_alerts_table(zone_conditions(scen["mistral_2025_03"], wzones, (0.0, 24.0), params))
    assert list(df.columns) == ZONE_ALERT_COLUMNS and len(df) == len(wzones)


def test_cruise_hours(scen, published_legs):
    c = SimpleNamespace(snap=scen["calm"], legs=published_legs, dm=load_distance_matrix())
    lo, hi = cruise_hours(c)
    lo_w, hi_w = hour_window(c.snap)
    assert lo == 0.0 and 0.0 < hi <= hi_w and lo_w <= 0


def test_situation_labels_cover_the_ids():
    assert set(SITUATION_LABELS) == set(SITUATION_IDS)
