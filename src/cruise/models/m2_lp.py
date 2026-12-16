"""M2-PL: the cruise schedule as a linear program (spec §4), solved by HiGHS.

Variables x = [D_0..D_{m-1}, A_1..A_m, t_1..t_m, y_1..y_m] (h, h, h, t), all >= 0. The convex
propulsion fuel f_k(t) = F_k·(d_k/t)^(n-1) is replaced by y_k held above J tangents taken at
geometric points of [d_k/v_max, d_k/v_min]; the hotel load burns at sea (per t_k) and at berth
(per D_i - A_i). Row names key the HiGHS marginals, the derivative of the objective with respect
to each right-hand side. KPIs are always computed on the exact f_k (:func:`evaluate_schedule`).

With `refine`, a tangent is added at each leg's optimal sailing time and the LP re-solved until
those times stop moving, so the LP slope of f_k at the optimum, hence every dual, is exact.
"""

import time
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import linprog

from cruise.models.bellman_ford import NegativeCycle, bellman_ford
from cruise.models.economics import CallEconomics, FuelMix, LegEconomics

_EPS_H = 1e-9  # slack of the per-leg pre-check, far below HiGHS's feasibility tolerance
_REFINE_ROUNDS = 30  # cap on the re-solves of the refinement; the last solve is kept
_REFINE_TOL_H = 1e-6  # refinement stops when no sailing time moves by this much
_SAME_POINT_H = 1e-9  # a sailing time this close to a tangent point adds no tangent


class ScheduleInfeasible(Exception):
    """No schedule meets the windows, the minimum stays and the speed limits."""


def _frozen_array(value, name: str, shape: tuple[int, ...]) -> np.ndarray:
    """Read-only float copy of `value`; ValueError unless it has `shape` and is finite."""
    a = np.array(value, dtype=float)
    if a.shape != shape:
        raise ValueError(f"{name} has shape {a.shape}, expected {shape}")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{name} must be finite")
    a.setflags(write=False)
    return a


@dataclass(frozen=True, eq=False)
class ScheduleProblem:
    """M2-PL inputs for m legs and m-1 stays: leg k = legs[k-1], call i = stays[i-1].

    Hours count from T0. Windows bound A_1..A_{m-1} and D_1..D_{m-1}; D_0 = dep0_h and
    A_m = t_end_h. `refine` adds tangents at the optimum (:func:`solve_schedule`); False is the
    spec LP on the J-point grid alone. Validated on construction and on every
    `dataclasses.replace`.
    """

    legs: tuple[LegEconomics, ...]
    stays: tuple[CallEconomics, ...]
    eua_eur: float
    dep0_h: float
    arr_lo_h: np.ndarray  # (m-1,) A_1..A_{m-1}
    arr_hi_h: np.ndarray
    dep_lo_h: np.ndarray  # (m-1,) D_1..D_{m-1}
    dep_hi_h: np.ndarray
    min_stay_h: np.ndarray  # (m-1,)
    t_end_h: float  # A_m = t_end_h
    v_min_kn: float
    v_max_kn: np.ndarray  # (m,)
    tangents: int
    shore_value_eur_per_h: np.ndarray  # (m-1,) w_i
    refine: bool = False
    ashore_min_h: float | None = None  # ε: when set, sum of the stays >= ε (row "ashore")

    def __post_init__(self) -> None:
        legs, stays = tuple(self.legs), tuple(self.stays)
        m = len(legs)
        if m < 1:
            raise ValueError("a schedule needs at least one leg")
        if len(stays) != m - 1:
            raise ValueError(f"{m} legs need {m - 1} stays, got {len(stays)}")
        object.__setattr__(self, "legs", legs)
        object.__setattr__(self, "stays", stays)
        for name in (
            "arr_lo_h",
            "arr_hi_h",
            "dep_lo_h",
            "dep_hi_h",
            "min_stay_h",
            "shore_value_eur_per_h",
        ):
            object.__setattr__(self, name, _frozen_array(getattr(self, name), name, (m - 1,)))
        object.__setattr__(self, "v_max_kn", _frozen_array(self.v_max_kn, "v_max_kn", (m,)))
        for name in ("eua_eur", "dep0_h", "t_end_h", "v_min_kn"):
            if not np.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite")
        if not (self.v_min_kn > 0.0 and np.all(self.v_max_kn > self.v_min_kn)):
            raise ValueError(f"need 0 < v_min < v_max, got {self.v_min_kn} and {self.v_max_kn}")
        if int(self.tangents) != self.tangents or self.tangents < 2:
            raise ValueError(f"tangents must be an integer >= 2, got {self.tangents}")
        if np.any(self.arr_lo_h > self.arr_hi_h) or np.any(self.dep_lo_h > self.dep_hi_h):
            raise ValueError("every window needs lo <= hi")
        if not all(np.isfinite(leg.nm) and leg.nm > 0.0 for leg in legs):
            raise ValueError("every leg needs a finite length > 0 nm")
        if not isinstance(self.refine, bool | np.bool_):
            raise ValueError(f"refine must be a bool, got {self.refine!r}")
        if self.ashore_min_h is not None:
            if not (np.isfinite(self.ashore_min_h) and self.ashore_min_h >= 0.0):
                raise ValueError(f"ashore_min_h must be finite and >= 0, got {self.ashore_min_h}")
            if m < 2:
                raise ValueError("ashore_min_h needs at least one call (2 legs)")


@dataclass(frozen=True, eq=False)
class Schedule:
    """HiGHS optimum: the hours, the LP fuel y_k and every row's marginal by name.

    `taus[k-1]` are the tangent points of leg k, row tan_k_j at taus[k-1][j-1]: the J grid,
    then the points the refinement added, in order. `solves` counts the LPs solved for it.
    """

    dep_h: np.ndarray  # (m,) D_0..D_{m-1}
    arr_h: np.ndarray  # (m,) A_1..A_m
    sail_h: np.ndarray  # (m,)
    v_kn: np.ndarray  # (m,) nm / sail_h
    fuel_lp_t: np.ndarray  # (m,) y_k
    objective_eur: float
    marginals: dict[str, float]  # every row name -> HiGHS marginal
    solve_s: float  # HiGHS time, summed over the solves
    taus: tuple[np.ndarray, ...]
    solves: int


@dataclass(frozen=True, eq=False)
class ScheduleCost:
    """A schedule's cost on the exact fuel curve, never the tangents."""

    v_kn: np.ndarray
    prop_fuel_t: np.ndarray  # (m,)
    hotel_sea_fuel_t: np.ndarray  # (m,)
    berth_fuel_t: np.ndarray  # (m-1,)
    leg_eur: np.ndarray  # (m,) fuel + ETS of propulsion and hotel at sea
    stay_eur: np.ndarray  # (m-1,)
    fuel_t: float
    co2_t: float
    fuel_eur: float
    ets_eur: float
    shore_value_eur: float
    total_eur: float  # leg_eur.sum() + stay_eur.sum() - shore_value_eur
    ashore_h: float


@dataclass(frozen=True)
class HourValue:
    """Value of one hour on one LP row (EUR/h): the HiGHS dual and two one-sided differences.

    The three fields share one sense per row, so the dual lies between plus and minus; with
    cost the LP objective re-solved after moving the row's parameter by ±δ:

    - ``stay_i``: cost of one more compulsory hour at call i (min stay s), >= 0;
      plus = (cost(s+δ) − cost(s))/δ, minus = (cost(s) − cost(s−δ))/δ.
    - ``t_end``: saving of one more cruise hour (A_m = T);
      plus = (cost(T) − cost(T+δ))/δ, minus = (cost(T−δ) − cost(T))/δ.
    - ``ashore``: cost of one more hour ashore in total (ε-constraint, Σ stays >= ε), the Pareto
      slope; plus = (cost(ε+δ) − cost(ε))/δ, minus = (cost(ε) − cost(ε−δ))/δ, NaN when ε−δ < 0.
    - window and speed rows (:func:`active_duals`): saving per hour of relaxing the row's rhs b,
      i.e. arr_hi/dep_hi one hour later, arr_lo/dep_lo one hour earlier, the v_max floor on t_k
      one hour lower, the v_min ceiling on t_k one hour higher;
      plus = (cost(b) − cost(b+δ))/δ (relaxed), minus = (cost(b−δ) − cost(b))/δ (tightened).

    dual = −marginal in every case. A difference whose re-solve is infeasible is NaN.
    """

    row: str
    dual_eur_per_h: float
    plus_eur_per_h: float  # re-solved with the parameter + δ
    minus_eur_per_h: float  # re-solved with the parameter − δ


def schedule_problem(
    legs: list[LegEconomics],
    stays: list[CallEconomics],
    pub_dep_h: np.ndarray,
    pub_arr_h: np.ndarray,
    *,
    eua_eur: float,
    window_tol_h: float,
    v_min_kn: float,
    v_max_kn: float,
    tangents: int = 12,
    refine: bool = False,
) -> ScheduleProblem:
    """M2-PL problem around a published timetable (pub_dep_h, pub_arr_h of shape (m,)).

    Calls 1..m-1 get the published hours ± `window_tol_h`, the published stay as minimum stay
    and w = 0; D_0 and A_m are the published first departure and last arrival. `refine` adds
    tangents at the optimum on top of the `tangents` grid (:func:`solve_schedule`).

    Raises:
        ValueError: on a negative or non-finite tolerance, timetables whose lengths differ from
            each other or from `legs`, 0 < v_min < v_max failing, or `tangents` < 2.
    """
    if not (np.isfinite(window_tol_h) and window_tol_h >= 0.0):
        raise ValueError(f"window_tol_h must be finite and >= 0, got {window_tol_h}")
    dep = np.asarray(pub_dep_h, dtype=float)
    arr = np.asarray(pub_arr_h, dtype=float)
    m = len(legs)
    if dep.shape != (m,) or arr.shape != (m,):
        raise ValueError(f"{m} legs need timetables of shape ({m},), got {dep.shape}, {arr.shape}")
    return ScheduleProblem(
        legs=tuple(legs),
        stays=tuple(stays),
        eua_eur=eua_eur,
        dep0_h=float(dep[0]),
        arr_lo_h=arr[:-1] - window_tol_h,
        arr_hi_h=arr[:-1] + window_tol_h,
        dep_lo_h=dep[1:] - window_tol_h,
        dep_hi_h=dep[1:] + window_tol_h,
        min_stay_h=dep[1:] - arr[:-1],
        t_end_h=float(arr[-1]),
        v_min_kn=v_min_kn,
        v_max_kn=np.full(m, v_max_kn, dtype=float),
        tangents=tangents,
        shore_value_eur_per_h=np.zeros(m - 1),
        refine=refine,
    )


def tangent_points(t_lo: float, t_hi: float, j: int) -> np.ndarray:
    """`j` geometric points on [t_lo, t_hi], both ends included (equal ratios, uniform error)."""
    if j < 2:
        raise ValueError(f"need at least 2 tangent points, got {j}")
    if not 0.0 < t_lo < t_hi:
        raise ValueError(f"need 0 < t_lo < t_hi, got {t_lo} and {t_hi}")
    return np.geomspace(t_lo, t_hi, int(j))


def _grid(prob: ScheduleProblem) -> tuple[np.ndarray, ...]:
    """The `tangents` geometric points of each leg on [d_k/v_max, d_k/v_min]."""
    return tuple(
        tangent_points(leg.nm / prob.v_max_kn[k], leg.nm / prob.v_min_kn, prob.tangents)
        for k, leg in enumerate(prob.legs)
    )


def _checked_taus(prob: ScheduleProblem, taus) -> tuple[np.ndarray, ...]:
    """Float copies of one 1-D array of finite points > 0 per leg; ValueError otherwise."""
    out = tuple(np.array(t, dtype=float) for t in taus)
    if len(out) != len(prob.legs):
        raise ValueError(
            f"{len(prob.legs)} legs need {len(prob.legs)} tangent sets, got {len(out)}"
        )
    for k, t in enumerate(out, start=1):
        if t.ndim != 1 or t.size < 1 or not np.all(np.isfinite(t) & (t > 0.0)):
            raise ValueError(f"leg {k} needs finite tangent points > 0, got {t}")
    return out


def _with_point(taus: np.ndarray, t: float) -> np.ndarray:
    """`taus` with `t` appended, unless a point already lies within _SAME_POINT_H of it."""
    if np.min(np.abs(taus - t)) <= _SAME_POINT_H:
        return taus
    return np.append(taus, t)


def _check_legs(prob: ScheduleProblem) -> None:
    """Raise ScheduleInfeasible for a leg whose own bounds no speed in [v_min, v_max] meets."""
    d_lo = np.concatenate([[prob.dep0_h], prob.dep_lo_h])
    d_hi = np.concatenate([[prob.dep0_h], prob.dep_hi_h])
    a_lo = np.concatenate([prob.arr_lo_h, [prob.t_end_h]])
    a_hi = np.concatenate([prob.arr_hi_h, [prob.t_end_h]])
    for k, leg in enumerate(prob.legs, start=1):
        longest, shortest = a_hi[k - 1] - d_lo[k - 1], a_lo[k - 1] - d_hi[k - 1]
        v_max = prob.v_max_kn[k - 1]
        fastest, slowest = leg.nm / v_max, leg.nm / prob.v_min_kn
        if fastest > longest + _EPS_H:
            raise ScheduleInfeasible(
                f"trajet {k} ({leg.a} → {leg.b}) : {leg.nm:.1f} nm demandent {fastest:.2f} h à "
                f"{v_max:g} kn, ses fenêtres en laissent au plus {longest:.2f} h"
            )
        if slowest < shortest - _EPS_H:
            raise ScheduleInfeasible(
                f"trajet {k} ({leg.a} → {leg.b}) : {leg.nm:.1f} nm prennent au plus "
                f"{slowest:.2f} h à {prob.v_min_kn:g} kn, ses fenêtres en imposent au moins "
                f"{shortest:.2f} h"
            )


@dataclass(frozen=True)
class ScheduleConflict:
    """A chain of schedule events whose constraints cannot all hold: `events` in order (the last
    constrains the first), `deficit_h` the hours missing to close the chain."""

    events: tuple[str, ...]
    deficit_h: float

    def message(self) -> str:
        """The conflict in French, for ScheduleInfeasible."""
        return (
            f"horaires incompatibles le long de {' → '.join(self.events)} : "
            f"il manque {self.deficit_h:.2f} h "
            "(fenêtres, escales minimales, vitesses limites et fin de croisière)"
        )


def schedule_conflict(prob: ScheduleProblem) -> ScheduleConflict | None:
    """The absorbing circuit of the difference constraints of M2-PL, None when they are feasible.

    Every row but the tangents reads x_v − x_u <= w, an arc (u, v, w) of a graph on T0, the
    departures D_k and the arrivals A_k (course Ch8): the windows have a solution iff that graph
    has no negative circuit, which Bellman-Ford finds from a super-source. Each weight gets
    _EPS_H of slack so that a circuit of exact zero is not absorbing.
    """
    m = len(prob.legs)
    t0, src = 0, 2 * m + 1

    def dep(k: int) -> int:  # D_k, k = 0..m-1
        return 1 + k

    def arr(k: int) -> int:  # A_k, k = 1..m
        return m + k

    labels = {t0: "T0"}
    for k in range(m):
        labels[dep(k)] = f"départ {prob.legs[k].a}"
        labels[arr(k + 1)] = f"arrivée {prob.legs[k].b}"
    raw = [
        (t0, dep(0), prob.dep0_h),
        (dep(0), t0, -prob.dep0_h),
        (t0, arr(m), prob.t_end_h),
        (arr(m), t0, -prob.t_end_h),
    ]
    for k, leg in enumerate(prob.legs, start=1):
        raw.append((arr(k), dep(k - 1), -leg.nm / prob.v_max_kn[k - 1]))
        raw.append((dep(k - 1), arr(k), leg.nm / prob.v_min_kn))
    for i in range(1, m):
        raw += [
            (t0, arr(i), prob.arr_hi_h[i - 1]),
            (arr(i), t0, -prob.arr_lo_h[i - 1]),
            (t0, dep(i), prob.dep_hi_h[i - 1]),
            (dep(i), t0, -prob.dep_lo_h[i - 1]),
            (dep(i), arr(i), -prob.min_stay_h[i - 1]),
        ]
    w = {(u, v): float(c) for u, v, c in raw}  # parallel arcs cannot occur: one row per pair
    arcs = [(u, v, c + _EPS_H) for (u, v), c in w.items()]
    arcs += [(src, v, 0.0) for v in range(src)]
    try:
        bellman_ford(src + 1, arcs, src)
    except NegativeCycle as exc:
        cyc = list(exc.cycle)
        if t0 in cyc:
            r = cyc.index(t0)
            cyc = cyc[r:] + cyc[:r]
        deficit = -sum(w[p] for p in zip(cyc, cyc[1:] + cyc[:1]))
        return ScheduleConflict(tuple(labels[v] for v in cyc), float(deficit))
    return None


class _Rows:
    """Named constraint rows over `n` variables: coefficients by index, then the rhs."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.rows: list[np.ndarray] = []
        self.rhs: list[float] = []
        self.names: list[str] = []

    def add(self, name: str, coefs: dict[int, float], rhs: float) -> None:
        row = np.zeros(self.n)
        for i, c in coefs.items():
            row[i] = c
        self.rows.append(row)
        self.rhs.append(float(rhs))
        self.names.append(name)

    def matrix(self, rhs_shift: dict[str, float]) -> tuple[np.ndarray, np.ndarray]:
        """Coefficients and rhs, with rhs_shift[name] added to the rhs of the row `name`."""
        b = np.array(self.rhs)
        for k, name in enumerate(self.names):
            b[k] += rhs_shift.get(name, 0.0)
        return np.array(self.rows).reshape(-1, self.n), b


def _columns(m: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Indices of D_0.., A_1.., t_1.., y_1.. in x."""
    d_ix, a_ix, t_ix, y_ix = (np.arange(m) + o * m for o in range(4))
    return d_ix, a_ix, t_ix, y_ix


def _lp(prob: ScheduleProblem, taus: tuple[np.ndarray, ...]) -> tuple[np.ndarray, _Rows, _Rows]:
    """Cost vector, equality rows and <= rows of the M2-PL LP of `prob`, with the tangents of
    leg k at taus[k-1]."""
    m = len(prob.legs)
    d_ix, a_ix, t_ix, y_ix = _columns(m)
    eq, ub = _Rows(4 * m), _Rows(4 * m)

    eq.add("dep_0", {d_ix[0]: 1.0}, prob.dep0_h)
    for k in range(1, m + 1):
        eq.add(f"leg_{k}", {a_ix[k - 1]: 1.0, d_ix[k - 1]: -1.0, t_ix[k - 1]: -1.0}, 0.0)
    eq.add("t_end", {a_ix[m - 1]: 1.0}, prob.t_end_h)

    for k, (leg, tk) in enumerate(zip(prob.legs, taus, strict=True), start=1):
        f = leg.prop_fuel_t(tk)
        df = -(leg.n_exp - 1.0) * f / tk
        for j, (tau, fj, dfj) in enumerate(zip(tk, f, df, strict=True), start=1):
            ub.add(f"tan_{k}_{j}", {t_ix[k - 1]: dfj, y_ix[k - 1]: -1.0}, dfj * tau - fj)
    for k, leg in enumerate(prob.legs, start=1):
        ub.add(f"vmax_{k}", {t_ix[k - 1]: -1.0}, -leg.nm / prob.v_max_kn[k - 1])
    for k, leg in enumerate(prob.legs, start=1):
        ub.add(f"vmin_{k}", {t_ix[k - 1]: 1.0}, leg.nm / prob.v_min_kn)
    calls = range(1, m)  # A_i = a_ix[i-1], D_i = d_ix[i]
    for i in calls:
        ub.add(f"arr_lo_{i}", {a_ix[i - 1]: -1.0}, -prob.arr_lo_h[i - 1])
    for i in calls:
        ub.add(f"arr_hi_{i}", {a_ix[i - 1]: 1.0}, prob.arr_hi_h[i - 1])
    for i in calls:
        ub.add(f"dep_lo_{i}", {d_ix[i]: -1.0}, -prob.dep_lo_h[i - 1])
    for i in calls:
        ub.add(f"dep_hi_{i}", {d_ix[i]: 1.0}, prob.dep_hi_h[i - 1])
    for i in calls:
        ub.add(f"stay_{i}", {a_ix[i - 1]: 1.0, d_ix[i]: -1.0}, -prob.min_stay_h[i - 1])
    if prob.ashore_min_h is not None:  # sum(A_i - D_i) <= -ε
        coefs = {a_ix[i - 1]: 1.0 for i in calls} | {d_ix[i]: -1.0 for i in calls}
        ub.add("ashore", coefs, -prob.ashore_min_h)

    c = np.zeros(4 * m)
    for k, leg in enumerate(prob.legs, start=1):
        c[y_ix[k - 1]] = leg.prop.cost_per_t(prob.eua_eur, leg.ets_factor)
        c[t_ix[k - 1]] = leg.hotel.cost_per_t(prob.eua_eur, leg.ets_factor) * leg.hotel_t_per_h
    for i in calls:
        stay = prob.stays[i - 1]
        c_i = stay.fuel.cost_per_t(prob.eua_eur, stay.ets_factor) * stay.hotel_t_per_h
        c_i -= prob.shore_value_eur_per_h[i - 1]
        c[d_ix[i]] += c_i
        c[a_ix[i - 1]] -= c_i
    return c, eq, ub


@dataclass(frozen=True, eq=False)
class LpMatrices:
    """The M2-PL LP in the form min c·x, a_ub x <= b_ub, a_eq x = b_eq, x >= 0, rows named."""

    c: np.ndarray
    a_ub: np.ndarray
    b_ub: np.ndarray
    a_eq: np.ndarray
    b_eq: np.ndarray
    ub_names: tuple[str, ...]
    eq_names: tuple[str, ...]


def lp_matrices(prob: ScheduleProblem, taus: tuple[np.ndarray, ...]) -> LpMatrices:
    """The LP of `prob` on the tangents `taus`, no rhs shift: what `_solve` hands to HiGHS."""
    c, eq, ub = _lp(prob, taus)
    a_eq, b_eq = eq.matrix({})
    a_ub, b_ub = ub.matrix({})
    return LpMatrices(c, a_ub, b_ub, a_eq, b_eq, tuple(ub.names), tuple(eq.names))


def solve_schedule(prob: ScheduleProblem, taus: tuple[np.ndarray, ...] | None = None) -> Schedule:
    """Cheapest schedule of `prob` on the tangent fuel curve (spec §4 M2-PL), by HiGHS.

    The tangents are the `prob.tangents` grid of each leg. With `prob.refine`, a tangent is
    then added at each leg's optimal sailing time t_k* (unless one lies within 1e-9 h) and the
    LP re-solved, until no t_k* moves by 1e-6 h or after 30 re-solves (the last one is kept).
    Given `taus` (one array of points per leg, as `Schedule.taus`), the LP uses exactly those,
    solved once.

    Raises:
        ScheduleInfeasible: when a leg cannot meet its own bounds (named with its hours), or
            HiGHS proves the LP infeasible.
        RuntimeError: on any other HiGHS failure.
        ValueError: when `taus` does not hold one set of finite points > 0 per leg.
    """
    _check_legs(prob)
    if taus is not None:
        return _solve(prob, {}, _checked_taus(prob, taus))
    taus = _grid(prob)
    sched = _solve(prob, {}, taus)
    if not prob.refine:
        return sched
    solves, solve_s = 1, sched.solve_s
    while solves <= _REFINE_ROUNDS:
        added = tuple(_with_point(tk, t) for tk, t in zip(taus, sched.sail_h, strict=True))
        if all(len(a) == len(tk) for a, tk in zip(added, taus, strict=True)):
            break
        nxt = _solve(prob, {}, added)
        solves, solve_s = solves + 1, solve_s + nxt.solve_s
        moved = float(np.max(np.abs(nxt.sail_h - sched.sail_h)))
        taus, sched = added, nxt
        if moved < _REFINE_TOL_H:
            break
    return replace(sched, solves=solves, solve_s=solve_s)


def _solve(
    prob: ScheduleProblem, rhs_shift: dict[str, float], taus: tuple[np.ndarray, ...]
) -> Schedule:
    """HiGHS optimum of the LP of `prob` on the tangents `taus`, with rhs_shift[name] added to
    the rhs b of row `name`.

    On infeasibility the message is diagnosed (:func:`schedule_conflict`, then the unreachable ε)
    only when `rhs_shift` is empty; a shifted probe (finite differences, whose caller drops the
    message) raises the plain "HiGHS : ..." fallback directly.
    """
    m = len(prob.legs)
    d_ix, a_ix, t_ix, y_ix = _columns(m)
    c, eq, ub = _lp(prob, taus)
    unknown = set(rhs_shift) - set(eq.names) - set(ub.names)
    if unknown:
        raise KeyError(f"no LP row named {sorted(unknown)}")
    a_eq, b_eq = eq.matrix(rhs_shift)
    a_ub, b_ub = ub.matrix(rhs_shift)
    t0 = time.perf_counter()
    res = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs")
    solve_s = time.perf_counter() - t0
    if res.status == 2:
        if not rhs_shift:
            conflict = schedule_conflict(prob)
            if conflict is not None:
                raise ScheduleInfeasible(conflict.message())
            if prob.ashore_min_h is not None:
                raise ScheduleInfeasible(
                    f"aucun horaire n'atteint {prob.ashore_min_h:.2f} h à terre "
                    f"(maximum {max_ashore_h(prob):.2f} h)"
                )
        raise ScheduleInfeasible(f"HiGHS : {res.message}")
    if res.status != 0:
        raise RuntimeError(f"HiGHS status {res.status}: {res.message}")

    x = res.x
    nm = np.array([leg.nm for leg in prob.legs])
    marginals = np.concatenate([res.eqlin.marginals, res.ineqlin.marginals])
    return Schedule(
        dep_h=x[d_ix],
        arr_h=x[a_ix],
        sail_h=x[t_ix],
        v_kn=nm / x[t_ix],
        fuel_lp_t=x[y_ix],
        objective_eur=float(res.fun),
        marginals={n: float(v) for n, v in zip(eq.names + ub.names, marginals, strict=True)},
        solve_s=solve_s,
        taus=taus,
        solves=1,
    )


def max_ashore_h(prob: ScheduleProblem) -> float:
    """Largest total hours ashore, Σ_i (D_i − A_i), under every row of `prob` but `ashore`.

    Solved by HiGHS on the tangent grid (the fuel rows do not involve the stays' hours).

    Raises:
        ScheduleInfeasible: like :func:`solve_schedule`, when the other rows have no solution.
        RuntimeError: on any other HiGHS failure.
    """
    prob = replace(prob, ashore_min_h=None)
    _check_legs(prob)
    m = len(prob.legs)
    d_ix, a_ix, _, _ = _columns(m)
    _, eq, ub = _lp(prob, _grid(prob))
    c = np.zeros(4 * m)
    c[d_ix[1:]], c[a_ix[: m - 1]] = -1.0, 1.0
    a_eq, b_eq = eq.matrix({})
    a_ub, b_ub = ub.matrix({})
    res = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs")
    if res.status == 2:
        conflict = schedule_conflict(prob)
        if conflict is not None:
            raise ScheduleInfeasible(conflict.message())
        raise ScheduleInfeasible(f"HiGHS : {res.message}")
    if res.status != 0:
        raise RuntimeError(f"HiGHS status {res.status}: {res.message}")
    return float(-res.fun)


def evaluate_schedule(
    prob: ScheduleProblem, *, dep_h: np.ndarray, arr_h: np.ndarray
) -> ScheduleCost:
    """Fuel, CO2, EUR and hours ashore of the schedule (dep_h, arr_h) on the exact fuel curve.

    Raises:
        ValueError: unless both arrays have shape (m,) and every sailing time is > 0.
    """
    m = len(prob.legs)
    dep = np.asarray(dep_h, dtype=float)
    arr = np.asarray(arr_h, dtype=float)
    if dep.shape != (m,) or arr.shape != (m,):
        raise ValueError(f"{m} legs need hours of shape ({m},), got {dep.shape}, {arr.shape}")
    sail = arr - dep
    if not np.all(sail > 0.0):
        raise ValueError(f"every sailing time must be > 0 h, got {sail}")
    stay_h = dep[1:] - arr[:-1]
    legs, stays = prob.legs, prob.stays
    leg_phi = np.array([leg.ets_factor for leg in legs])
    stay_phi = np.array([s.ets_factor for s in stays])
    prop = np.array([leg.prop_fuel_t(t) for leg, t in zip(legs, sail)])
    hotel = np.array([leg.hotel_t_per_h for leg in legs]) * sail
    berth = np.array([s.hotel_t_per_h for s in stays]) * stay_h
    burns = [
        _burn(prop, [leg.prop for leg in legs], leg_phi, prob.eua_eur),
        _burn(hotel, [leg.hotel for leg in legs], leg_phi, prob.eua_eur),
        _burn(berth, [s.fuel for s in stays], stay_phi, prob.eua_eur),
    ]
    (prop_eur, prop_ets, _), (hotel_eur, hotel_ets, _), (berth_eur, berth_ets, _) = burns
    leg_eur = prop_eur + prop_ets + hotel_eur + hotel_ets
    stay_eur = berth_eur + berth_ets
    shore_value = float(prob.shore_value_eur_per_h @ stay_h)
    return ScheduleCost(
        v_kn=np.array([leg.nm for leg in legs]) / sail,
        prop_fuel_t=prop,
        hotel_sea_fuel_t=hotel,
        berth_fuel_t=berth,
        leg_eur=leg_eur,
        stay_eur=stay_eur,
        fuel_t=float(prop.sum() + hotel.sum() + berth.sum()),
        co2_t=float(sum(co2.sum() for _, _, co2 in burns)),
        fuel_eur=float(sum(eur.sum() for eur, _, _ in burns)),
        ets_eur=float(sum(ets.sum() for _, ets, _ in burns)),
        shore_value_eur=shore_value,
        total_eur=float(leg_eur.sum() + stay_eur.sum() - shore_value),
        ashore_h=float(stay_h.sum()),
    )


def _burn(
    fuel: np.ndarray, mixes: list[FuelMix], phi: np.ndarray, eua_eur: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fuel EUR, ETS EUR and tCO2 of each element of `fuel` (t), burnt as `mixes`."""
    co2 = fuel * np.array([mix.cf for mix in mixes])
    return fuel * np.array([mix.eur_per_t for mix in mixes]), eua_eur * co2 * phi, co2


_ACTIVE_FAMILIES = ("arr_lo_", "arr_hi_", "dep_lo_", "dep_hi_", "vmax_", "vmin_")


def _check_delta(delta_h: float) -> None:
    """ValueError unless the finite-difference step is finite and > 0."""
    if not (np.isfinite(delta_h) and delta_h > 0.0):
        raise ValueError(f"delta_h must be finite and > 0, got {delta_h}")


def _cost_eur(
    prob: ScheduleProblem, rhs_shift: dict[str, float], taus: tuple[np.ndarray, ...]
) -> float:
    """LP objective of `prob` on the tangents `taus` with rhs_shift on its named rows; NaN when
    that LP is infeasible."""
    try:
        _check_legs(prob)
        return _solve(prob, rhs_shift, taus).objective_eur
    except ScheduleInfeasible:
        return float("nan")


def _stay_cost_eur(
    prob: ScheduleProblem, i: int, shift_h: float, taus: tuple[np.ndarray, ...]
) -> float:
    """LP objective with the minimum stay at call i moved by `shift_h`, NaN when infeasible."""
    min_stay = prob.min_stay_h.copy()
    min_stay[i - 1] += shift_h
    return _cost_eur(replace(prob, min_stay_h=min_stay), {}, taus)


def value_of_hour(prob: ScheduleProblem, sched: Schedule, delta_h: float = 1e-3) -> list[HourValue]:
    """Value of one more hour of each minimum stay, then of the cruise end (spec §9.2).

    `sched` is the optimum of `prob`. Each row carries the HiGHS dual (−marginal) and the two
    one-sided differences from re-solves with min_stay_h[i-1] or t_end_h moved by ±delta_h; the
    signs are in :class:`HourValue`. At a degenerate vertex the dual is one subgradient: it
    still lies between plus and minus, which then differ. Every re-solve uses the tangents of
    `sched` (`sched.taus`, never refined again), so the bracket is exact LP theory.

    Raises:
        ValueError: unless delta_h is finite and > 0.
    """
    _check_delta(delta_h)
    cost, d = sched.objective_eur, delta_h
    values = []
    for i in range(1, len(prob.legs)):
        up, down = (_stay_cost_eur(prob, i, s, sched.taus) for s in (d, -d))
        row = f"stay_{i}"
        values.append(HourValue(row, -sched.marginals[row], (up - cost) / d, (cost - down) / d))
    up, down = (_cost_eur(replace(prob, t_end_h=prob.t_end_h + s), {}, sched.taus) for s in (d, -d))
    values.append(HourValue("t_end", -sched.marginals["t_end"], (cost - up) / d, (down - cost) / d))
    if prob.ashore_min_h is not None:
        values.append(ashore_value(prob, sched, delta_h))
    return values


def ashore_value(prob: ScheduleProblem, sched: Schedule, delta_h: float = 1e-3) -> HourValue:
    """Cost of one more hour ashore in total: the slope of the Pareto front at ε (EUR/h).

    `sched` is the optimum of `prob` with `prob.ashore_min_h` = ε. dual = −marginal of the
    `ashore` row; plus and minus are the one-sided differences of the LP objective re-solved
    on `sched.taus` with ε ± delta_h (signs in :class:`HourValue`); minus is NaN when
    ε − delta_h < 0 or that re-solve is infeasible.

    Raises:
        ValueError: when `prob.ashore_min_h` is None, or delta_h is not finite and > 0.
    """
    if prob.ashore_min_h is None:
        raise ValueError("ashore_value needs a problem with ashore_min_h set")
    _check_delta(delta_h)
    cost, d = sched.objective_eur, delta_h
    up = _cost_eur(prob, {"ashore": -d}, sched.taus)  # row: Σ(A − D) <= −ε
    down = _cost_eur(prob, {"ashore": d}, sched.taus) if prob.ashore_min_h >= d else float("nan")
    return HourValue("ashore", -sched.marginals["ashore"], (up - cost) / d, (cost - down) / d)


def active_duals(
    prob: ScheduleProblem, sched: Schedule, tol: float = 1e-6, delta_h: float = 1e-3
) -> list[HourValue]:
    """Every binding window and speed row of `sched` (the optimum of `prob`), in LP row order.

    A <= row of the families arr_lo_, arr_hi_, dep_lo_, dep_hi_, vmax_ and vmin_ binds when
    |b − a·x| <= tol·max(1, |b|). Rows are chosen by slack, never by the size of the marginal:
    at a degenerate vertex a binding row can carry a zero marginal and still cost money when
    tightened. Each row is re-solved with its rhs b shifted by ±delta_h, so plus and minus are
    the one-sided derivatives of the objective with respect to b, in EUR saved per hour of
    relaxation (signs in :class:`HourValue`); minus is NaN where the tightened LP is infeasible.
    Every re-solve uses the tangents of `sched` (`sched.taus`).

    Raises:
        ValueError: unless tol >= 0 and delta_h is finite and > 0.
    """
    _check_delta(delta_h)
    if not tol >= 0.0:
        raise ValueError(f"tol must be >= 0, got {tol}")
    _, _, ub = _lp(prob, sched.taus)
    a_ub, b_ub = ub.matrix({})
    x = np.concatenate([sched.dep_h, sched.arr_h, sched.sail_h, sched.fuel_lp_t])
    cost, d = sched.objective_eur, delta_h
    rows = []
    for name, b, slack in zip(ub.names, b_ub, b_ub - a_ub @ x, strict=True):
        if name.startswith(_ACTIVE_FAMILIES) and abs(slack) <= tol * max(1.0, abs(b)):
            up, down = (_cost_eur(prob, {name: s}, sched.taus) for s in (d, -d))
            rows.append(HourValue(name, -sched.marginals[name], (cost - up) / d, (down - cost) / d))
    return rows
