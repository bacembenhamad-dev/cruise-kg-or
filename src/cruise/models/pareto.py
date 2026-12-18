"""ε-constraint Pareto front of cost vs hours ashore: one M2-PL solve per ε, each point with
its exact cost and its dual slope (EUR per extra hour ashore), and the routes re-timed to it.
The comfort front re-plans the cruise at each allowed maximum Hs.

python -m cruise.models.pareto <scenario> [--h-max M] [--egcs MODE] [--points N] [--comfort]
[--save]
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from cruise.models.arc_cost import CostModel
from cruise.models.dijkstra import NoRoute
from cruise.models.m2_lp import (
    HourValue,
    Schedule,
    ScheduleCost,
    ScheduleInfeasible,
    ScheduleProblem,
    ashore_value,
    evaluate_schedule,
    max_ashore_h,
    solve_schedule,
)
from cruise.models.routing import LegRoute, LegRouter, retime_route
from cruise.models.schedule import CruisePlan
from cruise.weather.sampling import GraphWeather
from cruise.weather.snapshot import SnapshotError

if TYPE_CHECKING:
    from cruise.models.m2 import M2Context

PARETO_COLUMNS = [
    "ε (h à terre)",
    "Heures à terre",
    "Coût total (€)",
    "Écart au moins cher (€)",
    "Pente duale (€/h)",
    "Diff. finie +δ (€/h)",
    "Diff. finie −δ (€/h)",
    "Hs max (m)",
    "Dans les limites",
]


@dataclass(frozen=True, eq=False)
class ParetoPoint:
    """One point of the front: the optimum of `problem` (its `ashore_min_h` is `epsilon_h`)."""

    epsilon_h: float
    problem: ScheduleProblem
    schedule: Schedule
    cost: ScheduleCost  # exact fuel curve
    slope: HourValue  # row "ashore"


def pareto_front(
    prob: ScheduleProblem, base: Schedule, points: int = 11, delta_h: float = 1e-3
) -> list[ParetoPoint]:
    """Points of the front from the hours ashore of `base` to the maximum hours ashore.

    `base` is the optimum of `prob`. ε runs over `np.linspace(lo, hi - 1e-6, points)`, with lo
    the hours ashore of `base` and hi = `max_ashore_h(prob)` (the single ε = lo when
    hi - lo <= 1e-6). Each ε is one `solve_schedule` of `prob` with `ashore_min_h` = ε.

    Raises:
        ValueError: `points` < 2, or `prob.ashore_min_h` already set.
        ScheduleInfeasible: from `max_ashore_h` or a solve.
    """
    if points < 2:
        raise ValueError(f"points must be >= 2, got {points}")
    if prob.ashore_min_h is not None:
        raise ValueError("prob.ashore_min_h must be None: the front sets it per point")
    lo = evaluate_schedule(prob, dep_h=base.dep_h, arr_h=base.arr_h).ashore_h
    hi = max_ashore_h(prob)
    eps = [lo] if hi - lo <= 1e-6 else list(np.linspace(lo, hi - 1e-6, points))
    front = []
    for e in eps:
        p = replace(prob, ashore_min_h=float(e))
        s = solve_schedule(p)
        front.append(
            ParetoPoint(
                float(e),
                p,
                s,
                evaluate_schedule(p, dep_h=s.dep_h, arr_h=s.arr_h),
                ashore_value(p, s, delta_h),
            )
        )
    return front


def retime_routes(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    prob: ScheduleProblem,
    routes: list[LegRoute],
    sched: Schedule,
    *,
    h_max_m: float,
    w_max_kn: float,
) -> list[LegRoute]:
    """Each route flown at `sched`: leg k at `sched.dep_h[k]`, `sched.v_kn[k]` and the ETS
    factor of `prob.legs[k]`."""
    return [
        retime_route(
            router,
            gw,
            cm,
            r,
            t_dep_h=float(sched.dep_h[k]),
            v_kn=float(sched.v_kn[k]),
            ets_factor=prob.legs[k].ets_factor,
            h_max_m=h_max_m,
            w_max_kn=w_max_kn,
        )
        for k, r in enumerate(routes)
    ]


def pareto_table(points: list[ParetoPoint], routes: list[list[LegRoute]]) -> pd.DataFrame:
    """One row per point (`routes[i]` are the re-timed routes of `points[i]`)."""
    base_eur = points[0].cost.total_eur
    rows = [
        {
            "ε (h à terre)": p.epsilon_h,
            "Heures à terre": p.cost.ashore_h,
            "Coût total (€)": p.cost.total_eur,
            "Écart au moins cher (€)": p.cost.total_eur - base_eur,
            "Pente duale (€/h)": p.slope.dual_eur_per_h,
            "Diff. finie +δ (€/h)": p.slope.plus_eur_per_h,
            "Diff. finie −δ (€/h)": p.slope.minus_eur_per_h,
            "Hs max (m)": float(np.fmax.reduce([r.max_hs_m for r in rs])),
            "Dans les limites": all(r.within_limits for r in rs),
        }
        for p, rs in zip(points, routes, strict=True)
    ]
    return pd.DataFrame(rows, columns=PARETO_COLUMNS)


COMFORT_COLUMNS = [
    "Hs max autorisée (m)",
    "Hs max rencontrée (m)",
    "Heures au-dessus de H_comf",
    "Coût total (€)",
    "Écart au moins contraint (€)",
    "Convergé",
    "Statut",
]


@dataclass(frozen=True, eq=False)
class ComfortPoint:
    """The M1 <-> M2 plan at one allowed maximum wave height, or why there is none."""

    h_max_m: float
    plan: CruisePlan | None
    failure: str | None  # French reason when `plan` is None


def comfort_front(
    plan_at: Callable[[float], CruisePlan], h_values: Sequence[float]
) -> list[ComfortPoint]:
    """Run `plan_at(h)` for each allowed maximum Hs, from the largest to the smallest.

    A value with no M1 route, no feasible schedule or weather outside the snapshot window
    yields a point with `plan=None` and a French `failure`.

    Raises:
        ValueError: a value is not finite and > 0, or values repeat.
    """
    if any(not math.isfinite(h) or h <= 0 for h in h_values):
        raise ValueError("h_values must be finite and > 0")
    if len(set(h_values)) != len(h_values):
        raise ValueError("h_values must not contain duplicates")
    points = []
    for h in sorted(h_values, reverse=True):
        try:
            points.append(ComfortPoint(float(h), plan_at(h), None))
        except NoRoute as exc:
            points.append(ComfortPoint(float(h), None, f"aucune route M1 : {exc}"))
        except ScheduleInfeasible as exc:
            points.append(ComfortPoint(float(h), None, f"aucun horaire : {exc}"))
        except SnapshotError as exc:
            points.append(ComfortPoint(float(h), None, f"météo hors fenêtre : {exc}"))
    return points


def comfort_table(points: list[ComfortPoint]) -> pd.DataFrame:
    """One row per point; rows without a plan have NaN numbers and the failure as status.

    "Écart" is relative to the first point that has a plan.
    """
    base_eur = next((p.plan.optimised.total_eur for p in points if p.plan is not None), np.nan)
    rows = []
    for p in points:
        if p.plan is None:
            hs = hours = total = gap = np.nan
        else:
            hs = float(np.fmax.reduce([r.max_hs_m for r in p.plan.routes]))
            hours = float(sum(r.exposure_h for r in p.plan.routes))
            total = p.plan.optimised.total_eur
            gap = total - base_eur
        rows.append(
            {
                "Hs max autorisée (m)": p.h_max_m,
                "Hs max rencontrée (m)": hs,
                "Heures au-dessus de H_comf": hours,
                "Coût total (€)": total,
                "Écart au moins contraint (€)": gap,
                "Convergé": p.plan is not None and p.plan.converged,
                "Statut": "ok" if p.plan is not None else p.failure,
            }
        )
    return pd.DataFrame(rows, columns=COMFORT_COLUMNS)


OUT_DIR = Path("outputs")
FRONT_TITLE = "Front ε : coût total vs heures à terre (routes du plan de base, re-chronométrées)"
COMFORT_TITLE = (
    "Front confort : coût total vs Hs max autorisée (point fixe M1 ↔ M2 complet à chaque valeur)"
)


def _points(text: str) -> int:
    """argparse type of `--points`: an integer >= 2."""
    try:
        n = int(text)
    except ValueError:
        n = None
    if n is None or n < 2:
        raise argparse.ArgumentTypeError(f"entier ≥ 2 attendu, reçu {text!r}")
    return n


def _add_args(parser: argparse.ArgumentParser) -> None:
    """The Pareto CLI's own arguments, added to the M2 parser."""
    parser.add_argument(
        "--points",
        type=_points,
        default=None,
        help="nombre de points du front ε, au moins 2 (défaut : pareto.points de la config)",
    )
    parser.add_argument(
        "--comfort",
        action="store_true",
        help="calculer aussi le front confort (Hs max autorisée : pareto.comfort_h_max_m)",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="enregistrer chaque point dans le graphe de connaissances",
    )


def main(argv: list[str] | None = None) -> None:
    """Plan the base (M1 <-> M2 fixed point) and print the run and M2 headers, then the ε front
    of total cost vs hours ashore on the base routes re-timed at each point and, with
    `--comfort`, the comfort front (the full fixed point at each H_max of
    `pareto.comfort_h_max_m`). Writes outputs/<stem>_front.csv (and <stem>_comfort.csv).

    With `--save`, stores each front point (kind "pareto") and each comfort plan (kind
    "optimised", the id `m2 --h-max H --save` gives) in the knowledge graph.

    Exits with status 1 when the base plan fails, as the m2 CLI, or when the graph refuses a run.
    """
    from cruise.models.m1 import output_stem, run_header
    from cruise.models.m2 import m2_context, m2_header, plan_or_exit, plan_with, printed_tables

    c = m2_context(
        argv,
        "python -m cruise.models.pareto",
        "Fronts de Pareto : coût total vs heures à terre (ε) et vs Hs max autorisée (confort).",
        _add_args,
    )
    args = c.args
    print("\n".join(run_header(c.snap, c.h_max_m, c.w_max_kn, args.egcs, c.ctx)))
    base = plan_or_exit(c, c.h_max_m)
    print("\n".join(m2_header(base, c.settings)))

    points = c.cfg["pareto"]["points"] if args.points is None else args.points
    front = pareto_front(base.problem, base.schedule, points)
    routes = [
        retime_routes(
            c.router,
            c.gw,
            c.cm,
            p.problem,
            base.routes,
            p.schedule,
            h_max_m=c.h_max_m,
            w_max_kn=c.w_max_kn,
        )
        for p in front
    ]
    tables = {"front": pareto_table(front, routes)}
    print("\n".join([FRONT_TITLE, *printed_tables({"front": tables["front"]})]))
    comfort: list[ComfortPoint] = []
    if args.comfort:
        comfort = comfort_front(lambda h: plan_with(c, h), c.cfg["pareto"]["comfort_h_max_m"])
        tables["comfort"] = comfort_table(comfort)
        print("\n".join([COMFORT_TITLE, *printed_tables({"comfort": tables["comfort"]})]))

    OUT_DIR.mkdir(exist_ok=True)
    stem = output_stem(args.scenario, args.h_max, args.egcs, c.egcs_default, prefix="pareto")
    for name, df in tables.items():
        csv = OUT_DIR / f"{stem}_{name}.csv"
        df.to_csv(csv, index=False)
        print(csv)
    if args.save:
        _save_fronts(c, base, front, routes, comfort)


def _save_fronts(
    c: M2Context,
    base: CruisePlan,
    front: list[ParetoPoint],
    routes: list[list[LegRoute]],
    comfort: list[ComfortPoint],
) -> None:
    """Store each front point (kind "pareto", id of the base's m2 stem plus `:epsNN.NN`) and
    each comfort plan (kind "optimised", m2 stem at its H_max, none at H_safe)."""
    from cruise.models.m1 import output_stem
    from cruise.models.m2 import m2_record, plan_record, save_runs
    from cruise.models.m2_lp import active_duals, value_of_hour

    args = c.args

    def m2_stem(h_max: float | None) -> str:
        return output_stem(args.scenario, h_max, args.egcs, c.egcs_default, prefix="m2")

    recs = [
        m2_record(
            c,
            kind="pareto",
            stem=m2_stem(args.h_max),
            h_max_m=c.h_max_m,
            problem=p.problem,
            schedule=p.schedule,
            cost=p.cost,
            routes=rs,
            duals=value_of_hour(p.problem, p.schedule) + active_duals(p.problem, p.schedule),
            converged=base.converged,
            epsilon_h=p.epsilon_h,
        )
        for p, rs in zip(front, routes, strict=True)
    ]
    h_safe = c.params["h_safe_m"].value
    recs += [
        plan_record(c, p.plan, m2_stem(None if p.h_max_m == h_safe else p.h_max_m), p.h_max_m)
        for p in comfort
        if p.plan is not None
    ]
    save_runs(c, recs)


if __name__ == "__main__":
    main()
