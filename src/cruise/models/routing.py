"""Directed leg router: arcs of the sea graph, KG-driven no-go and open-loop-ban zones, and
M1 weather routing of one leg (Moore-Dijkstra passes to a passage-time fixed point)."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString

from cruise.data.geo import haversine_nm_vec
from cruise.data.sea_graph import SeaGraph, edge_lines, lane_mask, route_edge_mask
from cruise.data.seed_files import SeedError
from cruise.data.zones import Zone
from cruise.models.arc_cost import CostModel, arc_cost_eur, co2_t, fuel_t
from cruise.models.dijkstra import NoRoute, moore_dijkstra
from cruise.models.legs import LegSpec
from cruise.weather.sampling import GraphWeather, arc_weather
from cruise.weather.snapshot import SnapshotError, WeatherSnapshot

RULES = ("no_go", "open_loop_ban")
_H = np.timedelta64(1, "h")


@dataclass(frozen=True)
class RoutingContext:
    """Zones a route must avoid (`no_go`) and zones where open-loop scrubbers are banned."""

    no_go: tuple[Zone, ...] = ()
    open_loop_ban: tuple[Zone, ...] = ()


def routing_context(rules: pd.DataFrame, zones: dict[str, Zone]) -> RoutingContext:
    """Turn the KG rule rows (`zone_id, regulation_id, rule`) into a RoutingContext.

    Raises:
        SeedError: naming a zone id missing from `zones` or a rule not in `RULES`.
    """
    picked: dict[str, list[Zone]] = {r: [] for r in RULES}
    for row in rules.itertuples(index=False):
        if row.rule not in RULES:
            raise SeedError(f"unknown routing rule {row.rule!r} (regulation {row.regulation_id})")
        if row.zone_id not in zones:
            raise SeedError(f"unknown zone {row.zone_id!r} (regulation {row.regulation_id})")
        picked[row.rule].append(zones[row.zone_id])
    return RoutingContext(tuple(picked["no_go"]), tuple(picked["open_loop_ban"]))


class LegRouter:
    """Both directions of every sea-graph edge as arcs, plus the per-leg arc mask.

    Arc j < m is edge j from `edges[j, 0]` to `edges[j, 1]`; arc m + j is the same edge back.
    """

    def __init__(self, graph: SeaGraph, ctx: RoutingContext) -> None:
        self.graph, self.ctx = graph, ctx
        m = len(graph.edges)
        self.tails = np.concatenate([graph.edges[:, 0], graph.edges[:, 1]])
        self.heads = np.concatenate([graph.edges[:, 1], graph.edges[:, 0]])
        self.arc_edge = np.concatenate([np.arange(m), np.arange(m)])
        self.arc_nm = graph.nm[self.arc_edge]
        self.lane_keep = lane_mask(graph, ctx.no_go)
        lines = edge_lines(graph)
        edge_banned = np.zeros(m, dtype=bool)
        for zone in ctx.open_loop_ban:
            edge_banned |= shapely.intersects(zone.geometry, lines)
        self.compliant = edge_banned[self.arc_edge]
        self.arc_id = {
            (int(t), int(h)): j
            for j, (t, h) in reversed(list(enumerate(zip(self.tails, self.heads, strict=True))))
        }

    def arc_mask(self, a: str, b: str) -> np.ndarray:
        """Arcs a route from port `a` to port `b` may use: lanes off the no-go zones plus
        the access links of `a` and `b` only."""
        ends = (self.graph.index[a], self.graph.index[b])
        return route_edge_mask(self.graph, self.lane_keep, ends)[self.arc_edge]


@dataclass(frozen=True, eq=False)
class LegRoute:
    """One routed leg: its node path, the realised passage hour at each node and its totals.

    Every total is over the route arcs, with each arc's weather read at the realised hour of
    its tail. `max_hs_m` / `max_wind_kn` ignore missing values (NaN only when every route arc
    is unknown); `nm_unknown` sums the arcs whose Hs or wind is missing. `cost_eur` is the
    routing objective, comfort included; `cost_eur - comfort_eur` is fuel plus ETS.

    Pruning uses the estimated hours of the last pass, so a route with `converged=False` may
    exceed `h_max_m` or `w_max_kn` at its realised hours. `within_limits` is
    `max_hs_m <= h_max_m and max_wind_kn <= w_max_kn` at the realised hours; a NaN maximum
    gives False, because missing weather never reads as safe.
    """

    a: str
    b: str
    path: tuple[int, ...]
    line: LineString  # (lon, lat)
    nm: float
    t_dep_h: float
    v_kn: float
    node_hours: np.ndarray
    eta_h: float
    fuel_t: float
    co2_t: float
    cost_eur: float
    max_hs_m: float
    max_wind_kn: float
    exposure_h: float
    nm_unknown: float
    passes: int
    converged: bool
    within_limits: bool
    arc_nm: np.ndarray  # route arcs in path order, with Hs at the realised hours (NaN: unknown)
    arc_hs: np.ndarray
    arc_compliant: np.ndarray
    comfort_eur: float  # the comfort part of cost_eur: lambda_C * exposure_h


def _window(snap: WeatherSnapshot) -> str:
    """The snapshot's hours as 'hours a to b from T0'."""
    first, last = ((snap.times[[0, -1]] - np.datetime64(snap.replay_t0, "h")) / _H).tolist()
    return f"hours {first:g} to {last:g} from T0"


def _adjacency(
    n: int, tails: np.ndarray, heads: np.ndarray, w: np.ndarray
) -> list[list[tuple[int, float]]]:
    adj: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    for t, h, c in zip(tails.tolist(), heads.tolist(), w.tolist(), strict=True):
        adj[t].append((h, c))
    return adj


def _tree_nm(router: LegRouter, pred: np.ndarray, source: int) -> np.ndarray:
    """nm from `source` along the shortest-path tree `pred` (inf where unreached).

    Walks the tree down from the root, so it needs no ordering of the nodes by π."""
    children: list[list[int]] = [[] for _ in range(len(pred))]
    for x, p in enumerate(pred.tolist()):
        if p >= 0:
            children[p].append(x)
    s = [float("inf")] * len(pred)
    s[source] = 0.0
    stack = [source]
    while stack:
        u = stack.pop()
        for x in children[u]:
            s[x] = s[u] + float(router.arc_nm[router.arc_id[(u, x)]])
            stack.append(x)
    return np.array(s)


def _pred_path(pred: np.ndarray, source: int, target: int) -> list[int]:
    path = [target]
    while path[-1] != source:
        path.append(int(pred[path[-1]]))
    return path[::-1]


def _same_weather(
    gw: GraphWeather, tails: np.ndarray, heads: np.ndarray, est: np.ndarray, real: np.ndarray
) -> bool:
    """True when (Hs, wind) of every arc is the same at the estimated and realised hours."""
    at_est = arc_weather(gw, tails, heads, est)[:2]
    at_real = arc_weather(gw, tails, heads, real)[:2]
    return all(np.array_equal(x, y, equal_nan=True) for x, y in zip(at_est, at_real, strict=True))


def _route_totals(
    cm: CostModel,
    nm: np.ndarray,
    compliant: np.ndarray,
    hs: np.ndarray,
    wind: np.ndarray,
    v_kn: float,
    ets_factor: float,
) -> dict[str, float]:
    fuel = fuel_t(cm, nm, v_kn, hs)
    with np.errstate(invalid="ignore"):
        rough = hs > cm.h_comf_m
    unknown = np.isnan(hs) | np.isnan(wind)
    return {
        "fuel_t": float(fuel.sum()),
        "co2_t": float(co2_t(cm, fuel, compliant).sum()),
        "cost_eur": float(arc_cost_eur(cm, nm, v_kn, hs, ets_factor, compliant).sum()),
        "comfort_eur": float(cm.lambda_comf_eur_per_h * (nm[rough] / v_kn).sum()),
        "max_hs_m": float(np.fmax.reduce(hs)),
        "max_wind_kn": float(np.fmax.reduce(wind)),
        "exposure_h": float((nm[rough] / v_kn).sum()),
        "nm_unknown": float(nm[unknown].sum()),
    }


def _check_inputs(t_dep_h: float, v_kn: float, h_max_m: float, w_max_kn: float) -> None:
    if not np.isfinite(t_dep_h):
        raise ValueError(f"t_dep_h must be finite, got {t_dep_h}")
    if not (np.isfinite(v_kn) and v_kn > 0):
        raise ValueError(f"v_kn must be finite and > 0, got {v_kn}")
    if not (np.isfinite(h_max_m) and h_max_m > 0):
        raise ValueError(f"h_max_m must be finite and > 0, got {h_max_m}")
    if not (np.isfinite(w_max_kn) and w_max_kn > 0):
        raise ValueError(f"w_max_kn must be finite and > 0, got {w_max_kn}")


def _leg_route(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    a: str,
    b: str,
    path: list[int],
    node_hours: np.ndarray,
    *,
    passes: int,
    converged: bool,
    t_dep_h: float,
    v_kn: float,
    ets_factor: float,
    h_max_m: float,
    w_max_kn: float,
) -> LegRoute:
    """Weather, totals and limits of the path `path` passed at `node_hours` (one per node)."""
    g = router.graph
    arcs = np.array([router.arc_id[uv] for uv in zip(path[:-1], path[1:], strict=True)])
    rt, rh = router.tails[arcs], router.heads[arcs]
    hs, wind, outside = arc_weather(gw, rt, rh, node_hours[:-1])
    if outside.any():
        raise SnapshotError(
            f"route {a} -> {b} passes hour {node_hours[:-1][outside][0]:.2f} from T0, outside "
            f"the weather window of scenario {gw.snap.scenario_id} ({_window(gw.snap)})"
        )
    nm = router.arc_nm[arcs]
    total_nm = float(nm.sum())
    totals = _route_totals(cm, nm, router.compliant[arcs], hs, wind, v_kn, ets_factor)
    return LegRoute(
        a=a,
        b=b,
        path=tuple(path),
        line=LineString(np.column_stack([g.lon[path], g.lat[path]])),
        nm=total_nm,
        t_dep_h=t_dep_h,
        v_kn=v_kn,
        node_hours=node_hours,
        eta_h=t_dep_h + total_nm / v_kn,
        **totals,
        arc_nm=nm,
        arc_hs=hs,
        arc_compliant=router.compliant[arcs],
        passes=passes,
        converged=converged,
        within_limits=bool(totals["max_hs_m"] <= h_max_m and totals["max_wind_kn"] <= w_max_kn),
    )


def route_leg(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    a: str,
    b: str,
    *,
    t_dep_h: float,
    v_kn: float,
    ets_factor: float,
    h_max_m: float,
    w_max_kn: float,
    max_passes: int = 3,
) -> LegRoute:
    """M1: route of the leg `a` -> `b` (fuel + EU ETS + comfort) in the weather `gw`, cheapest
    under weights frozen at the estimated passage hours: a fixed point of static-weight passes,
    not a time-dependent optimum (no global optimum guaranteed, spec §3).

    Each arc's weather is read at the hour the ship passes its tail. Arcs with Hs > `h_max_m`
    or wind > `w_max_kn` are pruned; arcs with missing weather are kept. Each pass is a
    static-weight Moore-Dijkstra (course Ch7) over the kept arcs of `router.arc_mask(a, b)`,
    weighted at the passage hours estimated before the pass, so the Ch7 proof holds per pass.
    Pass 1 estimates the hours from the great circle out of `a`; each later pass from the nm
    along the previous pass's shortest-path tree. The fixed point is reached when the route
    arcs' (Hs, wind) at the estimated hours equal those at the realised hours (NaN-equal).
    After `max_passes` without it, the last pass's route is returned with `converged=False`;
    it may then break the limits at its realised hours, which `within_limits` reports.

    Hours count from the snapshot's T0. Exploration arcs off the route may read clipped hours,
    except when they decide the outcome: see SnapshotError.

    Raises:
        ValueError: `a == b`, a non-finite `t_dep_h`, a `v_kn` not finite and > 0, an
            `h_max_m` or `w_max_kn` not finite and > 0, or `max_passes < 1`.
        NoRoute: no route under the arcs pruned at the estimated hours of some pass. This is
            not a proof of infeasibility: a later-arriving detour may exist.
        SnapshotError: a route arc's realised hour is outside the weather window, or a pass
            reaches no route while some pruned arc was read at a clipped hour.
    """
    if a == b:
        raise ValueError(f"a leg needs two different ports, got {a} -> {b}")
    _check_inputs(t_dep_h, v_kn, h_max_m, w_max_kn)
    if max_passes < 1:
        raise ValueError(f"max_passes must be >= 1, got {max_passes}")

    g, sid = router.graph, gw.snap.scenario_id
    ia, ib = g.index[a], g.index[b]
    use = np.flatnonzero(router.arc_mask(a, b))
    tails, heads = router.tails[use], router.heads[use]
    arc_nm, compliant = router.arc_nm[use], router.compliant[use]
    tau = t_dep_h + haversine_nm_vec(g.lat[ia], g.lon[ia], g.lat, g.lon) / v_kn

    for p in range(1, max_passes + 1):
        hs, wind, outside = arc_weather(gw, tails, heads, tau[tails])
        with np.errstate(invalid="ignore"):
            keep = ~(hs > h_max_m) & ~(wind > w_max_kn)
        w = arc_cost_eur(cm, arc_nm[keep], v_kn, hs[keep], ets_factor, compliant[keep])
        pi, pred = moore_dijkstra(_adjacency(len(g.ids), tails[keep], heads[keep], w), ia)
        if np.isinf(pi[ib]):
            clipped = ~keep & outside
            if clipped.any():
                raise SnapshotError(
                    f"leg {a} -> {b}: pass {p} finds no route while arcs read at hour "
                    f"{tau[tails][clipped].min():.2f} from T0 are pruned, outside the weather "
                    f"window of scenario {sid} ({_window(gw.snap)}); NoRoute cannot be decided"
                )
            raise NoRoute(
                f"aucune route {a} → {b} dans le scénario {sid} avec Hs ≤ {h_max_m} m "
                f"et vent ≤ {w_max_kn} kn (passe M1 {p})"
            )
        s = _tree_nm(router, pred, ia)
        path = _pred_path(pred, ia, ib)
        arcs = np.array([router.arc_id[uv] for uv in zip(path[:-1], path[1:], strict=True)])
        rt, rh = router.tails[arcs], router.heads[arcs]
        real = t_dep_h + s / v_kn
        converged = _same_weather(gw, rt, rh, tau[rt], real[rt])
        if converged:
            break
        tau = np.where(np.isfinite(s), real, tau)

    return _leg_route(
        router,
        gw,
        cm,
        a,
        b,
        path,
        real[path],
        passes=p,
        converged=converged,
        t_dep_h=t_dep_h,
        v_kn=v_kn,
        ets_factor=ets_factor,
        h_max_m=h_max_m,
        w_max_kn=w_max_kn,
    )


def retime_route(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    route: LegRoute,
    *,
    t_dep_h: float,
    v_kn: float,
    ets_factor: float,
    h_max_m: float,
    w_max_kn: float,
) -> LegRoute:
    """The path of `route` flown at a new departure hour and speed: node hours are `t_dep_h`
    plus the nm along the path over `v_kn`, and weather and totals are re-read at those hours
    as in `route_leg`. `passes` and `converged` are copied from `route`.

    Raises:
        ValueError: a non-finite `t_dep_h`, a `v_kn`, `h_max_m` or `w_max_kn` not finite and > 0.
        SnapshotError: a route arc's hour is outside the weather window.
    """
    _check_inputs(t_dep_h, v_kn, h_max_m, w_max_kn)
    arcs = [router.arc_id[uv] for uv in zip(route.path[:-1], route.path[1:], strict=True)]
    node_hours = t_dep_h + np.concatenate([[0.0], np.cumsum(router.arc_nm[arcs])]) / v_kn
    return _leg_route(
        router,
        gw,
        cm,
        route.a,
        route.b,
        list(route.path),
        node_hours,
        passes=route.passes,
        converged=route.converged,
        t_dep_h=t_dep_h,
        v_kn=v_kn,
        ets_factor=ets_factor,
        h_max_m=h_max_m,
        w_max_kn=w_max_kn,
    )


def route_itinerary(
    router: LegRouter,
    gw: GraphWeather,
    cm: CostModel,
    legs: list[LegSpec],
    ets: dict[int, float],
    *,
    h_max_m: float,
    w_max_kn: float,
    max_passes: int = 3,
) -> list[LegRoute]:
    """M1 over the whole cruise: `route_leg` for each leg at its own departure hour and speed.

    Raises:
        ValueError: `ets` lacks a leg (checked before any routing), or `route_leg` rejects a leg.
        NoRoute, SnapshotError: propagated from `route_leg`.
    """
    for leg in legs:
        if leg.seq not in ets:
            raise ValueError(f"no ETS factor for leg {leg.seq}")
    return [
        route_leg(
            router,
            gw,
            cm,
            leg.a,
            leg.b,
            t_dep_h=leg.t_dep_h,
            v_kn=leg.v_kn,
            ets_factor=ets[leg.seq],
            h_max_m=h_max_m,
            w_max_kn=w_max_kn,
            max_passes=max_passes,
        )
        for leg in legs
    ]
