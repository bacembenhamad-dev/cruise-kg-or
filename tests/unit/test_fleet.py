import shutil
from pathlib import Path

import pytest

from cruise.data.fleet import load_itinerary, load_port_constraints, load_ports, load_ship
from cruise.data.seed_files import SeedError

ITIN = "itinerary_meraviglia_2026-07-20.csv"


@pytest.mark.unit
def test_itinerary_is_round_trip_from_marseille():
    calls = load_itinerary(Path("seed"))
    assert [c.port_id for c in calls] == ["MRS", "BCN", "LGO", "PMO", "NAP", "LIV", "MRS"]


@pytest.mark.unit
def test_itinerary_hours_strictly_increase():
    calls = load_itinerary(Path("seed"))
    times = [t for c in calls for t in (c.arr_h, c.dep_h) if t is not None]
    assert times == sorted(times) and len(set(times)) == len(times)
    assert calls[0].dep_h == 0.0 and calls[1].arr_h == pytest.approx(13.0)  # 19:00 → 08:00


@pytest.mark.unit
def test_itinerary_final_arrival_unpublished():
    last = load_itinerary(Path("seed"))[-1]
    assert (last.seq, last.arr_h, last.dep_h) == (6, None, None)


@pytest.mark.unit
def test_itinerary_rejects_time_going_backwards(tmp_path):
    shutil.copy(Path("seed/sources.csv"), tmp_path / "sources.csv")
    (tmp_path / ITIN).write_text(
        "seq,port_id,day,arr,dep,source_id\n"
        "0,MRS,1,,19:00,ASSUMPTION\n"
        "1,BCN,1,08:00,18:00,ASSUMPTION\n",
        encoding="utf-8",
    )
    with pytest.raises(SeedError, match="BCN"):
        load_itinerary(tmp_path)


@pytest.mark.unit
def test_itinerary_hours_are_utc():
    # published times are local: CEST (UTC+2) in Europe, UTC+1 in Tunisia (no DST)
    calls = {c.port_id: c for c in load_itinerary(Path("seed"))[:4]}
    assert (calls["LGO"].arr_h, calls["LGO"].dep_h) == (62.0, 72.0)
    assert calls["PMO"].arr_h == 86.0  # La Goulette -> Palermo takes 14 h, not 15 h


@pytest.mark.unit
def test_overnight_call_uses_dep_day(tmp_path):
    shutil.copy(Path("seed/sources.csv"), tmp_path / "sources.csv")
    (tmp_path / ITIN).write_text(
        "seq,port_id,day,arr,dep_day,dep,utc_offset_h,source_id\n"
        "0,MRS,1,,,19:00,2,ASSUMPTION\n"
        "1,BCN,2,20:00,3,01:00,2,ASSUMPTION\n",
        encoding="utf-8",
    )
    bcn = load_itinerary(tmp_path)[1]
    assert (bcn.arr_h, bcn.dep_h) == (25.0, 30.0)


@pytest.mark.unit
def test_duplicate_constraint_from_one_source_raises(tmp_path):
    for f in ("sources.csv", "ports.csv"):
        shutil.copy(Path("seed") / f, tmp_path / f)
    (tmp_path / "port_constraints.csv").write_text(
        "port_id,type,value,unit,source_id,status\n"
        "LGO,max_draft_m,9.0,m,MEDCRUISE,verified\n"
        "LGO,max_draft_m,8.4,m,MEDCRUISE,verified\n",
        encoding="utf-8",
    )
    with pytest.raises(SeedError, match="LGO"):
        load_port_constraints(tmp_path)


@pytest.mark.unit
def test_la_goulette_keeps_both_draft_sources():
    rows = load_port_constraints(Path("seed")).query("port_id == 'LGO' and type == 'max_draft_m'")
    assert sorted(rows["value"]) == [8.4, 9.0]


@pytest.mark.unit
def test_constraints_reference_known_ports_and_types():
    ports = set(load_ports(Path("seed"))["id"])
    cons = load_port_constraints(Path("seed"))
    assert set(cons["port_id"]) <= ports
    assert set(cons["type"]) <= {"max_loa_m", "max_draft_m", "depth_m", "max_pax", "ships_per_day"}


@pytest.mark.unit
def test_ports_flags():
    ports = load_ports(Path("seed")).set_index("id")
    assert len(ports) == 18
    assert not ports.loc["LGO", "eu"] and ports.loc["VLT", "eu"]
    assert ports.loc["VFR", "tender_only"] and not ports.loc["MRS", "tender_only"]


@pytest.mark.unit
def test_ship_dimensions():
    s = load_ship(Path("seed"))
    assert (s.imo, s.loa_m, s.draft_m) == (9760512, 315.83, 8.75)
