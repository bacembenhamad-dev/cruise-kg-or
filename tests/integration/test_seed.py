import shutil
from pathlib import Path

import pytest

from cruise.kg.queries import is_seeded
from cruise.kg.seed import seed_graph

ROUTE = "MSC-MERAVIGLIA-2026-07-20"


def _count(driver, query: str) -> int:
    rows, _, _ = driver.execute_query(query)
    return rows[0]["c"]


@pytest.mark.integration
def test_seed_counts(clean_db):
    counts = seed_graph(clean_db)
    assert counts["Ship"] == 1 and counts["Leg"] == 6 and counts["Port"] >= 18


@pytest.mark.integration
def test_seed_is_idempotent(clean_db):
    first = seed_graph(clean_db)
    second = seed_graph(clean_db)
    assert first == second
    rels = _count(clean_db, "MATCH ()-[r]->() RETURN count(r) AS c")
    seed_graph(clean_db)
    assert _count(clean_db, "MATCH ()-[r]->() RETURN count(r) AS c") == rels


@pytest.mark.integration
def test_ship_subject_to_ets_not_to_unknown(clean_db):
    seed_graph(clean_db)
    rows, _, _ = clean_db.execute_query(
        "MATCH (:Ship {imo:9760512})-[:SUBJECT_TO]->(r:Regulation) RETURN collect(r.id) AS ids"
    )
    assert {"EU_ETS", "MED_SOX_ECA", "FUELEU"} <= set(rows[0]["ids"])


@pytest.mark.integration
def test_published_route_legs_in_order(clean_db):
    seed_graph(clean_db)
    rows, _, _ = clean_db.execute_query(
        "MATCH (:Route {id: $r})-[h:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(a:Port), "
        "(l)-[:ARRIVES_AT]->(b:Port) RETURN h.seq AS seq, a.id AS a, b.id AS b, l.nm AS nm, "
        "l.dep_h AS dep, l.arr_h AS arr ORDER BY seq",
        r=ROUTE,
    )
    assert [(r["a"], r["b"]) for r in rows][:2] == [("MRS", "BCN"), ("BCN", "LGO")]
    assert rows[0]["nm"] == 189 and rows[0]["dep"] == 0.0 and rows[0]["arr"] == 13.0
    assert rows[-1]["arr"] is None  # final Marseille arrival is not published


@pytest.mark.integration
def test_reseed_keeps_nodes_the_seed_does_not_own(clean_db):
    seed_graph(clean_db)
    clean_db.execute_query("CREATE (:Source {id: 'RUNTIME_WEATHER_SNAPSHOT'})")
    seed_graph(clean_db)
    q = "MATCH (s:Source {id: 'RUNTIME_WEATHER_SNAPSHOT'}) RETURN count(s) AS c"
    assert _count(clean_db, q) == 1


@pytest.mark.integration
def test_reseed_drops_rows_removed_from_seed(clean_db, tmp_path):
    seed_graph(clean_db)
    seed = tmp_path / "seed"
    shutil.copytree(Path("seed"), seed)
    cons = seed / "port_constraints.csv"
    lines = cons.read_text(encoding="utf-8").splitlines(keepends=True)
    cons.write_text("".join(ln for ln in lines if "GPH_LAGOULETTE" not in ln), encoding="utf-8")
    seed_graph(clean_db, seed)
    q = "MATCH (c:PortConstraint) WHERE c.id ENDS WITH '|GPH_LAGOULETTE' RETURN count(c) AS c"
    assert _count(clean_db, q) == 0


@pytest.mark.integration
def test_is_not_seeded_on_an_empty_graph(clean_db):
    assert not is_seeded(clean_db, 9760512)
