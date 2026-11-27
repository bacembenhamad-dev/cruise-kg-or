import pytest
import shapely

from cruise.data.sea_graph import load_sea_graph, route_geometry
from cruise.data.seed_files import SEED_DIR, load_parameters
from cruise.data.zones import load_land, regulatory_zones, weather_zones
from cruise.kg.queries import zones_crossed
from cruise.weather.snapshot import load_scenarios
from cruise.weather.summaries import zone_conditions
from tests.constants import BBOX

ROUTE = "MSC-MERAVIGLIA-2026-07-20"


@pytest.mark.integration
def test_first_leg_crosses_pssa_fr3nm_and_lion(seeded):
    df = zones_crossed(seeded, ROUTE, "mistral_2025_03")
    leg1 = df[df["seq"] == 1].set_index("zone_id")
    assert {"NWMED_PSSA", "FR_3NM", "LION"} <= set(leg1.index)
    assert not leg1.loc["NWMED_PSSA", "binding"] and leg1.loc["FR_3NM", "binding"]
    assert leg1.loc["LION", "alert_level"] == "rouge"


@pytest.mark.integration
def test_july_lion_not_red(seeded):
    df = zones_crossed(seeded, ROUTE, "jul_2025")
    assert (df.query("zone_id == 'LION'")["alert_level"] != "rouge").all()


@pytest.mark.integration
def test_weather_zone_lengths_fit_in_the_leg(seeded):
    df = zones_crossed(seeded, ROUTE, "calm")
    legs = {
        r["seq"]: r["nm"]
        for r in seeded.execute_query(
            "MATCH (:Route {id:$r})-[:HAS_LEG]->(l) RETURN l.seq AS seq, l.sea_nm AS nm", r=ROUTE
        )[0]
    }
    w = df[df["zone_label"] == "WeatherZone"].groupby("seq")["nm_inside"].sum()
    assert all(w[s] <= legs[s] + 0.5 for s in w.index)


@pytest.mark.integration
def test_unknown_scenario_raises(seeded):
    with pytest.raises(ValueError, match="nope"):
        zones_crossed(seeded, ROUTE, "nope")


@pytest.mark.integration
def test_row_shape_and_nulls(seeded):
    df = zones_crossed(seeded, ROUTE, "mistral_2025_03")
    assert list(df["seq"]) == sorted(df["seq"])
    reg = df[df["zone_label"] == "RegulatoryZone"]
    wea = df[df["zone_label"] == "WeatherZone"]
    assert reg["hs_max"].map(lambda v: v is None).all()
    assert reg["alert_level"].map(lambda v: v is None).all()
    assert wea["binding"].map(lambda v: v is None).all()
    assert wea["regulations"].map(lambda v: v == []).all()
    assert all(isinstance(b, bool) for b in reg["binding"])
    assert (df["nm_inside"] > 0.05).all()
    med = reg[reg["zone_id"] == "MED"]
    assert len(med) == 6 and med["regulations"].map(bool).all()


@pytest.mark.integration
def test_zone_values_come_from_the_scenario(seeded):
    jul = zones_crossed(seeded, ROUTE, "jul_2025").query("zone_id == 'LION'")
    mis = zones_crossed(seeded, ROUTE, "mistral_2025_03").query("zone_id == 'LION'")
    assert mis["hs_max"].iloc[0] > jul["hs_max"].iloc[0]


@pytest.mark.integration
def test_graph_matches_python_scenarios(seeded):
    rows = seeded.execute_query(
        "MATCH (s:Scenario)-[c:CONDITIONS]->(z:WeatherZone) "
        "RETURN s.id AS s, count(c) AS n, collect(DISTINCT s.seeded)[0] AS seeded"
    )[0]
    n_zones = len(weather_zones(SEED_DIR, load_land()))
    assert {r["s"]: r["n"] for r in rows} == {k: n_zones for k in load_scenarios()}
    assert all(r["seeded"] for r in rows)
    src = {
        r["s"]: sorted(r["src"])
        for r in seeded.execute_query(
            "MATCH (s:Scenario)-[:SOURCED_FROM]->(x) RETURN s.id AS s, collect(x.id) AS src"
        )[0]
    }
    assert src["calm"] == ["ASSUMPTION"]
    assert src["jul_2025"] == ["OPEN_METEO_ARCHIVE", "OPEN_METEO_MARINE"]


@pytest.mark.integration
@pytest.mark.parametrize(("seq", "a", "b"), [(1, "MRS", "BCN"), (3, "LGO", "PMO")])
def test_leg_geometry_is_the_route_geometry_around_it_mpa(seeded, seq, a, b):
    g = load_sea_graph()
    row = seeded.execute_query(
        "MATCH (:Route {id:$r})-[:HAS_LEG]->(l:Leg {seq: $seq}) "
        "RETURN l.geometry AS wkt, l.sea_nm AS nm",
        r=ROUTE,
        seq=seq,
    )[0][0]
    it_mpa = regulatory_zones(SEED_DIR, load_land(), BBOX)["IT_MPA"]
    nm, line = route_geometry(g, a, b, avoid=it_mpa)
    assert row["wkt"].startswith("LINESTRING")
    assert row["nm"] == pytest.approx(nm)
    assert shapely.from_wkt(row["wkt"]).equals_exact(line, 1e-5)


@pytest.mark.integration
def test_published_legs_do_not_cross_it_mpa(seeded):
    df = zones_crossed(seeded, ROUTE, "calm")
    assert "IT_MPA" not in set(df["zone_id"])


def _whole_cruise(driver, sid, zid):
    rows, _, _ = driver.execute_query(
        "MATCH (:Scenario {id: $s})-[c:CONDITIONS]->(:WeatherZone {id: $z}) "
        "RETURN c.hs_max AS hs_max",
        s=sid,
        z=zid,
    )
    return rows[0]["hs_max"]


@pytest.mark.integration
def test_last_leg_lion_is_the_weather_during_that_leg(seeded):
    df = zones_crossed(seeded, ROUTE, "mistral_2025_03")
    lion6 = df[(df["seq"] == 6) & (df["zone_id"] == "LION")].iloc[0]
    assert lion6["alert_level"] != "rouge"  # the h9 Mistral peak is long over by h144
    assert lion6["hs_max"] < _whole_cruise(seeded, "mistral_2025_03", "LION")
    assert (lion6["window_start_h"], lion6["window_end_h"]) == (144.0, 168.0)  # arr_h null: +24


@pytest.mark.integration
@pytest.mark.parametrize("sid", ["mistral_2025_03", "jul_2025", "calm"])
def test_first_leg_lion_equals_zone_conditions_over_the_leg_window(seeded, sid):
    leg = seeded.execute_query(
        "MATCH (:Route {id:$r})-[:HAS_LEG]->(l:Leg {seq: 1}) RETURN l.dep_h AS d, l.arr_h AS a",
        r=ROUTE,
    )[0][0]
    wz = weather_zones(SEED_DIR, load_land())
    want = zone_conditions(
        load_scenarios()[sid], {"LION": wz["LION"]}, (leg["d"], leg["a"]), load_parameters()
    ).iloc[0]
    df = zones_crossed(seeded, ROUTE, sid)
    got = df[(df["seq"] == 1) & (df["zone_id"] == "LION")].iloc[0]
    assert got["hs_max"] == pytest.approx(want["hs_max"])
    assert got["wind_max"] == pytest.approx(want["wind_max"])
    assert got["alert_level"] == want["alert_level"]
    assert (got["window_start_h"], got["window_end_h"]) == (leg["d"], leg["a"])


@pytest.mark.integration
def test_window_columns_and_one_exposure_per_weather_crossing(seeded):
    df = zones_crossed(seeded, ROUTE, "jul_2025")
    assert list(df.columns)[-2:] == ["window_start_h", "window_end_h"]
    reg = df[df["zone_label"] == "RegulatoryZone"]
    wea = df[df["zone_label"] == "WeatherZone"]
    assert reg["window_start_h"].map(lambda v: v is None).all()
    assert reg["window_end_h"].map(lambda v: v is None).all()
    assert (wea["window_end_h"] > wea["window_start_h"]).all()
    rows, _, _ = seeded.execute_query(
        "MATCH (:Route {id:$r})-[:HAS_LEG]->(l:Leg)-[x:EXPOSURE]->(z:WeatherZone) "
        "RETURN x.scenario_id AS s, count(*) AS n, "
        "       sum(CASE WHEN (l)-[:CROSSES]->(z) THEN 1 ELSE 0 END) AS crossed",
        r=ROUTE,
    )
    n_weather_crossings = len(wea)
    assert {r["s"]: (r["n"], r["crossed"]) for r in rows} == {
        s: (n_weather_crossings, n_weather_crossings) for s in load_scenarios()
    }
