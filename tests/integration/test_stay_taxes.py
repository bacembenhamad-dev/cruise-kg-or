import pandas as pd
import pytest

from cruise.kg.queries import stay_taxes
from tests.constants import STAY_TAX_2026

ROUTE = "MSC-MERAVIGLIA-2026-07-20"


@pytest.mark.integration
def test_q10_barcelona_tax_2026(seeded):
    df = stay_taxes(seeded, ROUTE, 2026)
    pd.testing.assert_frame_equal(df.reset_index(drop=True), STAY_TAX_2026, check_dtype=False)


@pytest.mark.integration
def test_q10_tax_not_in_force_in_2025(seeded):
    assert stay_taxes(seeded, ROUTE, 2025).empty
