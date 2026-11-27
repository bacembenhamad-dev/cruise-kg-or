import shutil
from pathlib import Path

import pytest

from cruise.data.regulations import ets_berth_factor, ets_leg_factor, load_regulations
from cruise.data.seed_files import SeedError


@pytest.fixture(scope="module")
def regs():
    return {r.id: r for r in load_regulations(Path("seed"))}


@pytest.mark.unit
@pytest.mark.parametrize(
    "dep_eu,arr_eu,year,expected",
    [
        (True, True, 2026, 1.0),
        (True, False, 2026, 0.5),
        (False, True, 2026, 0.5),
        (True, True, 2024, 0.4),
        (True, False, 2025, 0.35),
        (True, True, 2030, 1.0),
        (True, True, 2023, 0.0),
        (False, False, 2026, 0.0),
    ],
)
def test_ets_leg_factor(regs, dep_eu, arr_eu, year, expected):
    assert ets_leg_factor(dep_eu, arr_eu, year, regs["EU_ETS"]) == pytest.approx(expected)


@pytest.mark.unit
def test_berth_in_la_goulette_not_covered(regs):
    assert ets_berth_factor(False, 2026, regs["EU_ETS"]) == 0.0
    assert ets_berth_factor(True, 2025, regs["EU_ETS"]) == pytest.approx(0.7)


@pytest.mark.unit
def test_pssa_is_not_binding(regs):
    assert regs["NWMED_PSSA"].binding is False


@pytest.mark.unit
def test_expected_regulations_present(regs):
    assert {
        "MED_SOX_ECA",
        "EU_ETS",
        "FUELEU",
        "NWMED_PSSA",
        "FR_OPENLOOP_3NM",
        "ES_BCN_OPENLOOP",
        "IT_MPA_2NM",
        "BCN_CRUISE_TAX",
    } <= set(regs)


@pytest.mark.unit
def test_unknown_source_raises(tmp_path):
    shutil.copy(Path("seed/sources.csv"), tmp_path / "sources.csv")
    (tmp_path / "regulations.yaml").write_text(
        "- {id: X, instrument: x, kind: emission, binding: true,\n"
        "   applies_to: [], source_id: NOPE}\n",
        encoding="utf-8",
    )
    with pytest.raises(SeedError, match="NOPE"):
        load_regulations(tmp_path)
