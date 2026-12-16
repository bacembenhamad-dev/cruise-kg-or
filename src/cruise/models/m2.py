"""M2 tables, header and warnings (French): published schedule vs the M2-PL schedule.

Tables keep full precision; round for printing with `m1._printable`.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from cruise.models.m1 import _printable, leg_warnings
from cruise.models.m2_lp import HourValue, active_duals, value_of_hour
from cruise.models.schedule import CruisePlan, M2Settings

if TYPE_CHECKING:
    from cruise.data.distances import DistanceMatrix
    from cruise.data.fleet import PortCall
    from cruise.data.seed_files import Param
    from cruise.data.zones import Zone
    from cruise.models.arc_cost import CostModel
    from cruise.models.economics import CallEconomics
    from cruise.models.legs import LegSpec
    from cruise.models.m2_lp import Schedule, ScheduleCost, ScheduleProblem
    from cruise.models.routing import LegRoute, LegRouter, RoutingContext
    from cruise.models.runs import RunRecord
    from cruise.weather.sampling import GraphWeather
    from cruise.weather.snapshot import WeatherSnapshot

LEG_COLUMNS = [
    "Leg",
    "De",
    "À",
    "nm publié",
    "nm M2",
    "Départ publié (h)",
    "Départ M2 (h)",
    "Arrivée publiée (h)",
    "Arrivée M2 (h)",
    "Vitesse publiée (kn)",
    "Vitesse M2 (kn)",
    "Part ETS",
    "Carburant publié (t)",
    "Carburant M2 (t)",
    "Coût publié (€)",
    "Coût M2 (€)",
    "Écart tangentes (%)",
]
CALL_COLUMNS = [
    "N°",
    "Port",
    "Arrivée publiée (h)",
    "Arrivée M2 (h)",
    "Départ publié (h)",
    "Départ M2 (h)",
    "Durée publiée (h)",
    "Durée M2 (h)",
    "Part ETS à quai",
    "Boucle ouverte interdite",
    "Carburant à quai M2 (t)",
    "Coût à quai M2 (€)",
]
TOTAL_COLUMNS = ["Indicateur", "Publié", "M2", "Écart", "Écart (%)"]
TOTAL_ROWS = [
    "Carburant (t)",
    "CO₂ (t)",
    "Coût carburant (€)",
    "Coût ETS (€)",
    "Coût total (€)",
    "Heures à terre",
]
HOUR_COLUMNS = ["Contrainte", "Dual (€/h)", "Diff. finie +δ (€/h)", "Diff. finie −δ (€/h)"]
HOUR_LEGEND = (
    "Légende : +δ / −δ = escale : durée minimale + δ / − δ ; croisière : T_end + δ / − δ ; "
    "fenêtres et vitesses : borne relâchée / resserrée de δ = 0.001 h ; "
    "NaN : la résolution resserrée est infaisable"
)

_RELAXED = "(gain si relâchée d'1 h)"
_WINDOW_LABELS = {
    "arr_hi": "Arrivée au plus tard à",
    "arr_lo": "Arrivée au plus tôt à",
    "dep_hi": "Départ au plus tard de",
    "dep_lo": "Départ au plus tôt de",
}


def row_label(name: str, ports: list[str]) -> str:
    """French label of an LP row; `ports` are the call port ids 0..m.

    Raises:
        ValueError: for a row name outside the stay, cruise-hour, window and speed families.
    """
    if name == "t_end":
        return "Heure de croisière en plus (gain)"
    if name == "ashore":
        return "Heure à terre en plus, contrainte ε (coût)"
    family, _, idx = name.rpartition("_")
    if not idx.isdigit():
        raise ValueError(f"unknown row {name!r}")
    i = int(idx)
    if family == "stay":
        return f"Heure d'escale obligatoire en plus à {ports[i]} (coût)"
    if family in _WINDOW_LABELS:
        return f"{_WINDOW_LABELS[family]} {ports[i]} {_RELAXED}"
    if family in ("vmax", "vmin"):
        return f"Vitesse {family[1:]}, trajet {i} {_RELAXED}"
    raise ValueError(f"unknown row {name!r}")


def m2_legs_table(plan: CruisePlan) -> pd.DataFrame:
    """One row per leg: published vs M2 hours, speed, fuel (propulsion + hotel at sea) and cost.

    The published columns are on the pass-1 route ("nm publié"), the M2 columns on the last-pass
    route ("nm M2"); the route can change between passes.

    "Écart tangentes (%)" = 100 (exact - y) / exact on the propulsion fuel.
    """
    pub, opt, sch = plan.published, plan.optimised, plan.schedule
    exact = opt.prop_fuel_t
    rows = []
    legs = zip(plan.problem.legs, plan.published_problem.legs, strict=True)
    for k, (leg, pub_leg) in enumerate(legs):
        rows.append(
            [
                leg.seq,
                leg.a,
                leg.b,
                pub_leg.nm,
                leg.nm,
                plan.pub_dep_h[k],
                sch.dep_h[k],
                plan.pub_arr_h[k],
                sch.arr_h[k],
                pub.v_kn[k],
                opt.v_kn[k],
                leg.ets_factor,
                pub.prop_fuel_t[k] + pub.hotel_sea_fuel_t[k],
                opt.prop_fuel_t[k] + opt.hotel_sea_fuel_t[k],
                pub.leg_eur[k],
                opt.leg_eur[k],
                100.0 * (exact[k] - sch.fuel_lp_t[k]) / exact[k],
            ]
        )
    return pd.DataFrame(rows, columns=LEG_COLUMNS)


def m2_calls_table(plan: CruisePlan) -> pd.DataFrame:
    """One row per call with a stay (calls 1..m-1): published vs M2 hours and berth burn."""
    opt, sch = plan.optimised, plan.schedule
    rows = []
    for i, stay in enumerate(plan.problem.stays, start=1):
        pa, pd_ = plan.pub_arr_h[i - 1], plan.pub_dep_h[i]
        ma, md = sch.arr_h[i - 1], sch.dep_h[i]
        rows.append(
            [
                i,
                stay.port_id,
                pa,
                ma,
                pd_,
                md,
                pd_ - pa,
                md - ma,
                stay.ets_factor,
                stay.open_loop_banned,
                opt.berth_fuel_t[i - 1],
                opt.stay_eur[i - 1],
            ]
        )
    return pd.DataFrame(rows, columns=CALL_COLUMNS)


def m2_totals_table(plan: CruisePlan) -> pd.DataFrame:
    """Published vs M2 cruise totals, with the difference M2 - published and its percentage."""
    pub, opt = plan.published, plan.optimised
    keys = ["fuel_t", "co2_t", "fuel_eur", "ets_eur", "total_eur", "ashore_h"]
    rows = []
    for label, key in zip(TOTAL_ROWS, keys, strict=True):
        p, m = float(getattr(pub, key)), float(getattr(opt, key))
        rows.append([label, p, m, m - p, 100.0 * (m - p) / p if p else np.nan])
    return pd.DataFrame(rows, columns=TOTAL_COLUMNS)


def hour_value_table(
    plan: CruisePlan, ports: list[str], values: list[HourValue] | None = None
) -> pd.DataFrame:
    """Value of an hour: the stays and the cruise end, then every binding window or speed row.

    Differences are `HourValue.plus_eur_per_h` and `minus_eur_per_h` unchanged (NaN where the
    re-solve is infeasible); each row's sense is documented on `HourValue`. `values` defaults to
    `value_of_hour + active_duals`; pass them when the caller already computed them.
    """
    if values is None:
        values = value_of_hour(plan.problem, plan.schedule) + active_duals(
            plan.problem, plan.schedule
        )
    rows = [
        [row_label(v.row, ports), v.dual_eur_per_h, v.plus_eur_per_h, v.minus_eur_per_h]
        for v in values
    ]
    return pd.DataFrame(rows, columns=HOUR_COLUMNS)


def printed_tables(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Each table as printed (rounded by `m1._printable`), with `HOUR_LEGEND` right after the
    value-of-hour table (key "duals")."""
    blocks = []
    for name, df in tables.items():
        blocks.append(_printable(df).to_string(index=False))
        if name == "duals":
            blocks.append(HOUR_LEGEND)
    return blocks


def m2_header(plan: CruisePlan, settings: M2Settings) -> list[str]:
    """M2 header lines, printed after the M1 run header (`m1.run_header`): the M2 assumptions,
    the fixed-point outcome and the LP gap."""
    prob = plan.problem
    lines = [
        f"Fenêtres : horaires publiés ± {settings.window_tol_h:g} h ; "
        "escale minimale = durée publiée (supposé)"
    ]
    if plan.legs[-1].arr_h is None:
        lines.append(
            f"Arrivée finale à {prob.legs[-1].b} non publiée : T_end = {prob.t_end_h:.2f} h "
            "(vitesse moyenne des autres trajets, supposé)"
        )
    shore = ", ".join(settings.shore_power_ports) or "aucun"
    tangents = f"{settings.tangents} tangentes"
    if prob.refine:
        tangents += f" + raffinement au point optimal ({plan.schedule.solves} résolutions)"
    lines.append(
        f"Vitesses {settings.v_min_kn:g}–{settings.v_max_kn:g} kn ; {tangents} ; "
        f"hôtel {settings.p_hotel_mw:g} MW ; courant de quai : {shore}"
    )
    state = "convergé" if plan.converged else "non convergé"
    lines.append(
        f"Point fixe M1 ↔ M2 : {plan.passes} passe(s), {state} (écart max {plan.max_shift_h:.2f} h)"
    )
    exact = plan.optimised.total_eur
    gap = (exact - plan.schedule.objective_eur) / exact  # tangents under-estimate: >= 0
    gap_text = f"{gap:.2%}"
    if gap_text == "-0.00%":  # a gap of a few 1e-8 below zero is HiGHS's tolerance, not a sign
        gap_text = "0.00%"
    lines.append(f"Écart PL / coût exact : {gap_text}")
    return lines


def m2_warnings(plan: CruisePlan, h_max_m: float, w_max_kn: float) -> list[str]:
    """Fixed-point non-convergence warning, then the M1 leg warnings of the last pass."""
    lines = []
    if not plan.converged:
        lines.append(
            f"Point fixe M1 ↔ M2 non convergé après {plan.passes} passes "
            f"(écart max {plan.max_shift_h:.2f} h) : routes et horaires peuvent différer"
        )
    return lines + leg_warnings(plan.legs, plan.routes, h_max_m, w_max_kn)


@dataclass(frozen=True, eq=False)
class M2Context:
    """Everything the M2 CLIs share: parsed arguments, config, the plan inputs and the zones.

    `kg_zones` adds the weather zones and is only for `save_runs`: routing stays on `zones`.
    """

    args: argparse.Namespace
    cfg: dict
    params: dict[str, Param]
    snap: WeatherSnapshot
    h_max_m: float
    w_max_kn: float
    egcs_default: str
    calls: list[PortCall]
    legs: list[LegSpec]
    dm: DistanceMatrix
    ets: dict[int, float]
    stays: list[CallEconomics]
    settings: M2Settings
    router: LegRouter
    gw: GraphWeather
    cm: CostModel
    zones: dict[str, Zone]
    kg_zones: dict[str, Zone]
    ctx: RoutingContext
    ports: list[str]


def m2_context(
    argv: list[str] | None,
    prog: str,
    description: str,
    add_args: Callable[[argparse.ArgumentParser], None] | None = None,
) -> M2Context:
    """Parse the M2 command line and load everything a plan needs (config, seed, graph, KG rules,
    weather). `add_args` may add CLI-specific arguments to the parser before parsing."""
    from pathlib import Path

    from cruise.config import load_config
    from cruise.data.distances import load_distance_matrix
    from cruise.data.fleet import load_itinerary, load_ship
    from cruise.data.sea_graph import load_sea_graph
    from cruise.data.seed_files import load_parameters
    from cruise.data.zones import load_land, regulatory_zones, weather_zones
    from cruise.kg.driver import get_driver
    from cruise.kg.queries import berth_rules, leg_ets_factors, routing_rules
    from cruise.models.arc_cost import cost_model
    from cruise.models.economics import call_economics
    from cruise.models.legs import ets_by_leg, itinerary_legs
    from cruise.models.m1 import _parser
    from cruise.models.routing import LegRouter, routing_context
    from cruise.models.schedule import m2_settings
    from cruise.weather.sampling import graph_weather
    from cruise.weather.snapshot import load_scenarios

    cfg = load_config()
    params = load_parameters()
    snaps = load_scenarios()
    egcs_default = cfg["routing"]["egcs_mode"]
    parser = _parser(sorted(snaps), params["h_safe_m"].value, egcs_default, map_hour=False)
    parser.prog = prog
    parser.description = description
    if add_args is not None:
        add_args(parser)
    args = parser.parse_args(argv)
    h_max = params["h_safe_m"].value if args.h_max is None else args.h_max
    w_max = params["w_safe_kn"].value

    graph = load_sea_graph()
    calls = load_itinerary()
    dm = load_distance_matrix()
    land = load_land()
    zones = regulatory_zones(Path("seed"), land, tuple(cfg["sea_graph"]["bbox"]))
    legs = itinerary_legs(calls, dm)
    settings = m2_settings(params, cfg, load_ship())
    driver = get_driver()
    try:
        ets_df = leg_ets_factors(driver, cfg["itinerary"]["id"], cfg["itinerary"]["year"])
        rules = routing_rules(driver, cfg["ship"]["imo"])
        berths = berth_rules(driver, cfg["itinerary"]["id"], cfg["itinerary"]["year"])
    finally:
        driver.close()
    ctx = routing_context(rules, zones)
    cm = cost_model(params, args.egcs)
    snap = snaps[args.scenario]
    return M2Context(
        args=args,
        cfg=cfg,
        params=params,
        snap=snap,
        h_max_m=h_max,
        w_max_kn=w_max,
        egcs_default=egcs_default,
        calls=calls,
        legs=legs,
        dm=dm,
        ets=ets_by_leg(ets_df, legs),
        stays=call_economics(cm, berths, calls, settings.p_hotel_mw, settings.shore_power_ports),
        settings=settings,
        router=LegRouter(graph, ctx),
        gw=graph_weather(graph, snap, cfg["routing"]["weather_max_nm"]),
        cm=cm,
        zones=zones,
        kg_zones={**zones, **weather_zones(Path("seed"), land)},
        ctx=ctx,
        ports=[c.port_id for c in calls],
    )


def plan_with(c: M2Context, h_max_m: float) -> CruisePlan:
    """The M1 <-> M2 fixed point of the context at the Hs limit `h_max_m`.

    Raises:
        NoRoute: when M1 finds no route for a leg.
        ScheduleInfeasible: when no schedule respects the windows.
    """
    from cruise.models.schedule import plan_cruise

    return plan_cruise(
        c.router,
        c.gw,
        c.cm,
        c.legs,
        c.dm,
        c.ets,
        c.stays,
        c.settings,
        h_max_m=h_max_m,
        w_max_kn=c.w_max_kn,
        m1_passes=c.cfg["routing"]["max_passes"],
    )


def plan_or_exit(c: M2Context, h_max_m: float) -> CruisePlan:
    """`plan_with`, but a French message and exit status 1 on `NoRoute` or `ScheduleInfeasible`
    (neither is a proof that the cruise is infeasible)."""
    import sys

    from cruise.models.dijkstra import NoRoute
    from cruise.models.m2_lp import ScheduleInfeasible

    try:
        return plan_with(c, h_max_m)
    except NoRoute as exc:
        print(f"Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : {exc}")
        sys.exit(1)
    except ScheduleInfeasible as exc:
        print(f"M2 : aucun horaire ne respecte les fenêtres : {exc}")
        sys.exit(1)


def _add_save(parser: argparse.ArgumentParser) -> None:
    """The `--save` flag of the M2 CLI."""
    parser.add_argument(
        "--save", action="store_true", help="enregistrer le run dans le graphe de connaissances"
    )


def main(argv: list[str] | None = None) -> None:
    """Print the M1 run header, plan the cruise on a scenario (M1 <-> M2 fixed point), then print
    the M2 header, the four tables (the legend under the value of an hour) and the warnings, and
    write outputs/<stem>_{legs,calls,totals,duals}.csv. With `--save`, also store the run in the
    knowledge graph.

    Exits with status 1 when M1 finds no route for a leg or when no schedule respects the
    windows (neither is a proof that the cruise is infeasible), or when the graph refuses the
    run (`save_runs`).
    """
    from pathlib import Path

    from cruise.models.m1 import output_stem, run_header

    c = m2_context(
        argv,
        "python -m cruise.models.m2",
        "Horaire M2-PL : routes M1 et horaire optimal de la croisière.",
        _add_save,
    )
    args = c.args
    print("\n".join(run_header(c.snap, c.h_max_m, c.w_max_kn, args.egcs, c.ctx)))
    plan = plan_or_exit(c, c.h_max_m)

    values = value_of_hour(plan.problem, plan.schedule) + active_duals(plan.problem, plan.schedule)
    tables = {
        "legs": m2_legs_table(plan),
        "calls": m2_calls_table(plan),
        "totals": m2_totals_table(plan),
        "duals": hour_value_table(plan, c.ports, values),
    }
    print("\n".join(m2_header(plan, c.settings) + printed_tables(tables)))
    for line in m2_warnings(plan, c.h_max_m, c.w_max_kn):
        print(line)
    out_dir = Path("outputs")
    out_dir.mkdir(exist_ok=True)
    stem = output_stem(args.scenario, args.h_max, args.egcs, c.egcs_default, prefix="m2")
    for name, df in tables.items():
        csv = out_dir / f"{stem}_{name}.csv"
        df.to_csv(csv, index=False)
        print(csv)
    if args.save:
        save_runs(c, [plan_record(c, plan, stem, c.h_max_m, values)])


def m2_record(
    c: M2Context,
    *,
    kind: str,
    stem: str,
    h_max_m: float,
    problem: ScheduleProblem,
    schedule: Schedule,
    cost: ScheduleCost,
    routes: list[LegRoute],
    duals: list[HourValue],
    converged: bool,
    epsilon_h: float | None = None,
) -> RunRecord:
    """Run record of one schedule solved in the context at the Hs limit `h_max_m`.

    The id is `run_id(itinerary, kind, stem, epsilon_h)`; `epsilon_h` is also the run's
    `ashore_min_h` parameter (None outside the ε front).
    """
    from cruise.models.runs import params_hash, run_id, run_params, run_record

    args = c.args
    p = run_params(
        c.settings,
        scenario_id=args.scenario,
        egcs=args.egcs,
        h_max_m=h_max_m,
        w_max_kn=c.w_max_kn,
        eua_eur=problem.eua_eur,
        ashore_min_h=epsilon_h,
    )
    return run_record(
        kind=kind,
        run_id=run_id(c.cfg["itinerary"]["id"], kind, stem, epsilon_h),
        scenario_id=args.scenario,
        params=p,
        params_hash=params_hash(p, c.params, c.snap.manifest["fields_sha256"]),
        problem=problem,
        schedule=schedule,
        cost=cost,
        routes=routes,
        duals=duals,
        converged=converged,
    )


def plan_record(
    c: M2Context,
    plan: CruisePlan,
    stem: str,
    h_max_m: float,
    values: list[HourValue] | None = None,
) -> RunRecord:
    """Run record (kind "optimised") of a fixed-point plan at the Hs limit `h_max_m`. `values`
    defaults to `value_of_hour + active_duals`; pass them when the caller already computed them.
    """
    if values is None:
        values = value_of_hour(plan.problem, plan.schedule) + active_duals(
            plan.problem, plan.schedule
        )
    return m2_record(
        c,
        kind="optimised",
        stem=stem,
        h_max_m=h_max_m,
        problem=plan.problem,
        schedule=plan.schedule,
        cost=plan.optimised,
        routes=plan.routes,
        duals=values,
        converged=plan.converged,
    )


def save_runs(c: M2Context, recs: list[RunRecord]) -> None:
    """Store the records in the knowledge graph in order, printing one line per saved run.

    When the graph refuses a record (the id of a published route, or the scenario, ship or a
    port absent from the graph), prints `save_run`'s French message and exits with status 1;
    the runs saved before it stay in the graph.
    """
    import sys

    from cruise.data.fleet import load_ship
    from cruise.kg.driver import get_driver
    from cruise.kg.runs import save_run

    imo = load_ship().imo
    driver = get_driver()
    try:
        for rec in recs:
            try:
                save_run(driver, rec, imo, c.kg_zones)
            except ValueError as exc:
                print(exc)
                sys.exit(1)
            print(f"Run enregistré dans le graphe : {rec.run_id}")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
