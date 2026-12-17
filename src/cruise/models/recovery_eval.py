"""M3 schedule recovery, evaluation: storm detection with M1 and one option through the M1-M2
fixed point and the per-arc M2-DAG."""

import math
from collections.abc import Collection
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from cruise.data.distances import DistanceMatrix
from cruise.kg.queries import ItineraryRules
from cruise.models.arc_cost import CostModel
from cruise.models.dijkstra import NoRoute
from cruise.models.economics import call_economics
from cruise.models.legs import LegSpec, ets_by_leg
from cruise.models.m2_dag import retime_chosen, retimed_slots, solve_dag, taxes_by_stay, time_graph
from cruise.models.m2_lp import ScheduleInfeasible
from cruise.models.recovery import (
    FEASIBLE,
    INFEASIBLE,
    NOT_EVALUATED,
    Option,
    OptionResult,
    Situation,
    compliance,
    option_legs,
)
from cruise.models.routing import LegRouter, route_leg
from cruise.models.schedule import M2Settings, plan_cruise
from cruise.weather.sampling import GraphWeather
from cruise.weather.snapshot import SnapshotError

_NAN = math.nan


@dataclass(frozen=True)
class EvalEnv:
    """Everything an option evaluation needs besides the option and the KG rules.

    `base_pub_arr_h` holds the base published arrivals of legs 1..m, so the last value is T_end.
    """

    router: LegRouter
    gw: GraphWeather
    cm: CostModel
    dm: DistanceMatrix
    settings: M2Settings
    h_max_m: float
    w_max_kn: float
    m1_passes: int
    step_h: float
    w_eur_per_h: float
    pax: float
    base_pub_arr_h: np.ndarray


def storm_situations(env: EvalEnv, legs: list[LegSpec], ets: dict[int, float]) -> list[Situation]:
    """One STORM_LEG situation per base leg that M1 cannot sail inside H_max / W_max at its
    published departure and speed (no route, or a route that breaks a limit).

    Raises:
        SnapshotError: propagated from M1 (hour outside the weather window).
    """
    out = []
    for leg in legs:
        head = f"leg {leg.seq} {leg.a} → {leg.b} : "
        try:
            route = route_leg(
                env.router,
                env.gw,
                env.cm,
                leg.a,
                leg.b,
                t_dep_h=leg.t_dep_h,
                v_kn=leg.v_kn,
                ets_factor=ets[leg.seq],
                h_max_m=env.h_max_m,
                w_max_kn=env.w_max_kn,
                max_passes=env.m1_passes,
            )
        except NoRoute:
            detail = (
                f"aucune route sous H_max = {env.h_max_m:g} m / W_max = {env.w_max_kn:g} kn "
                "aux heures publiées"
            )
        else:
            if route.within_limits:
                continue
            detail = (
                f"Hs max {route.max_hs_m:.2f} m / vent {route.max_wind_kn:.1f} kn "
                "au-delà des limites"
            )
        out.append(Situation("STORM_LEG", leg.seq, head + detail))
    return out


def _failed(option: Option, status: str, reason: str, flags: tuple[str, ...]) -> OptionResult:
    return OptionResult(
        option, status, reason, flags, _NAN, _NAN, _NAN, _NAN, _NAN, _NAN, _NAN, _NAN, _NAN, 0,
        None, (),
    )  # fmt: skip


def evaluate_option(
    option: Option,
    env: EvalEnv,
    rules: ItineraryRules,
    compat: pd.DataFrame,
    closed: Collection[str],
) -> OptionResult:
    """Run the option through M1 + M2 (fixed point) then the M2-DAG on its retimed slots.

    Never raises for an infeasible or out-of-window option: the status and reason say why.
    """
    hard, flags = compliance(option.calls, compat, closed)
    if hard is not None:
        return _failed(option, INFEASIBLE, hard, ())
    try:
        legs = option_legs(option.calls, env.dm)
    except ValueError:
        a, b = next(
            (p.port_id, c.port_id)
            for p, c in zip(option.calls[:-1], option.calls[1:], strict=True)
            if c.arr_h - p.dep_h <= 0
        )
        reason = f"horaire impossible : durée de navigation nulle ou négative sur le leg {a} → {b}"
        return _failed(option, INFEASIBLE, reason, flags)
    st = env.settings
    ets = ets_by_leg(rules.legs, legs)
    stays = call_economics(
        env.cm, rules.berths, list(option.calls), st.p_hotel_mw, st.shore_power_ports
    )
    taxes = taxes_by_stay(rules.taxes, stays)
    try:
        plan = plan_cruise(
            env.router,
            env.gw,
            env.cm,
            legs,
            env.dm,
            ets,
            stays,
            st,
            h_max_m=env.h_max_m,
            w_max_kn=env.w_max_kn,
            m1_passes=env.m1_passes,
        )
    except (NoRoute, ScheduleInfeasible) as exc:
        return _failed(option, INFEASIBLE, str(exc), flags)
    except SnapshotError as exc:
        return _failed(
            option, NOT_EVALUATED, f"météo hors de la fenêtre du scénario : {exc}", flags
        )

    m = len(legs)
    prob = replace(plan.problem, shore_value_eur_per_h=np.full(m - 1, env.w_eur_per_h))
    kw = {"h_max_m": env.h_max_m, "w_max_kn": env.w_max_kn}
    try:
        slots = retimed_slots(env.router, env.gw, env.cm, plan, ets, st, **kw)
        graph = time_graph(prob, slots, step_h=env.step_h, taxes=taxes, pax=env.pax)
        dag = solve_dag(prob, graph)
        routes = retime_chosen(plan, env.router, env.gw, env.cm, dag, ets=ets, **kw)
    except ScheduleInfeasible as exc:
        return _failed(option, INFEASIBLE, str(exc), flags)
    except SnapshotError as exc:
        return _failed(
            option, NOT_EVALUATED, f"météo hors de la fenêtre du scénario : {exc}", flags
        )
    if not all(r.within_limits for r in routes):
        return _failed(option, INFEASIBLE, "horaire hors limites aux vitesses réelles", flags)

    late = [
        float(dag.arr_h[i - 1]) - float(env.base_pub_arr_h[option.slots[i] - 1])
        for i in range(1, m)
    ]
    return OptionResult(
        option,
        FEASIBLE,
        None,
        flags,
        total_eur=float(dag.cost.total_eur + dag.tax_eur),
        tax_eur=float(dag.tax_eur),
        fuel_t=float(dag.cost.fuel_t),
        co2_t=float(dag.cost.co2_t),
        nm=float(sum(r.nm for r in routes)),
        ashore_h=float(dag.cost.ashore_h),
        max_hs_m=float(max(r.max_hs_m for r in routes)),
        exposure_h=float(sum(r.exposure_h for r in routes)),
        lateness_h=max(0.0, *late),
        unsafe_arcs=int(sum(graph.unsafe_arcs)),
        dag=dag,
        routes=tuple(routes),
    )
