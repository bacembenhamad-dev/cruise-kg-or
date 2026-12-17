import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from cruise.models.recover import OPTION_COLUMNS, main
from cruise.models.recovery import FEASIBLE, INFEASIBLE, Situation
from cruise.models.recovery import OptionResult as R
from tests.kg_fakes import fake_kg

pytestmark = pytest.mark.unit

_NAN = math.nan


def _dag():
    return SimpleNamespace(dep_h=np.arange(6) * 10.0, arr_h=np.arange(6) * 10.0 + 5.0)


def _routes():
    return tuple(SimpleNamespace(nm=100.0) for _ in range(6))


def _result(option, status, total=_NAN, flags=()):
    ok = status == FEASIBLE
    return R(
        option,
        status,
        None if ok else "raison",
        flags,
        total,
        1.0 if ok else _NAN,
        2.0 if ok else _NAN,
        3.0 if ok else _NAN,
        300.0 if ok else _NAN,
        4.0 if ok else _NAN,
        2.5 if ok else _NAN,
        5.0 if ok else _NAN,
        0.0 if ok else _NAN,
        0,
        _dag() if ok else None,
        _routes() if ok else (),
    )


def _setup(monkeypatch, tmp_path, feasible=None, storms=()):
    """`feasible` maps a model_edit to the total_eur of its feasible options."""
    fake_kg(monkeypatch)
    feasible = {} if feasible is None else feasible
    monkeypatch.setattr("cruise.models.recover.OUT_DIR", tmp_path)
    monkeypatch.setattr("cruise.models.recover.storm_situations", lambda *a: list(storms))

    def evaluate(option, *a, **k):
        if option.model_edit in feasible:
            return _result(option, FEASIBLE, feasible[option.model_edit])
        return _result(option, INFEASIBLE)

    monkeypatch.setattr("cruise.models.recover.evaluate_option", evaluate)


def test_closed_port_prints_options_and_choice(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path, {"skip_call": 100.0, "substitute_call": 150.0})
    main(["calm", "--closed", "BCN"])
    out = capsys.readouterr().out
    assert "Situations détectées" in out and "PORT_CLOSED" in out
    assert "Choix lexicographique" in out and "Substituer BCN par PMI" in out
    df = pd.read_csv(tmp_path / "recover_calm_PORT_CLOSED_BCN_options.csv")
    assert list(df.columns) == OPTION_COLUMNS
    assert df["Choix"].fillna("").tolist().count("✓") == 1
    sched = pd.read_csv(tmp_path / "recover_calm_PORT_CLOSED_BCN_schedule.csv")
    assert list(sched.columns) == [
        "Escale",
        "Port",
        "Arrivée (h)",
        "Départ (h)",
        "Vitesse leg (kn)",
    ]


def test_no_situation_exits_cleanly(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm"])
    assert "Aucune situation à traiter" in capsys.readouterr().out
    assert not list(tmp_path.glob("recover_*"))


def test_all_options_infeasible(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--closed", "BCN"])
    assert "Aucune option faisable" in capsys.readouterr().out
    assert (tmp_path / "recover_calm_PORT_CLOSED_BCN_options.csv").exists()
    assert not (tmp_path / "recover_calm_PORT_CLOSED_BCN_schedule.csv").exists()


def test_closing_the_home_port_is_refused(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as e:
        main(["calm", "--closed", "MRS"])
    assert e.value.code == 2 and "ne peut pas être fermé" in capsys.readouterr().out


def test_unknown_closed_port_is_refused(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as e:
        main(["calm", "--closed", "XXX"])
    assert e.value.code == 2 and "Port inconnu : XXX" in capsys.readouterr().out


def test_draft_conflict_is_listed_but_not_solved_by_default(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path, {"keep": 100.0})
    main(["calm", "--closed", "BCN"])
    out = capsys.readouterr().out
    assert "DRAFT_CONFLICT" in out and not list(tmp_path.glob("*DRAFT_CONFLICT*"))
    main(["calm", "--situation", "DRAFT_CONFLICT"])
    assert list(tmp_path.glob("recover_calm_DRAFT_CONFLICT_LGO_options.csv"))


def test_storm_situation_is_solved(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path, {"keep": 100.0}, storms=[Situation("STORM_LEG", 1, "x")])
    main(["calm"])
    assert (tmp_path / "recover_calm_STORM_LEG_BCN_options.csv").exists()


def test_snapshot_error_exits_1(monkeypatch, capsys, tmp_path):
    from cruise.weather.snapshot import SnapshotError

    _setup(monkeypatch, tmp_path)

    def boom(*a):
        raise SnapshotError("hors fenêtre")

    monkeypatch.setattr("cruise.models.recover.storm_situations", boom)
    with pytest.raises(SystemExit) as e:
        main(["calm"])
    assert e.value.code == 1 and "Météo hors de la fenêtre du scénario" in capsys.readouterr().out


def test_other_closed_ports_stay_closed_and_the_note_says_so(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--closed", "BCN", "NAP"])
    out = capsys.readouterr().out
    note = (
        "Les autres ports fermés restent fermés dans chaque option "
        "(situations combinées non traitées) : "
    )
    assert out.count(note + "NAP") == 1 and out.count(note + "BCN") == 1


def test_a_single_closure_has_no_note(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--closed", "BCN"])
    assert "Les autres ports fermés" not in capsys.readouterr().out


def test_repeated_closed_flags_keep_every_port(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--closed", "BCN", "--closed", "NAP", "--closed", "BCN"])
    assert (tmp_path / "recover_calm_PORT_CLOSED_BCN_options.csv").exists()
    assert (tmp_path / "recover_calm_PORT_CLOSED_NAP_options.csv").exists()


def test_nothing_to_solve_with_storms_checked(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--situation", "STORM_LEG", "PORT_CLOSED"])
    out = capsys.readouterr().out
    assert "Aucune situation à traiter : le plan publié reste faisable sous ces hypothèses." in out


def test_nothing_to_solve_without_storms_does_not_overclaim(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--situation", "PORT_CLOSED"])
    out = capsys.readouterr().out
    assert "Aucune des situations demandées n'est détectée." in out
    assert "reste faisable" not in out


def test_a_closed_port_off_the_itinerary_is_reported(monkeypatch, capsys, tmp_path):
    _setup(monkeypatch, tmp_path)
    main(["calm", "--closed", "PMI"])
    assert (
        "PMI n'est pas une escale intermédiaire du plan : fermeture sans effet sur l'itinéraire "
        "(le port reste exclu des substitutions)."
    ) in capsys.readouterr().out
