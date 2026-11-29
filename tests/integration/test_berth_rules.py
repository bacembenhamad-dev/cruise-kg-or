import pandas as pd
import pytest

from cruise.data.fleet import load_ports
from cruise.data.regulations import ets_berth_factor, load_regulations
from cruise.kg.queries import berth_rules
from tests.constants import BERTH_2026

ROUTE = "MSC-MERAVIGLIA-2026-07-20"


@pytest.mark.integration
def test_q9_berth_rules_2026(seeded):
    df = berth_rules(seeded, ROUTE, 2026)
    pd.testing.assert_frame_equal(df, BERTH_2026, check_dtype=False)


@pytest.mark.integration
def test_q9_mirrors_ets_berth_factor_in_2024(seeded):
    df = berth_rules(seeded, ROUTE, 2024)
    assert df["ets_factor"].tolist() == pytest.approx([0.4, 0.0, 0.4, 0.4, 0.4])
    ets = next(r for r in load_regulations() if r.id == "EU_ETS")
    eu = load_ports().set_index("id")["eu"].to_dict()
    expected = [ets_berth_factor(eu[p], 2024, ets) for p in df["port_id"]]
    assert df["ets_factor"].tolist() == pytest.approx(expected)
