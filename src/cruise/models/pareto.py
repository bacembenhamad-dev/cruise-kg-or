"""ε-constraint Pareto front of cost vs hours ashore: one M2-PL solve per ε, each point with
its exact cost and its dual slope (EUR per extra hour ashore), and the routes re-timed to it."""

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from cruise.models.arc_cost import CostModel
from cruise.models.m2_lp import (
    HourValue,
    Schedule,
    ScheduleCost,
    ScheduleProblem,
    ashore_value,
    evaluate_schedule,
    max_ashore_h,
    solve_schedule,
)
from cruise.models.routing import LegRoute, LegRouter, retime_route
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
