from pathlib import Path

import pytest

from cruise.data.fleet import load_itinerary, load_ports
from cruise.data.regulations import ets_leg_factor, load_regulations
from cruise.kg.queries import (
    compatible_ports,
    is_seeded,
    leg_ets_factors,
    port_windows,
    provenance,
)

ROUTE = "MSC-MERAVIGLIA-2026-07-20"
IMO = 9760512


@pytest.fixture(scope="module")
def compat(seeded):
    return compatible_ports(seeded, IMO, ukc_m=0.5).set_index("port_id")


@pytest.mark.integration
def test_la_goulette_flagged_as_conflict(compat):
    assert compat.loc["LGO", "conflict"] and not compat.loc["LGO", "ok_conservative"]
    assert compat.loc["LGO", "ok_optimistic"] and compat.loc["LGO", "reason"] == "tirant d'eau"


@pytest.mark.integration
def test_bonifacio_too_short(compat):
    assert not compat.loc["BON", "ok_optimistic"] and compat.loc["BON", "reason"] == "longueur"


@pytest.mark.integration
def test_marseille_barcelona_compatible(compat):
    assert compat.loc["MRS", "ok_conservative"] and compat.loc["BCN", "ok_conservative"]
    assert compat.loc["MRS", "reason"] is None


@pytest.mark.integration
def test_tender_and_passenger_cap_reasons(compat):
    assert compat.loc["VFR", "reason"] == "mouillage seulement"
    assert compat.loc["CEQ", "reason"] == "plafond passagers"


@pytest.mark.integration
def test_every_port_is_evaluated(compat):
    assert set(compat.index) == set(load_ports(Path("seed"))["id"])


@pytest.mark.integration
def test_unknown_ship_raises(seeded):
    with pytest.raises(ValueError, match="123"):
        compatible_ports(seeded, 123, ukc_m=0.5)


@pytest.mark.integration
def test_tunisia_legs_half_covered(seeded):
    df = leg_ets_factors(seeded, ROUTE, 2026).set_index("seq")
    assert df.loc[2, "ets_factor"] == 0.5 and df.loc[3, "ets_factor"] == 0.5
    assert df.loc[1, "ets_factor"] == 1.0


@pytest.mark.integration
@pytest.mark.parametrize("year", [2023, 2024, 2025, 2026, 2027])
def test_cypher_ets_mirrors_python(seeded, year):
    ets = {r.id: r for r in load_regulations(Path("seed"))}["EU_ETS"]
    eu = load_ports(Path("seed")).set_index("id")["eu"]
    df = leg_ets_factors(seeded, ROUTE, year)
    expected = [ets_leg_factor(eu[a], eu[b], year, ets) for a, b in zip(df["dep"], df["arr"])]
    assert df["ets_factor"].tolist() == pytest.approx(expected)


@pytest.mark.integration
def test_port_windows_round_trip_the_itinerary(seeded):
    df = port_windows(seeded, ROUTE)
    calls = load_itinerary(Path("seed"))
    assert df["port_id"].tolist() == [c.port_id for c in calls]
    got = [(r.arr_h, r.dep_h) for r in df.itertuples()]
    assert got == [(c.arr_h, c.dep_h) for c in calls]


@pytest.mark.integration
def test_provenance_of_la_goulette_lists_both_sources(seeded):
    pubs = {s["publisher"] for s in provenance(seeded, "Port", "id", "LGO")}
    assert len(pubs) >= 2 and {"MedCruise Association", "Global Ports Holding"} <= pubs


@pytest.mark.integration
def test_provenance_rejects_unknown_label(seeded):
    with pytest.raises(ValueError, match="label"):
        provenance(seeded, "Port) DETACH DELETE (x", "id", "LGO")


@pytest.mark.integration
def test_provenance_rejects_unknown_label_with_none_key(seeded):
    with pytest.raises(ValueError, match="label"):
        provenance(seeded, "Port {id: 'LGO'}) RETURN 'INJECTED' AS id //", None, "LGO")


@pytest.mark.integration
def test_is_seeded(seeded):
    assert is_seeded(seeded, IMO)
