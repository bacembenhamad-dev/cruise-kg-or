"""Saved runs in the graph: round trip, atomic refusals, survival of `make seed`."""

import dataclasses
import math

import pytest

from cruise.data.fleet import load_ship
from cruise.kg.runs import RUN_LIST_COLUMNS, list_runs, load_run, save_run
from cruise.kg.seed import seed_graph

pytestmark = pytest.mark.integration


@pytest.fixture
def rec(calm_rec):
    return calm_rec


def _eq(x, y) -> bool:
    if isinstance(x, float) and isinstance(y, float):
        return (math.isnan(x) and math.isnan(y)) or x == y
    if isinstance(x, dict) and isinstance(y, dict):
        return x.keys() == y.keys() and all(_eq(x[k], y[k]) for k in x)
    if isinstance(x, tuple) and isinstance(y, tuple):
        return len(x) == len(y) and all(_eq(a, b) for a, b in zip(x, y, strict=True))
    if dataclasses.is_dataclass(x) and dataclasses.is_dataclass(y):
        return type(x) is type(y) and all(
            _eq(getattr(x, f.name), getattr(y, f.name)) for f in dataclasses.fields(x)
        )
    return x == y


def _same(a, b) -> bool:
    """NaN-aware equality of two RunRecords."""
    return _eq(a, b)


def _counts(driver) -> tuple[int, int]:
    n, _, _ = driver.execute_query("MATCH (n) RETURN count(n) AS c")
    r, _, _ = driver.execute_query("MATCH ()-[x]->() RETURN count(x) AS c")
    return n[0]["c"], r[0]["c"]


def test_round_trip(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones)
    assert _same(load_run(seeded, rec.run_id), rec)
    rows, _, _ = seeded.execute_query(
        "MATCH (:Route {id: $id})-[:HAS_LEG]->(l)-[:DEPARTS_FROM]->(p:Port) "
        "RETURN l.seq AS s, p.id AS p ORDER BY s",
        id=rec.run_id,
    )
    assert [r["p"] for r in rows] == [leg.a for leg in rec.legs]


def test_save_twice_changes_nothing(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones)
    before = _counts(seeded)
    save_run(seeded, rec, load_ship().imo, zones)
    assert _counts(seeded) == before


def test_saved_legs_cross_the_zones(
    seeded, rec, zones, wzones
):  # calm leg 1 MRS-BCN crosses the Gulf of Lion
    save_run(seeded, rec, load_ship().imo, {**zones, **wzones})
    rows, _, _ = seeded.execute_query(
        "MATCH (:Route {id: $id})-[:HAS_LEG]->(:Leg {seq: 1})-[:CROSSES]->"
        "(z:WeatherZone {id: 'LION'}) RETURN count(z) AS n",
        id=rec.run_id,
    )
    assert rows[0]["n"] == 1


def test_nan_kpis_round_trip(seeded, rec, zones):
    legs = (dataclasses.replace(rec.legs[0], max_hs_m=float("nan")),) + rec.legs[1:]
    r = dataclasses.replace(
        rec,
        run_id=rec.run_id + ":nan",
        legs=legs,
        totals={**rec.totals, "max_hs_m": float("nan")},
    )
    save_run(seeded, r, load_ship().imo, zones)
    got = load_run(seeded, r.run_id)
    assert math.isnan(got.legs[0].max_hs_m) and math.isnan(got.totals["max_hs_m"])
    assert _same(got, r)


def test_none_param_round_trips(seeded, rec, zones):
    r = dataclasses.replace(
        rec, run_id=rec.run_id + ":none", params={**rec.params, "ashore_min_h": None}
    )
    save_run(seeded, r, load_ship().imo, zones)
    assert _same(load_run(seeded, r.run_id), r)


def test_save_refuses_a_missing_scenario_and_writes_nothing(seeded, rec, zones):
    r = dataclasses.replace(rec, run_id=rec.run_id + ":ghost", scenario_id="no_such_scenario")
    before = _counts(seeded)
    with pytest.raises(ValueError, match="make seed"):
        save_run(seeded, r, load_ship().imo, zones)
    with pytest.raises(KeyError):
        load_run(seeded, r.run_id)
    assert _counts(seeded) == before


def test_save_refuses_the_published_route(seeded, rec, zones):
    r = dataclasses.replace(rec, run_id="MSC-MERAVIGLIA-2026-07-20")
    with pytest.raises(ValueError, match="route publiée"):
        save_run(seeded, r, load_ship().imo, zones)
    rows, _, _ = seeded.execute_query(
        "MATCH (r:Route {id: 'MSC-MERAVIGLIA-2026-07-20'})-[:HAS_LEG]->(l) "
        "RETURN r.kind AS k, count(l) AS n"
    )
    assert rows[0]["k"] == "published" and rows[0]["n"] == 6


def test_seed_keeps_saved_runs(seeded, rec, zones):
    r = dataclasses.replace(rec, run_id=rec.run_id + ":kept")
    save_run(seeded, r, load_ship().imo, zones)
    seed_graph(seeded)
    assert _same(load_run(seeded, r.run_id), r)


def test_list_runs(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones)
    t = list_runs(seeded)
    assert list(t.columns) == RUN_LIST_COLUMNS and rec.run_id in set(t["run_id"])
    assert "MSC-MERAVIGLIA-2026-07-20" not in set(t["run_id"])


def test_list_runs_shows_the_params_hash(seeded, rec, zones):
    save_run(seeded, rec, load_ship().imo, zones)
    row = list_runs(seeded).set_index("run_id").loc[rec.run_id]
    assert row["params_hash"] == rec.params_hash
