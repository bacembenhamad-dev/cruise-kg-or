"""ε-constraint Pareto front of cost vs hours ashore: one M2-PL solve per ε, each point with
its exact cost and its dual slope (EUR per extra hour ashore), and the routes re-timed to it."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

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

    A value with no M1 route or no feasible schedule yields a point with `plan=None` and a
    French `failure`.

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
