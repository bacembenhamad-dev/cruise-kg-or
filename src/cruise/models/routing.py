"""Directed leg router: arcs of the sea graph, KG-driven no-go and open-loop-ban zones."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import shapely

from cruise.data.sea_graph import SeaGraph, edge_lines, lane_mask, route_edge_mask
from cruise.data.seed_files import SeedError
from cruise.data.zones import Zone

RULES = ("no_go", "open_loop_ban")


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
