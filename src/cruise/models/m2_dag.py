"""M2-DAG: the cruise schedule as a shortest path in a time-expanded graph (course Ch7 ranks).

Nodes are (call, "arr" | "dep", hour) on a Δ-grid of each window. A sail arc (leg k, τ → τ′) costs
`leg_eur` of leg k sailed in τ′−τ h with the economics of that arc, re-timed at its own speed; a
stay arc (call i, τ → τ″) costs `stay_eur` of h = τ″−τ, minus w_i·h, plus the stay tax. With static
slots and no tax a path's length is exactly `evaluate_schedule(...).total_eur`. Stay arcs go
negative when w_i exceeds the berth cost per hour, which the ranks handle (the graph is acyclic).
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from cruise.models.arc_cost import CostModel
from cruise.models.economics import CallEconomics, LegEconomics, leg_economics
from cruise.models.m2_lp import (
    ScheduleCost,
    ScheduleInfeasible,
    ScheduleProblem,
    evaluate_schedule,
    solve_schedule,
)
from cruise.models.ranks import rank_shortest_path
from cruise.models.routing import LegRoute, LegRouter, retime_route
from cruise.models.schedule import CruisePlan, M2Settings
from cruise.weather.sampling import GraphWeather

_EPS_H = 1e-9  # slack on the grid ends, the speed bounds, the minimum stay and the tax threshold

SlotEconomics = Callable[
    [int, float, float], LegEconomics | None
]  # (leg k, departure hour τ, sail hours τ′ − τ); None = unsafe


def slot_grid(lo: float, hi: float, step_h: float) -> np.ndarray:
    """Points lo + kΔ strictly below hi − 1e-9, then hi itself (both window ends are kept).

    Raises:
        ValueError: unless step_h is finite and > 0 and hi >= lo − 1e-9.
    """
    if not (np.isfinite(step_h) and step_h > 0.0):
        raise ValueError(f"step_h must be finite and > 0, got {step_h}")
    if hi < lo - _EPS_H:
        raise ValueError(f"need lo <= hi, got {lo} and {hi}")
    pts = lo + step_h * np.arange(int((hi - lo) / step_h) + 2)
    return np.append(pts[pts < hi - _EPS_H], hi)


def static_slots(prob: ScheduleProblem) -> SlotEconomics:
    """Weather frozen at the fixed point: every arc has the leg's own economics."""
    return lambda k, _dep_h, _sail_h: prob.legs[k - 1]


@dataclass(frozen=True)
class StayTax:
    """Per-passenger stay tax: `eur_per_pax_le` up to the threshold, `eur_per_pax_gt` above."""

    threshold_h: float
    eur_per_pax_le: float
    eur_per_pax_gt: float

    def eur(self, stay_h: float, pax: float) -> float:
        """Tax of a stay of `stay_h` hours; "<=" holds up to threshold + 1e-9."""
        rate = self.eur_per_pax_le if stay_h <= self.threshold_h + _EPS_H else self.eur_per_pax_gt
        return rate * pax


def retimed_slots(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    plan: CruisePlan,
    ets: dict[int, float],
    settings: M2Settings,
    *,
    h_max_m: float,
    w_max_kn: float,
) -> SlotEconomics:
    """Weather per sail arc: leg k's fixed-point path re-flown from τ at v = nm / sail_h.

    Returns None for an arc whose re-timed route breaks `h_max_m` / `w_max_kn`. Results are
    cached per (k, τ, sail_h). A `SnapshotError` (hour outside the weather window) is not caught.
    """
    cache: dict[tuple[int, float, float], LegEconomics | None] = {}

    def slots(k: int, dep_h: float, sail_h: float) -> LegEconomics | None:
        key = (k, dep_h, sail_h)
        if key not in cache:
            route = plan.routes[k - 1]
            retimed = retime_route(
                router,
                gw,
                cm,
                route,
                t_dep_h=dep_h,
                v_kn=route.nm / sail_h,
                ets_factor=ets[k],
                h_max_m=h_max_m,
                w_max_kn=w_max_kn,
            )
            cache[key] = (
                leg_economics(cm, retimed, k, ets[k], settings.p_hotel_mw)
                if retimed.within_limits
                else None
            )
        return cache[key]

    return slots


def retime_chosen(
    plan: CruisePlan,
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    dag: "DagSchedule",
    *,
    ets: dict[int, float],
    h_max_m: float,
    w_max_kn: float,
) -> list[LegRoute]:
    """Each leg's fixed-point path re-flown at the chosen departure hour and speed (nm / sail h).

    A `SnapshotError` (hour outside the weather window) is not caught.
    """
    out = []
    for k, route in enumerate(plan.routes, start=1):
        dep, arr = float(dag.dep_h[k - 1]), float(dag.arr_h[k - 1])
        out.append(
            retime_route(
                router,
                gw,
                cm,
                route,
                t_dep_h=dep,
                v_kn=route.nm / (arr - dep),
                ets_factor=ets[k],
                h_max_m=h_max_m,
                w_max_kn=w_max_kn,
            )
        )
    return out


def unsafe_legs(
    plan: CruisePlan,
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    dag: "DagSchedule",
    *,
    ets: dict[int, float],
    h_max_m: float,
    w_max_kn: float,
) -> list[int]:
    """1-based legs of the chosen schedule that break `h_max_m` / `w_max_kn` at their real hours.

    Arcs are already pruned at their own speed (:func:`retimed_slots`), so this is an independent
    re-check of :func:`retime_chosen`. A `SnapshotError` is not caught.
    """
    legs = retime_chosen(plan, router, gw, cm, dag, ets=ets, h_max_m=h_max_m, w_max_kn=w_max_kn)
    return [k for k, r in enumerate(legs, start=1) if not r.within_limits]


def taxes_by_stay(df: pd.DataFrame, stays: Sequence[CallEconomics]) -> list[StayTax | None]:
    """Stay taxes from the KG rows (Q10), one entry per stay, matched on `seq` (stay i = seq i).

    Raises:
        ValueError: when a row's seq is outside 1..len(stays) or its port differs from the stay's.
    """
    taxes: list[StayTax | None] = [None] * len(stays)
    for row in df.itertuples(index=False):
        if not 1 <= row.seq <= len(stays):
            raise ValueError(f"tax row seq {row.seq} outside 1..{len(stays)}")
        if row.port_id != stays[row.seq - 1].port_id:
            raise ValueError(
                f"tax row seq {row.seq} is port {row.port_id}, the stay is "
                f"{stays[row.seq - 1].port_id}"
            )
        taxes[row.seq - 1] = StayTax(
            float(row.threshold_h), float(row.eur_per_pax_le), float(row.eur_per_pax_gt)
        )
    return taxes


def _leg_eur(leg: LegEconomics, sail_h: float, eua_eur: float) -> float:
    """Fuel + ETS of propulsion and hotel at sea, as :func:`evaluate_schedule` computes them."""
    prop, hotel = leg.prop_fuel_t(sail_h), leg.hotel_t_per_h * sail_h
    return float(
        prop * (leg.prop.eur_per_t + eua_eur * leg.prop.cf * leg.ets_factor)
        + hotel * (leg.hotel.eur_per_t + eua_eur * leg.hotel.cf * leg.ets_factor)
    )


def _stay_eur(stay: CallEconomics, stay_h: float, eua_eur: float) -> float:
    """Berth fuel + ETS of a stay of `stay_h` hours."""
    return float(
        stay.hotel_t_per_h
        * stay_h
        * (stay.fuel.eur_per_t + eua_eur * stay.fuel.cf * stay.ets_factor)
    )


@dataclass(frozen=True, eq=False)
class TimeGraph:
    """The time-expanded graph: `labels[n]` = (call, "arr" | "dep", hour) of node n.

    Call 0 is the departure port, call m the final arrival. `sail_legs[(u, v)]` is the economics
    of the sail arc u → v; `unsafe_arcs[k-1]` counts leg k's admissible-speed arcs the slots
    returned None for.
    """

    labels: tuple[tuple[int, str, float], ...]
    arcs: tuple[tuple[int, int, float], ...]
    source: int
    target: int
    taxes: tuple[StayTax | None, ...]  # one per stay
    pax: float
    build_s: float
    step_h: float
    sail_legs: dict[tuple[int, int], LegEconomics]
    unsafe_arcs: tuple[int, ...]

    @property
    def negative_arcs(self) -> int:
        """Number of arcs with a negative cost."""
        return sum(1 for _, _, c in self.arcs if c < 0.0)


def time_graph(
    prob: ScheduleProblem,
    slots: SlotEconomics,
    *,
    step_h: float,
    taxes: Sequence[StayTax | None] | None = None,
    pax: float = 0.0,
) -> TimeGraph:
    """Build the graph of `prob` on a `step_h` grid, the legs' economics from `slots`.

    Raises:
        ValueError: when `taxes` does not have one entry per stay, or step_h is invalid.
        ScheduleInfeasible: when a leg has no safe (τ, τ′) arc at an admissible speed.
    """
    t0 = time.perf_counter()
    m = len(prob.legs)
    taxes_ = (None,) * (m - 1) if taxes is None else tuple(taxes)
    if len(taxes_) != m - 1:
        raise ValueError(f"{m} legs need {m - 1} taxes, got {len(taxes_)}")
    arr_lo = np.append(prob.arr_lo_h, prob.t_end_h)
    arr_hi = np.append(prob.arr_hi_h, prob.t_end_h)
    dep_lo = np.insert(prob.dep_lo_h, 0, prob.dep0_h)
    dep_hi = np.insert(prob.dep_hi_h, 0, prob.dep0_h)
    labels: list[tuple[int, str, float]] = []
    arr_nodes: dict[int, list[tuple[int, float]]] = {}
    dep_nodes: dict[int, list[tuple[int, float]]] = {}
    for i in range(m + 1):
        if i >= 1:
            arr_nodes[i] = []
            for h in slot_grid(arr_lo[i - 1], arr_hi[i - 1], step_h):
                arr_nodes[i].append((len(labels), float(h)))
                labels.append((i, "arr", float(h)))
        if i <= m - 1:
            dep_nodes[i] = []
            for h in slot_grid(dep_lo[i], dep_hi[i], step_h):
                dep_nodes[i].append((len(labels), float(h)))
                labels.append((i, "dep", float(h)))
    arcs: list[tuple[int, int, float]] = []
    sail_legs: dict[tuple[int, int], LegEconomics] = {}
    unsafe = [0] * m
    for k in range(1, m + 1):
        leg = prob.legs[k - 1]
        t_min, t_max = leg.nm / prob.v_max_kn[k - 1] - _EPS_H, leg.nm / prob.v_min_kn + _EPS_H
        found = False
        for u, tau in dep_nodes[k - 1]:
            for v, tau2 in arr_nodes[k]:
                if t_min <= tau2 - tau <= t_max:
                    econ = slots(k, tau, tau2 - tau)
                    if econ is None:
                        unsafe[k - 1] += 1
                        continue
                    arcs.append((u, v, _leg_eur(econ, tau2 - tau, prob.eua_eur)))
                    sail_legs[u, v] = econ
                    found = True
        if not found:
            raise ScheduleInfeasible(
                f"M2-DAG : aucun couple de créneaux (départ, arrivée) sûr à une vitesse "
                f"admissible pour le leg {k} ({leg.a} → {leg.b})"
            )
    for i in range(1, m):
        stay, w, tax = prob.stays[i - 1], prob.shore_value_eur_per_h[i - 1], taxes_[i - 1]
        for u, tau in arr_nodes[i]:
            for v, tau2 in dep_nodes[i]:
                h = tau2 - tau
                if h < prob.min_stay_h[i - 1] - _EPS_H:
                    continue
                cost = _stay_eur(stay, h, prob.eua_eur) - float(w) * h
                if tax is not None:
                    cost += tax.eur(h, pax)
                arcs.append((u, v, cost))
    return TimeGraph(
        labels=tuple(labels),
        arcs=tuple(arcs),
        source=dep_nodes[0][0][0],
        target=arr_nodes[m][0][0],
        taxes=taxes_,
        pax=pax,
        build_s=time.perf_counter() - t0,
        step_h=step_h,
        sail_legs=sail_legs,
        unsafe_arcs=tuple(unsafe),
    )


@dataclass(frozen=True, eq=False)
class DagSchedule:
    """Shortest path of a :class:`TimeGraph`: the hours, the chosen economics and the costs."""

    dep_h: np.ndarray  # (m,) D_0..D_{m-1}
    arr_h: np.ndarray  # (m,) A_1..A_m
    legs: tuple[LegEconomics, ...]  # economics of each leg's chosen departure slot
    path_eur: float  # shortest path length
    cost: ScheduleCost  # evaluate_schedule on the chosen hours and economics
    tax_eur: float
    solve_s: float  # the ranks solve alone


def solve_dag(prob: ScheduleProblem, graph: TimeGraph) -> DagSchedule:
    """Shortest source-target path by ranks, read back as a schedule.

    Raises:
        ScheduleInfeasible: when the target is unreached.
    """
    t0 = time.perf_counter()
    pi, pred = rank_shortest_path(len(graph.labels), graph.arcs, graph.source)
    solve_s = time.perf_counter() - t0
    if not np.isfinite(pi[graph.target]):
        raise ScheduleInfeasible(
            f"M2-DAG : aucun horaire au pas de {graph.step_h * 60:g} min ne relie le départ à "
            "l'arrivée finale"
        )
    path = [graph.target]
    while path[-1] != graph.source:
        path.append(int(pred[path[-1]]))
    path.reverse()
    dep = np.array([graph.labels[n][2] for n in path if graph.labels[n][1] == "dep"])
    arr = np.array([graph.labels[n][2] for n in path if graph.labels[n][1] == "arr"])
    legs = tuple(
        graph.sail_legs[u, v]
        for u, v in zip(path, path[1:])
        if graph.labels[u][1] == "dep" and graph.labels[v][1] == "arr"
    )
    tax = sum(
        t.eur(dep[i] - arr[i - 1], graph.pax) for i, t in enumerate(graph.taxes, start=1) if t
    )
    return DagSchedule(
        dep_h=dep,
        arr_h=arr,
        legs=legs,
        path_eur=float(pi[graph.target]),
        cost=evaluate_schedule(replace(prob, legs=legs), dep_h=dep, arr_h=arr),
        tax_eur=float(tax),
        solve_s=solve_s,
    )


BRACKET_COLUMNS = ["Méthode", "Paramètre", "Coût (€)", "Écart à OPT (€)", "Écart relatif"]
_BRACKET_RTOL = 1e-9


def bracket(
    prob: ScheduleProblem, *, tangents: Sequence[int], steps_h: Sequence[float]
) -> pd.DataFrame:
    """E2: PL_J <= OPT <= DAG_Δ on static slots, no tax. OPT is the refined LP's exact cost."""
    rows: list[tuple[str, str, float]] = []
    for j in tangents:
        lp = solve_schedule(replace(prob, tangents=j, refine=False))
        rows.append(("PL tangentes", f"J = {j}", lp.objective_eur))
    refined = solve_schedule(replace(prob, refine=True))
    opt = evaluate_schedule(prob, dep_h=refined.dep_h, arr_h=refined.arr_h).total_eur
    rows.append(("PL affiné", f"J = {prob.tangents} + affinage", refined.objective_eur))
    rows.append(("OPT", "coût exact du PL affiné", opt))
    slots = static_slots(prob)
    for step_h in steps_h:
        dag = solve_dag(prob, time_graph(prob, slots, step_h=step_h))
        rows.append(("DAG", f"Δ = {step_h * 60:g} min", dag.cost.total_eur))
    df = pd.DataFrame(rows, columns=["Méthode", "Paramètre", "Coût (€)"])
    df["Écart à OPT (€)"] = df["Coût (€)"] - opt
    df["Écart relatif"] = df["Écart à OPT (€)"] / opt
    return df[BRACKET_COLUMNS]


def bracket_ok(df: pd.DataFrame) -> bool:
    """True when every PL_J <= OPT, every DAG_Δ >= the refined LP, PL rises and DAG falls."""
    cost = lambda name: df.loc[df["Méthode"] == name, "Coût (€)"].to_numpy(float)  # noqa: E731
    pl, dag = cost("PL tangentes"), cost("DAG")
    opt, refined = cost("OPT")[0], cost("PL affiné")[0]
    slack = _BRACKET_RTOL * abs(opt)
    return bool(
        np.all(pl <= opt + slack)
        and np.all(dag >= refined - slack)
        and np.all(np.diff(pl) >= -slack)
        and np.all(np.diff(dag) <= slack)
    )
