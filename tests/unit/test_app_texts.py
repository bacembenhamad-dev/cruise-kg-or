import pytest

from cruise.app.texts import (
    COMPAT_LABELS,
    EQUATIONS,
    LEADS,
    LIMITS,
    METHOD_COLUMNS,
    METHOD_ROWS,
    PROVENANCE_LABELS,
    fr_num,
)
from cruise.kg.queries import PROVENANCE_KEYS
from tests.constants import COMPAT_2026

pytestmark = pytest.mark.unit


def test_fr_num():
    assert fr_num(611890.45, 2) == "611 890,45"
    assert fr_num(0.0) == "0"
    assert fr_num(-1234.5, 1) == "-1 234,5"
    assert fr_num(float("nan")) == "—"


def test_limits_leads_and_method_rows():
    assert len(LIMITS) == 5 and all(x.endswith(".") for x in LIMITS)
    assert len(LEADS) == 4
    assert len(METHOD_ROWS) == 14
    assert all(len(r) == len(METHOD_COLUMNS) == 5 for r in METHOD_ROWS)
    assert METHOD_ROWS[0][:2] == ("Formulation de M2", "Ch1")


def test_equations():
    assert len(EQUATIONS) == 9
    assert all(e.latex.strip() and e.title and e.chapter for e in EQUATIONS)


def test_labels_cover_their_keys():
    assert set(COMPAT_LABELS) == set(COMPAT_2026.columns)
    assert set(PROVENANCE_LABELS) == set(PROVENANCE_KEYS)
