import numpy as np
import pandas as pd
import pytest

from cruise.models.course_lps import COURSE_LPS, Q10
from cruise.models.simplex_check import (
    CONCORDANCE_COLUMNS,
    beale_cycle_line,
    concordance_row,
    main,
)
from tests.kg_fakes import fake_kg


@pytest.mark.unit
def test_concordance_row_on_q10():
    row, res = concordance_row(Q10.label, "max", *Q10.min_form())
    assert list(row) == CONCORDANCE_COLUMNS
    assert row["z HiGHS"] == pytest.approx(90.0) and row["z maison"] == pytest.approx(90.0)
    assert abs(row["Écart"]) < 1e-9 and row["Statut"] == "optimum" and row["Pivots phase I"] == 0
    assert res.status == "optimal"


@pytest.mark.unit
def test_concordance_row_labels_an_infeasible_lp():
    row, _ = concordance_row("x", "min", [1, 1], [[1, 1]], [-1])
    assert row["Statut"] == "irréalisable"
    assert np.isnan(row["z maison"]) and np.isnan(row["z HiGHS"])


@pytest.mark.unit
def test_beale_cycle_line():
    assert beale_cycle_line() == (
        "Série 1, Q21 (Beale 1955), règle du plus grand coefficient : "
        "le simplexe cycle : la base du pivot 0 revient au pivot 6"
    )


@pytest.mark.unit
def test_main_prints_the_concordance_and_writes_the_csv(monkeypatch, capsys, tmp_path, calm_plan):
    fake_kg(monkeypatch)
    monkeypatch.setattr("cruise.models.schedule.plan_cruise", lambda *a, **k: calm_plan)
    monkeypatch.setattr("cruise.models.simplex_check.OUT_DIR", tmp_path)
    main(["calm"])
    out = capsys.readouterr().out
    assert "Simplexe maison (tableau, phase I / phase II, règle de Bland) contre HiGHS" in out
    for lp in COURSE_LPS:
        assert lp.label in out
    assert "M2 calm (€)" in out and "Dualité forte (M2) : b·y = " in out
    df = pd.read_csv(tmp_path / "simplex_calm.csv")
    assert list(df.columns) == CONCORDANCE_COLUMNS and len(df) == 4
