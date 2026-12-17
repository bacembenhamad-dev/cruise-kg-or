import pandas as pd
import pytest

from cruise.data.recovery_rules import MODEL_EDITS
from cruise.kg.queries import (
    berth_rules,
    compatible_ports,
    itinerary_rules,
    leg_ets_factors,
    situation_measures,
    stay_taxes,
)
from tests.constants import COMPAT_2026, RULES_PMI_2026

ROUTE = "MSC-MERAVIGLIA-2026-07-20"
IMO = 9760512
PUBLISHED = ["MRS", "BCN", "LGO", "PMO", "NAP", "LIV", "MRS"]


@pytest.mark.integration
def test_q6_situations_recommend_measures(seeded):
    df = situation_measures(seeded)
    storm = df[df.situation_id == "STORM_LEG"]
    assert list(storm.measure_id) == [
        "KEEP",
        "DELAY_DEPARTURE",
        "SHORTEN_STAY",
        "SKIP_CALL",
        "SUBSTITUTE_CALL",
        "SWAP_CALLS",
    ]
    assert set(df.model_edit) <= set(MODEL_EDITS) and list(storm["rank"]) == [1, 2, 3, 4, 5, 6]


@pytest.mark.integration
def test_q11_equals_q2_q9_q10_on_the_published_route(seeded):
    r = itinerary_rules(seeded, IMO, PUBLISHED, 2026)
    pd.testing.assert_frame_equal(r.legs, leg_ets_factors(seeded, ROUTE, 2026), check_dtype=False)
    pd.testing.assert_frame_equal(r.berths, berth_rules(seeded, ROUTE, 2026), check_dtype=False)
    pd.testing.assert_frame_equal(r.taxes, stay_taxes(seeded, ROUTE, 2026), check_dtype=False)


@pytest.mark.integration
def test_q11_on_an_edited_sequence(seeded):
    r = itinerary_rules(seeded, IMO, ["MRS", "PMI", "LGO", "PMO", "NAP", "LIV", "MRS"], 2026)
    for got, want in zip(r, RULES_PMI_2026, strict=True):
        pd.testing.assert_frame_equal(got.reset_index(drop=True), want, check_dtype=False)


@pytest.mark.integration
def test_q11_rejects_an_unknown_port(seeded):
    with pytest.raises(ValueError, match="XXX"):
        itinerary_rules(seeded, IMO, ["MRS", "XXX", "MRS"], 2026)


@pytest.mark.integration
def test_q11_rejects_unknown_imo_and_short_sequences(seeded):
    with pytest.raises(ValueError, match="123"):
        itinerary_rules(seeded, 123, PUBLISHED, 2026)
    with pytest.raises(ValueError, match="at least 2"):
        itinerary_rules(seeded, IMO, ["MRS"], 2026)


@pytest.mark.integration
def test_q1_matches_the_test_constant(seeded):
    pd.testing.assert_frame_equal(
        compatible_ports(seeded, IMO, ukc_m=0.5), COMPAT_2026, check_dtype=False
    )
