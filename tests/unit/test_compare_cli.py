import pytest

from cruise.kg.runs import RUN_LIST_COLUMNS
from cruise.models import compare


class _Driver:
    def close(self):
        pass


@pytest.fixture
def fake_driver(monkeypatch):
    monkeypatch.setattr("cruise.kg.driver.get_driver", _Driver)


@pytest.mark.unit
def test_compare_prints_four_sections(monkeypatch, capsys, fake_driver, calm_rec):
    monkeypatch.setattr("cruise.kg.runs.load_run", lambda driver, rid: calm_rec)
    compare.main(["a", "b"])
    out = capsys.readouterr().out
    marks = ["Paramètres", "aucune différence", "Totaux", "Trajets", "Valeur d'une heure"]
    positions = [out.index(m) for m in marks]
    assert positions == sorted(positions)


@pytest.mark.unit
def test_compare_unknown_run_exits_1(monkeypatch, capsys, fake_driver):
    def missing(driver, rid):
        raise KeyError(rid)

    monkeypatch.setattr("cruise.kg.runs.load_run", missing)
    with pytest.raises(SystemExit) as stop:
        compare.main(["x", "y"])
    assert stop.value.code == 1
    assert "Run absent du graphe : x" in capsys.readouterr().out


@pytest.mark.unit
def test_compare_list(monkeypatch, capsys, fake_driver):
    import pandas as pd

    monkeypatch.setattr(
        "cruise.kg.runs.list_runs", lambda driver: pd.DataFrame([], columns=RUN_LIST_COLUMNS)
    )
    compare.main(["--list"])
    out = capsys.readouterr().out
    assert all(c in out for c in RUN_LIST_COLUMNS)
