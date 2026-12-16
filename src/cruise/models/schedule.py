"""Settings of the M2 schedule problem, read from the seed parameters and conf/config.yaml."""

import math
from dataclasses import dataclass, replace

import numpy as np

from cruise.data.distances import DistanceMatrix
from cruise.data.fleet import Ship
from cruise.data.seed_files import Param
from cruise.models.arc_cost import CostModel
from cruise.models.dijkstra import NoRoute
from cruise.models.economics import CallEconomics, leg_economics
from cruise.models.legs import LegSpec, published_times
from cruise.models.m2_lp import (
    Schedule,
    ScheduleCost,
    ScheduleInfeasible,
    ScheduleProblem,
    evaluate_schedule,
    schedule_problem,
    solve_schedule,
)
from cruise.models.routing import LegRoute, LegRouter, route_itinerary
from cruise.weather.sampling import GraphWeather


@dataclass(frozen=True)
class M2Settings:
    """Everything M2 and the M1 <-> M2 fixed point need besides the routes."""

    window_tol_h: float
    v_min_kn: float
    v_max_kn: float
    p_hotel_mw: float
    tangents: int
    refine_tangents: bool  # tangent added at the optimum until it stops moving
    max_passes: int
    tol_h: float
    shore_power_ports: tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate every field, so `dataclasses.replace` is checked too.

        Raises:
            ValueError: unless the tolerance is finite and >= 0, 0 < v_min < v_max,
                p_hotel_mw is finite and > 0, tangents is an int >= 2, refine_tangents is a
                bool, max_passes >= 1 and tol_h is finite and > 0.
        """
        if not (math.isfinite(self.window_tol_h) and self.window_tol_h >= 0.0):
            raise ValueError(f"window_tol_h {self.window_tol_h} must be finite and >= 0")
        if not (0.0 < self.v_min_kn < self.v_max_kn):
            raise ValueError(f"need 0 < v_min ({self.v_min_kn}) < v_max ({self.v_max_kn})")
        if not (math.isfinite(self.p_hotel_mw) and self.p_hotel_mw > 0.0):
            raise ValueError(f"p_hotel_mw {self.p_hotel_mw} must be finite and > 0")
        if not isinstance(self.tangents, int) or isinstance(self.tangents, bool):
            raise ValueError(f"tangents {self.tangents!r} must be an int")
        if self.tangents < 2:
            raise ValueError(f"tangents {self.tangents} must be >= 2")
        if not isinstance(self.refine_tangents, bool):
            raise ValueError(f"refine_tangents {self.refine_tangents!r} must be true or false")
        if self.max_passes < 1:
            raise ValueError(f"max_passes {self.max_passes} must be >= 1")
        if not (math.isfinite(self.tol_h) and self.tol_h > 0.0):
            raise ValueError(f"tol_h {self.tol_h} must be finite and > 0")


def m2_settings(params: dict[str, Param], cfg: dict, ship: Ship) -> M2Settings:
    """Build the M2 settings; `v_max_kn` is the ship's service speed.

    Raises:
        ValueError: from `M2Settings` when a value is out of range.
    """
    sch = cfg["schedule"]
    return M2Settings(
        window_tol_h=float(params["window_tol_h"].value),
        v_min_kn=float(params["v_min_kn"].value),
        v_max_kn=float(ship.v_service_kn),
        p_hotel_mw=float(params["p_hotel_mw"].value),
        tangents=int(sch["tangents"]),
        refine_tangents=sch["refine_tangents"],
        max_passes=int(sch["max_passes"]),
        tol_h=float(sch["tol_h"]),
        shore_power_ports=tuple(sch.get("shore_power_ports") or ()),
    )


@dataclass(frozen=True, eq=False)
class CruisePlan:
    """The M1 <-> M2 fixed point: routes and schedule of the last pass, and the published
    baseline (pass 1: published departures, P4 speeds) on the same footing."""

    legs: list[LegSpec]  # legs of the last pass (M2 departure hours and speeds)
    routes: list[LegRoute]  # M1 routes of the last pass
    problem: ScheduleProblem  # built on `routes`
    schedule: Schedule  # M2 on `problem`
    optimised: ScheduleCost  # evaluate_schedule(problem, schedule hours)
    published_routes: list[LegRoute]
    published_problem: ScheduleProblem
    published: ScheduleCost  # evaluate_schedule(published_problem, published hours)
    pub_dep_h: np.ndarray
    pub_arr_h: np.ndarray
    passes: int
    converged: bool
    max_shift_h: float  # last pass: largest |hour change| or |M1 ETA - M2 arrival|


def plan_cruise(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    legs: list[LegSpec],
    dm: DistanceMatrix,
    ets: dict[int, float],
    stays: list[CallEconomics],
    settings: M2Settings,
    *,
    h_max_m: float,
    w_max_kn: float,
    m1_passes: int = 3,
) -> CruisePlan:
    """Alternate M1 routing and M2 scheduling until the hours move less than `tol_h`.

    A pass shifts by the largest change of an M2 hour from the previous schedule, or the largest
    gap between an M1 route's ETA and M2's arrival on that route if larger (a route sailed at
    the previous pass's speed has not settled). Converged when the shift is below `tol_h`.

    The windows are always the published hours +- tolerance; only the routes (hence the leg
    economics) change between passes. Stops after `settings.max_passes` passes otherwise, with
    `converged` False.

    Raises:
        NoRoute, ScheduleInfeasible: from M1 and M2, the message prefixed with
            "passe {j} du point fixe M1 ↔ M2 : ",
            the fixed-point pass that raised it.
        SnapshotError: propagated from M1.
    """
    pub_dep, pub_arr = published_times(legs, dm)
    prev = np.concatenate([pub_dep, pub_arr])
    cur_legs = legs
    first: tuple[list[LegRoute], ScheduleProblem, ScheduleCost] | None = None
    for j in range(1, settings.max_passes + 1):
        try:
            routes = route_itinerary(
                router,
                gw,
                cm,
                cur_legs,
                ets,
                h_max_m=h_max_m,
                w_max_kn=w_max_kn,
                max_passes=m1_passes,
            )
        except NoRoute as exc:
            raise NoRoute(f"passe {j} du point fixe M1 ↔ M2 : {exc}") from exc
        econ = [
            leg_economics(cm, r, leg.seq, ets[leg.seq], settings.p_hotel_mw)
            for r, leg in zip(routes, cur_legs, strict=True)
        ]
        prob = schedule_problem(
            econ,
            stays,
            pub_dep,
            pub_arr,
            eua_eur=cm.eua_eur,
            window_tol_h=settings.window_tol_h,
            v_min_kn=settings.v_min_kn,
            v_max_kn=settings.v_max_kn,
            tangents=settings.tangents,
            refine=settings.refine_tangents,
        )
        try:
            sched = solve_schedule(prob)
        except ScheduleInfeasible as exc:
            raise ScheduleInfeasible(f"passe {j} du point fixe M1 ↔ M2 : {exc}") from exc
        cur = np.concatenate([sched.dep_h, sched.arr_h])
        eta = np.array([r.eta_h for r in routes])
        shift = float(max(np.max(np.abs(cur - prev)), np.max(np.abs(eta - sched.arr_h))))
        if first is None:
            first = (routes, prob, evaluate_schedule(prob, dep_h=pub_dep, arr_h=pub_arr))
        if shift < settings.tol_h or j == settings.max_passes:
            break
        cur_legs = [
            replace(leg, t_dep_h=float(sched.dep_h[k]), v_kn=routes[k].nm / float(sched.sail_h[k]))
            for k, leg in enumerate(cur_legs)
        ]
        prev = cur
    return CruisePlan(
        legs=cur_legs,
        routes=routes,
        problem=prob,
        schedule=sched,
        optimised=evaluate_schedule(prob, dep_h=sched.dep_h, arr_h=sched.arr_h),
        published_routes=first[0],
        published_problem=first[1],
        published=first[2],
        pub_dep_h=pub_dep,
        pub_arr_h=pub_arr,
        passes=j,
        converged=shift < settings.tol_h,
        max_shift_h=shift,
    )
