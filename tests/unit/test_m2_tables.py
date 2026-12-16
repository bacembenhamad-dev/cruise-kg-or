import dataclasses
import math

import pytest

from cruise.models.m1 import _printable
from cruise.models.m2 import (
    CALL_COLUMNS,
    HOUR_COLUMNS,
    HOUR_LEGEND,
    LEG_COLUMNS,
    TOTAL_ROWS,
    hour_value_table,
    m2_calls_table,
    m2_header,
    m2_legs_table,
    m2_totals_table,
    m2_warnings,
    main,
    printed_tables,
    row_label,
)
from cruise.models.m2_lp import HourValue
from tests.synthetic import between_one_sided


@pytest.mark.unit
def test_m2_legs_table(calm_plan):
    df = m2_legs_table(calm_plan)
    assert list(df.columns) == LEG_COLUMNS and len(df) == 6
    assert df["Coût M2 (€)"].sum() == pytest.approx(calm_plan.optimised.leg_eur.sum())
    assert (df["Écart tangentes (%)"] >= -1e-9).all() and (df["Écart tangentes (%)"] < 1.0).all()


@pytest.mark.unit
def test_m2_legs_table_puts_each_route_with_its_own_columns(mistral_42_plan):
    """R9: published speed, fuel and cost are on the pass-1 route, M2's on the last-pass route.

    At 4.2 m on the Mistral rejeu leg 1's pass-1 route is longer than its last-pass route.
    """
    plan = mistral_42_plan
    df = m2_legs_table(plan)
    i = LEG_COLUMNS.index("nm publié")
    assert LEG_COLUMNS[i : i + 2] == ["nm publié", "nm M2"] and "nm" not in LEG_COLUMNS
    pub_nm = [leg.nm for leg in plan.published_problem.legs]
    m2_nm = [leg.nm for leg in plan.problem.legs]
    assert pub_nm[0] > m2_nm[0] + 1.0
    assert df["nm publié"].tolist() == pytest.approx(pub_nm)
    assert df["nm M2"].tolist() == pytest.approx(m2_nm)
    pub_sail = df["Arrivée publiée (h)"] - df["Départ publié (h)"]
    m2_sail = df["Arrivée M2 (h)"] - df["Départ M2 (h)"]
    assert df["Vitesse publiée (kn)"].tolist() == pytest.approx(
        (df["nm publié"] / pub_sail).tolist()
    )
    assert df["Vitesse M2 (kn)"].tolist() == pytest.approx((df["nm M2"] / m2_sail).tolist())
    shown = _printable(df)
    assert shown["nm publié"].tolist() == df["nm publié"].round(1).tolist()
    assert shown["nm M2"].tolist() == df["nm M2"].round(1).tolist()


@pytest.mark.unit
def test_m2_totals_table(calm_plan):
    df = m2_totals_table(calm_plan).set_index("Indicateur")
    assert list(df.index) == TOTAL_ROWS
    assert df.loc["Coût total (€)", "M2"] == pytest.approx(calm_plan.optimised.total_eur)
    assert df.loc["Heures à terre", "Publié"] == pytest.approx(49.0)
    row = df.loc["Carburant (t)"]
    assert row["Écart"] == pytest.approx(row["M2"] - row["Publié"])
    assert row["Écart (%)"] == pytest.approx(100 * row["Écart"] / row["Publié"])


@pytest.mark.unit
def test_m2_calls_table(calm_plan):
    df = m2_calls_table(calm_plan)
    assert list(df.columns) == CALL_COLUMNS and len(df) == 5
    assert list(df["Port"]) == ["BCN", "LGO", "PMO", "NAP", "LIV"]
    assert df.set_index("Port").loc["LGO", "Part ETS à quai"] == 0.0


@pytest.mark.unit
def test_hour_value_table(calm_plan):
    ports = [calm_plan.legs[0].a] + [leg.b for leg in calm_plan.legs]
    df = hour_value_table(calm_plan, ports)
    assert list(df.columns) == HOUR_COLUMNS
    labels = list(df["Contrainte"])
    assert labels[:5] == [row_label(f"stay_{i}", ports) for i in range(1, 6)]
    assert labels[5] == row_label("t_end", ports)
    assert not df.iloc[:6].isna().any().any()
    for _, r in df.iloc[6:].iterrows():
        assert math.isfinite(r["Diff. finie +δ (€/h)"])
        hv = HourValue(
            r["Contrainte"],
            r["Dual (€/h)"],
            r["Diff. finie +δ (€/h)"],
            r["Diff. finie −δ (€/h)"],
        )
        if math.isfinite(hv.minus_eur_per_h):
            assert between_one_sided(hv)


@pytest.mark.unit
def test_row_label_names_ports():
    ports = ["BCN", "LGO", "PMO"]
    assert "BCN" in row_label("stay_0", ports)
    assert "LGO" in row_label("stay_1", ports)
    assert "croisière" in row_label("t_end", ports)
    assert row_label("ashore", ports) == "Heure à terre en plus, contrainte ε (coût)"
    assert row_label("arr_hi_2", ports) == "Arrivée au plus tard à PMO (gain si relâchée d'1 h)"
    assert row_label("vmax_3", ports) == "Vitesse max, trajet 3 (gain si relâchée d'1 h)"
    assert row_label("dep_lo_1", ports).startswith("Départ au plus tôt de LGO")


@pytest.mark.unit
def test_m2_header_and_warnings(calm_plan, params):
    from cruise.config import load_config
    from cruise.data.fleet import load_ship
    from cruise.models.schedule import m2_settings

    settings = m2_settings(params, load_config(), load_ship())
    lines = m2_header(calm_plan, settings)
    assert not any(ln.startswith(("Scénario", "Limites", "Zones")) for ln in lines)
    assert any("160.80" in ln for ln in lines)
    assert any(ln.startswith("Point fixe M1 ↔ M2 :") for ln in lines)
    assert any(ln.startswith("Écart PL / coût exact : ") for ln in lines)
    bad = dataclasses.replace(calm_plan, converged=False)
    assert m2_warnings(bad, 5.0, 45.0)[0].startswith("Point fixe M1 ↔ M2 non convergé")


@pytest.mark.unit
def test_header_names_the_tangent_refinement(calm_plan, params):
    from cruise.config import load_config
    from cruise.data.fleet import load_ship
    from cruise.models.schedule import m2_settings

    settings = m2_settings(params, load_config(), load_ship())
    assert calm_plan.problem.refine and calm_plan.schedule.solves > 1

    def lines(plan):
        return m2_header(plan, settings)

    refined = (
        f"12 tangentes + raffinement au point optimal ({calm_plan.schedule.solves} résolutions)"
    )
    assert any(refined in ln for ln in lines(calm_plan))
    assert "Écart PL / coût exact : 0.00%" in lines(calm_plan)
    plain = dataclasses.replace(
        calm_plan, problem=dataclasses.replace(calm_plan.problem, refine=False)
    )
    assert any("; 12 tangentes ; hôtel 12 MW" in ln for ln in lines(plain))
    assert not any("raffinement" in ln for ln in lines(plain))


@pytest.mark.unit
def test_header_lp_gap_is_signed_and_nonnegative(calm_plan, params):
    from cruise.config import load_config
    from cruise.data.fleet import load_ship
    from cruise.models.schedule import m2_settings

    settings = m2_settings(params, load_config(), load_ship())

    def gap_line(plan):
        lines = m2_header(plan, settings)
        return next(ln for ln in lines if ln.startswith("Écart PL / coût exact : "))

    exact = calm_plan.optimised.total_eur
    gap = (exact - calm_plan.schedule.objective_eur) / exact
    assert gap >= -1e-9
    assert gap_line(calm_plan) == f"Écart PL / coût exact : {gap:.2%}"
    # an LP above the exact cost must show a negative gap, never be hidden by abs()
    high = dataclasses.replace(
        calm_plan,
        schedule=dataclasses.replace(calm_plan.schedule, objective_eur=exact * 1.05),
    )
    assert gap_line(high) == "Écart PL / coût exact : -5.00%"
    tiny = dataclasses.replace(
        calm_plan,
        schedule=dataclasses.replace(calm_plan.schedule, objective_eur=exact * (1 + 1e-7)),
    )
    assert gap_line(tiny) == "Écart PL / coût exact : 0.00%"


@pytest.mark.unit
def test_hour_table_prints_its_legend_and_no_negative_zero(calm_plan):
    ports = [calm_plan.legs[0].a] + [leg.b for leg in calm_plan.legs]
    tables = {
        "legs": m2_legs_table(calm_plan),
        "calls": m2_calls_table(calm_plan),
        "totals": m2_totals_table(calm_plan),
        "duals": hour_value_table(calm_plan, ports),
    }
    text = printed_tables(tables)
    assert text == [_printable(df).to_string(index=False) for df in tables.values()] + [HOUR_LEGEND]
    assert "\n" not in HOUR_LEGEND
    for part in ("escale", "T_end", "relâchée", "resserrée", "NaN"):
        assert part in HOUR_LEGEND
    assert not any("-0.00" in block for block in text)


def _main_until_plan(monkeypatch, exc):
    """Run m2.main on the Mistral rejeu with the knowledge graph and plan_cruise faked, the
    latter raising `exc`; return the SystemExit."""
    import pandas as pd

    from tests.constants import BERTH_2026, ETS_2026, KG_RULES, LEGS

    class _Driver:
        def close(self):
            pass

    ets = pd.DataFrame(
        [(k, a, b, ETS_2026[k]) for k, (a, b) in enumerate(LEGS, start=1)],
        columns=["seq", "dep", "arr", "ets_factor"],
    )

    def boom(*args, **kwargs):
        raise exc

    monkeypatch.setattr("cruise.kg.driver.get_driver", _Driver)
    monkeypatch.setattr("cruise.kg.queries.leg_ets_factors", lambda *a: ets)
    monkeypatch.setattr("cruise.kg.queries.routing_rules", lambda *a: KG_RULES)
    monkeypatch.setattr("cruise.kg.queries.berth_rules", lambda *a: BERTH_2026)
    monkeypatch.setattr("cruise.models.schedule.plan_cruise", boom)
    with pytest.raises(SystemExit) as stop:
        main(["mistral_2025_03", "--h-max", "3.5"])
    return stop.value


@pytest.mark.unit
@pytest.mark.parametrize(
    "kind, lead",
    [
        ("no_route", "Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : passe 1 : "),
        ("infeasible", "M2 : aucun horaire ne respecte les fenêtres : passe 1 : "),
    ],
)
def test_main_prints_the_run_header_before_an_exit(monkeypatch, capsys, kind, lead):
    from cruise.models.dijkstra import NoRoute
    from cruise.models.m2_lp import ScheduleInfeasible

    exc = NoRoute("passe 1 : x") if kind == "no_route" else ScheduleInfeasible("passe 1 : x")
    assert _main_until_plan(monkeypatch, exc).code == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Scénario mistral_2025_03 : ")
    assert lines[1].startswith("Limites : Hs ≤ 3.5 m")
    assert lines[-1] == lead + "x"


@pytest.mark.unit
def test_m2_main_rejects_map_hour():
    with pytest.raises(SystemExit) as exc:
        main(["calm", "--map-hour", "9"])
    assert exc.value.code == 2


def _main_with_plan(monkeypatch, plan, argv, save_run=None):
    """Run m2.main with the knowledge graph faked and plan_cruise returning `plan`; return the
    list of (record, imo) given to a faked save_run (or to `save_run` when given). CSVs are
    not written."""
    import pandas as pd

    from tests.constants import BERTH_2026, ETS_2026, KG_RULES, LEGS

    class _Driver:
        def close(self):
            pass

    ets = pd.DataFrame(
        [(k, a, b, ETS_2026[k]) for k, (a, b) in enumerate(LEGS, start=1)],
        columns=["seq", "dep", "arr", "ets_factor"],
    )
    saved = []
    monkeypatch.setattr("cruise.kg.driver.get_driver", _Driver)
    monkeypatch.setattr("cruise.kg.queries.leg_ets_factors", lambda *a: ets)
    monkeypatch.setattr("cruise.kg.queries.routing_rules", lambda *a: KG_RULES)
    monkeypatch.setattr("cruise.kg.queries.berth_rules", lambda *a: BERTH_2026)
    monkeypatch.setattr("cruise.models.schedule.plan_cruise", lambda *a, **k: plan)
    monkeypatch.setattr(
        "cruise.kg.runs.save_run",
        save_run or (lambda driver, rec, imo, zones: saved.append((rec, imo))),
    )
    monkeypatch.setattr(pd.DataFrame, "to_csv", lambda *a, **k: None)
    main(argv)
    return saved


@pytest.mark.unit
def test_main_save_writes_the_run(monkeypatch, capsys, calm_plan):
    saved = _main_with_plan(monkeypatch, calm_plan, ["calm", "--save"])
    rid = "MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm"
    assert len(saved) == 1
    rec, imo = saved[0]
    assert rec.run_id == rid and rec.kind == "optimised"
    assert rec.scenario_id == "calm" and isinstance(imo, int)
    assert f"Run enregistré dans le graphe : {rid}" in capsys.readouterr().out


@pytest.mark.unit
def test_main_without_save_writes_nothing(monkeypatch, capsys, calm_plan):
    assert _main_with_plan(monkeypatch, calm_plan, ["calm"]) == []
    assert "Run enregistré" not in capsys.readouterr().out


@pytest.mark.unit
def test_main_save_refused_exits_1(monkeypatch, capsys, calm_plan):
    msg = "scénario calm ou navire absent du graphe : lancer make seed"

    def refuse(driver, rec, imo, zones):
        raise ValueError(msg)

    with pytest.raises(SystemExit) as stop:
        _main_with_plan(monkeypatch, calm_plan, ["calm", "--save"], save_run=refuse)
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert out.splitlines()[-1] == msg and "Run enregistré" not in out


@pytest.mark.unit
def test_main_save_gives_the_graph_the_weather_zones_too(monkeypatch, calm_plan):
    got = []
    _main_with_plan(
        monkeypatch,
        calm_plan,
        ["calm", "--save"],
        save_run=lambda driver, rec, imo, zones: got.append(zones),
    )
    kinds = {z.kind for z in got[0].values()}
    assert kinds == {"RegulatoryZone", "WeatherZone"} and "LION" in got[0]
