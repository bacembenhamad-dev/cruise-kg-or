from pathlib import Path

import pandas as pd
import pytest
import yaml

from cruise.data.recovery_rules import MODEL_EDITS, SITUATION_IDS, load_recovery_rules
from cruise.data.seed_files import SeedError
from tests.constants import BERTH_2026, ETS_2026, RULES_PMI_2026, STAY_TAX_2026
from tests.kg_fakes import fake_itinerary_rules

pytestmark = pytest.mark.unit


def test_rules_load_from_the_seed():
    sits, meas = load_recovery_rules()
    assert {s.id for s in sits} == set(SITUATION_IDS)
    assert {m.model_edit for m in meas} == set(MODEL_EDITS)
    storm = next(s for s in sits if s.id == "STORM_LEG")
    assert storm.measures[0] == "KEEP" and len(storm.measures) == 6


def _mutate(raw: dict, bad: str) -> None:
    if bad == "unknown_edit":
        raw["measures"][0]["model_edit"] = "teleport"
    elif bad == "missing_situation":
        raw["situations"] = raw["situations"][1:]
    elif bad == "dangling_measure":
        raw["situations"][0]["measures"].append("NO_SUCH_MEASURE")
    elif bad == "duplicate_id":
        raw["measures"].append(dict(raw["measures"][0]))


@pytest.mark.parametrize(
    "bad", ["unknown_edit", "missing_situation", "dangling_measure", "duplicate_id"]
)
def test_bad_rules_raise_seed_error(tmp_path, bad):
    raw = yaml.safe_load(Path("seed/recovery.yaml").read_text(encoding="utf-8"))
    _mutate(raw, bad)
    (tmp_path / "recovery.yaml").write_text(
        yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8"
    )
    with pytest.raises(SeedError):
        load_recovery_rules(tmp_path)


def test_missing_file_raises_seed_error(tmp_path):
    with pytest.raises(SeedError):
        load_recovery_rules(tmp_path)


def test_fake_rules_match_the_published_constants():
    r = fake_itinerary_rules(["MRS", "BCN", "LGO", "PMO", "NAP", "LIV", "MRS"])
    assert dict(zip(r.legs.seq, r.legs.ets_factor, strict=True)) == ETS_2026
    pd.testing.assert_frame_equal(r.berths, BERTH_2026, check_dtype=False)
    pd.testing.assert_frame_equal(r.taxes, STAY_TAX_2026, check_dtype=False)


def test_fake_rules_match_the_palma_constant():
    r = fake_itinerary_rules(["MRS", "PMI", "LGO", "PMO", "NAP", "LIV", "MRS"])
    for got, want in zip(r, RULES_PMI_2026, strict=True):
        pd.testing.assert_frame_equal(got, want, check_dtype=False)
