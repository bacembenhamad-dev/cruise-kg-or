import copy

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import pytest

from cruise.config import load_config
from cruise.experiments.__main__ import KG_EMPTY, main
from cruise.experiments.common import (
    ExperimentEnv,
    ExperimentResult,
    check_overrides,
    md_table,
    safe,
    write_result,
)
from cruise.models.dijkstra import NoRoute
from cruise.weather.snapshot import SnapshotError
from tests.experiment_fakes import FakeEnv

pytestmark = pytest.mark.unit


def _down_message(error: str) -> str:
    """What the real `get_driver` raises when Neo4j is down or refuses the password."""
    return (
        f"Neo4j injoignable sur bolt://neo4j:7687 ({error}) : lancez `make up` "
        "et vérifiez NEO4J_PASSWORD dans .env"
    )


class _Driver:
    def close(self):
        pass


def _patch_main(monkeypatch, *, down=None, seeded=True, runner=None):
    """`down`: None, or the error name the fake `get_driver` reports in its RuntimeError."""

    def get_driver():
        if down is not None:
            raise RuntimeError(_down_message(down))
        return _Driver()

    monkeypatch.setattr("cruise.kg.driver.get_driver", get_driver)
    monkeypatch.setattr("cruise.kg.queries.is_seeded", lambda driver, imo: seeded)
    if runner is not None:
        monkeypatch.setattr("cruise.experiments.runner", runner)
    monkeypatch.setattr(
        "cruise.experiments.common.ExperimentEnv",
        lambda cfg, driver: FakeEnv(cfg, {}, {}, driver),
    )


def test_md_table_formats_floats_and_header():
    df = pd.DataFrame({"Leg": ["MRS → BCN"], "Coût (€)": [1234.5678]})
    assert md_table(df).splitlines() == [
        "| Leg | Coût (€) |",
        "|---|---|",
        "| MRS → BCN | 1234.57 |",
    ]


def test_md_table_nan_is_a_dash():
    assert md_table(pd.DataFrame({"τ": [float("nan")]})).splitlines()[-1] == "| — |"


def test_write_result_writes_csv_html_json_and_md(tmp_path):
    res = ExperimentResult(
        "E9",
        "Essai",
        {"t": pd.DataFrame({"a": [1.0]})},
        {"f": go.Figure()},
        ("Hypothèse : aucune.",),
    )
    paths = write_result(res, tmp_path, elapsed_s=1.25)
    assert {p.name for p in paths} == {"e9_t.csv", "e9_f.html", "e9_f.json", "e9.md"}
    md = (tmp_path / "e9.md").read_text(encoding="utf-8")
    assert md.startswith("# E9 — Essai") and "Durée : 1.2 s" in md and "Hypothèse : aucune." in md


def test_write_result_notes_are_a_markdown_list(tmp_path):
    res = ExperimentResult("E9", "Essai", {}, notes=("Hypothèse : a.", "Conclusion : b."))
    write_result(res, tmp_path, elapsed_s=1.25)
    lines = (tmp_path / "e9.md").read_text(encoding="utf-8").splitlines()
    assert lines[2:6] == ["Durée : 1.2 s", "", "- Hypothèse : a.", "- Conclusion : b."]


def test_safe_catches_a_snapshot_error():
    def boom():
        raise SnapshotError("hors fenêtre")

    assert safe(boom) == (None, "hors fenêtre")


def test_write_result_twice_is_identical(tmp_path):
    res = ExperimentResult("E9", "Essai", {"t": pd.DataFrame({"a": [1.0, 2.0]})})
    write_result(res, tmp_path, 1.0)
    first = (tmp_path / "e9_t.csv").read_bytes()
    (tmp_path / "e9_old.csv").write_text("stale")
    write_result(res, tmp_path, 1.0)
    assert (tmp_path / "e9_t.csv").read_bytes() == first
    assert not (tmp_path / "e9_old.csv").exists()


def test_write_result_without_tables_writes_only_the_md(tmp_path):
    assert [p.name for p in write_result(ExperimentResult("E9", "x", {}), tmp_path, 0.0)] == [
        "e9.md"
    ]


def test_safe_turns_model_failures_into_messages():
    def boom():
        raise NoRoute("aucune route MRS → BCN")

    assert safe(boom) == (None, "aucune route MRS → BCN")
    assert safe(lambda: 3) == (3, "")


def test_safe_lets_other_errors_through():
    with pytest.raises(KeyError):
        safe(lambda: {}["x"])


def test_env_caches_contexts_and_plans(monkeypatch, calm_ctx, calm_plan):
    calls = []
    monkeypatch.setattr(
        "cruise.models.m2.m2_context", lambda argv, *a, **k: calls.append(argv) or calm_ctx
    )
    monkeypatch.setattr("cruise.models.m2.plan_with", lambda c, h: calls.append(h) or calm_plan)
    env = ExperimentEnv(load_config(), driver=None)
    assert env.plan("calm") is env.plan("calm", 5.0)
    assert calls == [["calm", "--h-max", "5.0"], 5.0]


def test_env_caches_a_failed_plan_as_its_exception(monkeypatch, calm_ctx):
    calls = []
    monkeypatch.setattr("cruise.models.m2.m2_context", lambda argv, *a, **k: calm_ctx)

    def fail(c, h):
        calls.append(h)
        raise NoRoute("leg 1")

    monkeypatch.setattr("cruise.models.m2.plan_with", fail)
    env = ExperimentEnv(load_config(), driver=None)
    for _ in range(2):
        with pytest.raises(NoRoute):
            env.plan("calm", 4.0)
    assert calls == [4.0]


def test_main_runs_only_the_named_experiments(monkeypatch, tmp_path, capsys):
    ran = []
    _patch_main(
        monkeypatch,
        seeded=True,
        runner=lambda name: lambda env: ran.append(name) or ExperimentResult(name, "x", {}),
    )
    assert main(["E3", "--out", str(tmp_path)]) == 0
    assert ran == ["E3"] and {p.name for p in tmp_path.iterdir()} == {"e3.md"}
    assert "E3 :" in capsys.readouterr().out


def test_main_unknown_name_exits_2(capsys):
    with pytest.raises(SystemExit) as e:
        main(["E9"])
    assert e.value.code == 2 and "E0" in capsys.readouterr().err


@pytest.mark.parametrize("error", ["ServiceUnavailable", "AuthError"])
def test_main_neo4j_down_exits_1(monkeypatch, capsys, error):
    ran = []
    _patch_main(monkeypatch, down=error, runner=lambda name: lambda env: ran.append(name))
    assert main([]) == 1
    out = capsys.readouterr()
    assert out.out.splitlines() == [_down_message(error)] and out.err == ""
    assert ran == []


def test_main_model_failure_is_one_line_and_the_batch_goes_on(monkeypatch, tmp_path, capsys):
    ran = []

    def runner(name):
        def run(env):
            ran.append(name)
            if name == "E2":
                raise NoRoute("aucune route MRS → BCN")
            return ExperimentResult(name, "x", {})

        return run

    _patch_main(monkeypatch, runner=runner)
    assert main(["E2", "E3", "--out", str(tmp_path)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert ran == ["E2", "E3"]
    assert lines[0] == "E2 : échec — aucune route MRS → BCN" and lines[1].startswith("E3 : ")
    assert {p.name for p in tmp_path.iterdir()} == {"e3.md"}


def test_main_empty_graph_exits_1(monkeypatch, capsys):
    _patch_main(monkeypatch, seeded=False)
    assert main([]) == 1 and capsys.readouterr().out.strip() == KG_EMPTY


def test_md_table_renders_list_cells():
    df = pd.DataFrame({"Ports": [["AJA", "GOA"], ("BCN",)]})
    assert md_table(df).splitlines()[2:] == ["| AJA, GOA |", "| BCN |"]


def test_write_result_html_is_offline_and_reproducible(tmp_path):
    res = ExperimentResult("E9", "Essai", {}, {"f": go.Figure()})
    write_result(res, tmp_path, 1.0)
    first = (tmp_path / "e9_f.html").read_bytes()
    assert b"<script src=" not in first and b"plotly.js v" in first
    write_result(res, tmp_path, 1.0)
    assert (tmp_path / "e9_f.html").read_bytes() == first


def test_main_leaves_other_experiments_files_alone(monkeypatch, tmp_path):
    for n in ("e2_x.csv", "e2.md", "e10_x.csv"):
        (tmp_path / n).write_text("keep")
    _patch_main(monkeypatch, runner=lambda name: lambda env: ExperimentResult(name, "x", {}))
    assert main(["E3", "--out", str(tmp_path)]) == 0
    assert {"e2_x.csv", "e2.md", "e10_x.csv", "e3.md"} == {p.name for p in tmp_path.iterdir()}


def test_write_result_writes_figure_json(tmp_path):
    fig = go.Figure(layout={"title": {"text": "Titre"}})
    res = ExperimentResult("E9", "t", {}, {"fig": fig}, ())
    paths = write_result(res, tmp_path, 0.1)
    assert pio.read_json(tmp_path / "e9_fig.json").layout.title.text == "Titre"
    assert "e9_fig.json" in {p.name for p in paths}


def test_check_overrides_rejects_unknown():
    check_overrides(["k_prop", "sfoc_t_per_mwh"])
    with pytest.raises(ValueError, match="nope") as e:
        check_overrides(["k_prop", "nope", "nada"])
    assert "nada" in str(e.value) and "k_prop" not in str(e.value)


def test_main_stops_before_batch_on_unknown_override(monkeypatch, capsys):
    ran = []
    _patch_main(
        monkeypatch,
        down="ServiceUnavailable",  # the driver must not even be opened
        runner=lambda name: lambda env: ran.append(name),
    )
    cfg = copy.deepcopy(load_config())
    cfg["experiments"]["perturbed"] = ["nope"]
    monkeypatch.setattr("cruise.experiments.__main__.load_config", lambda: cfg)
    assert main(["E0", "E6"]) == 2
    assert capsys.readouterr().out.splitlines() == [
        "E6 : paramètre inconnu dans experiments.perturbed : nope"
    ]
    assert ran == []
