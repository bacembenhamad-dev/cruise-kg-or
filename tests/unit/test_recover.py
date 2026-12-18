import pandas as pd
import pytest

from cruise.models.m2 import m2_context
from cruise.models.recover import OPTION_COLUMNS, main, recover_run, situation_table
from cruise.models.recovery import FEASIBLE, INFEASIBLE, Situation
from cruise.weather.snapshot import SnapshotError
from tests.kg_fakes import fake_kg
from tests.recovery_fakes import fake_result

pytestmark = pytest.mark.unit


def _setup(monkeypatch, tmp_path, feasible=None, storms=()):
    """`feasible` maps a model_edit to the total_eur of its feasible options."""
    fake_kg(monkeypatch)
    feasible = {} if feasible is None else feasible
    monkeypatch.setattr("cruise.models.recover.OUT_DIR", tmp_path)
    monkeypatch.setattr("cruise.models.recover.storm_situations", lambda *a: list(storms))

    def evaluate(option, *a, **k):
        if option.model_edit in feasible:
            return fake_result(option, FEASIBLE, feasible[option.model_edit])
        return fake_result(option, INFEASIBLE)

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


def _ctx():
    return m2_context(["calm"], "t", "t")


def test_recover_run_solves_the_requested_closure(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, feasible={"skip_call": 500.0, "substitute_call": 400.0})
    from cruise.kg.driver import get_driver

    run = recover_run(_ctx(), get_driver(), closed=["BCN"], situations=["PORT_CLOSED"])
    assert [s.rule_id for s in run.found] == ["PORT_CLOSED", "DRAFT_CONFLICT"]
    assert [s.situation.rule_id for s in run.solved] == ["PORT_CLOSED"]
    solved = run.solved[0]
    assert solved.port == "BCN" and solved.others_closed == []
    assert {"skip_call", "substitute_call"} <= {r.option.model_edit for r in solved.results}
    assert solved.chosen.option.model_edit == "substitute_call"
    assert situation_table(run, ["PORT_CLOSED"])["Traitée"].tolist() == ["oui", "non"]


def test_recover_run_notes_the_other_closed_ports(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    from cruise.kg.driver import get_driver

    run = recover_run(_ctx(), get_driver(), closed=["BCN", "NAP"], situations=["PORT_CLOSED"])
    assert [s.others_closed for s in run.solved] == [["NAP"], ["BCN"]]


def test_recover_run_lets_snapshot_errors_through(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)

    def boom(*a):
        raise SnapshotError("hour 200 outside the snapshot window")

    monkeypatch.setattr("cruise.models.recover.storm_situations", boom)
    from cruise.kg.driver import get_driver

    with pytest.raises(SnapshotError):
        recover_run(_ctx(), get_driver(), closed=[], situations=["STORM_LEG"])


def _no_q1(monkeypatch):
    def fail(*a, **k):
        pytest.fail("Q1 called")

    monkeypatch.setattr("cruise.kg.queries.compatible_ports", fail)


def test_recover_run_uses_the_given_compat(monkeypatch, tmp_path):
    from cruise.kg.driver import get_driver
    from cruise.models import recover
    from tests.constants import COMPAT_2026

    _setup(monkeypatch, tmp_path)
    compat = COMPAT_2026.copy()
    seen, evaluated = [], []
    _no_q1(monkeypatch)
    monkeypatch.setattr(
        recover, "substitute_candidates", lambda frame, *a, **k: seen.append(frame) or ["PMI"]
    )

    def evaluate(option, env, rules, frame, closed):
        evaluated.append(frame)
        return fake_result(option, INFEASIBLE)

    monkeypatch.setattr(recover, "evaluate_option", evaluate)
    recover_run(_ctx(), get_driver(), closed=["BCN"], situations=["PORT_CLOSED"], compat=compat)
    assert seen and all(f is compat for f in seen)
    assert evaluated and all(f is compat for f in evaluated)


def test_recover_run_detects_conflicts_from_the_given_compat(monkeypatch, tmp_path):
    from cruise.kg.driver import get_driver
    from tests.constants import COMPAT_2026

    _setup(monkeypatch, tmp_path)
    _no_q1(monkeypatch)
    clean = COMPAT_2026.assign(conflict=False)
    run = recover_run(
        _ctx(), get_driver(), closed=["BCN"], situations=["PORT_CLOSED"], compat=clean
    )
    assert [s.rule_id for s in run.found] == ["PORT_CLOSED"]
    run = recover_run(
        _ctx(), get_driver(), closed=["BCN"], situations=["PORT_CLOSED"], compat=COMPAT_2026
    )
    assert [s.rule_id for s in run.found] == ["PORT_CLOSED", "DRAFT_CONFLICT"]
