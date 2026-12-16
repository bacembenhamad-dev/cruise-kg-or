"""M1 oracle — Bellman-Ford shortest paths as a dynamic programme (course Ch8)."""

from collections.abc import Sequence

import numpy as np


class NegativeCycle(ValueError):
    """Raised when an absorbing circuit (negative total weight) is reachable from the source.

    `cycle` lists the circuit's nodes in arc order, each once; the last connects back to the first.
    """

    cycle: list[int]


def bellman_ford(
    n: int, arcs: Sequence[tuple[int, int, float]], source: int
) -> tuple[np.ndarray, np.ndarray]:
    """Bellman-Ford shortest paths from `source`; arc weights may be negative (course Ch8).

    Dynamic programme: OPT(i, v) is the cheapest walk from `source` to v using at most i arcs,
    OPT(i, v) = min(OPT(i-1, v), min over arcs (u, v) of OPT(i-1, u) + w). Round i is computed
    from the previous round's array only. Without an absorbing circuit a shortest path has at
    most n-1 arcs, so OPT(n-1, .) is final; the loop stops early when a round changes nothing.
    If round n still improves a node, a reachable absorbing circuit exists and NegativeCycle
    is raised. P7 reuses this function on the time-expanded graph.

    Args:
        n: number of nodes (0..n-1).
        arcs: (u, v, w) triples.
        source: start node.

    Returns:
        (pi, pred) like `moore_dijkstra`: pi[v] is the shortest distance (inf if unreached),
        pred[v] the node before v on a shortest path (-1 for the source and unreached nodes).
    """
    pi = np.full(n, np.inf)
    pred = np.full(n, -1, dtype=np.int64)
    pi[source] = 0.0
    for i in range(1, n + 1):
        new_pi, new_pred = pi.copy(), pred.copy()
        improved = -1
        for u, v, w in arcs:
            if pi[u] + w < new_pi[v]:
                new_pi[v] = pi[u] + w
                new_pred[v] = u
                improved = v
        if improved < 0:
            return pi, pred
        pi, pred = new_pi, new_pred
        if i == n:
            # `improved` may only be downstream of the circuit: n pred steps land on it.
            node = improved
            for _ in range(n):
                node = int(pred[node])
            cycle, cur = [node], int(pred[node])
            while cur != node:
                cycle.append(cur)
                cur = int(pred[cur])
            exc = NegativeCycle(f"absorbing cycle reachable from {source}, through node {node}")
            exc.cycle = cycle[::-1]  # the walk follows pred, against the arcs
            raise exc
    return pi, pred
