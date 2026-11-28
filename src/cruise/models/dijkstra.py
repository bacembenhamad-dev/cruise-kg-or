"""M1 — Moore-Dijkstra single-source shortest paths (course Ch7)."""

import heapq

import numpy as np


class NoRoute(ValueError):
    """Raised when the target cannot be reached from the source."""


def moore_dijkstra(
    adj: list[list[tuple[int, float]]], source: int, target: int | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Moore-Dijkstra shortest paths from `source`.

    Course precondition (Ch7): every arc weight is non-negative; a settled node's π is then
    final. A negative weight breaks that invariant, so it raises ValueError, but only on arcs
    the search actually scans (arcs out of nodes never settled, e.g. after an early stop on
    `target`, are not checked).

    Loop: pick the unsettled node x with the smallest π(x), mark it settled, and relax each
    arc (x, y, w): if π(x) + w < π(y), set π(y) = π(x) + w and pred(y) = x. The minimum is
    taken from a binary heap with lazy deletion: stale entries (x already settled, or a
    larger π than the current one) are skipped on pop.

    Args:
        adj: adj[u] = [(v, w), ...] arcs out of u (list both directions for undirected graphs).
        source: start node.
        target: if given, stop as soon as it is settled; nodes not settled by then keep
            tentative values (π may be finite for them but is not final).

    Returns:
        (pi, pred): pi[v] is the shortest distance (inf if not reached), pred[v] the node
        before v on a shortest path (-1 for the source and unreached nodes).
    """
    n = len(adj)
    pi = [float("inf")] * n
    pred = [-1] * n
    settled = [False] * n
    pi[source] = 0.0
    heap: list[tuple[float, int]] = [(0.0, source)]
    while heap:
        d, x = heapq.heappop(heap)
        if settled[x] or d > pi[x]:
            continue
        settled[x] = True
        if x == target:
            break
        for y, w in adj[x]:
            if w < 0:
                raise ValueError(
                    f"negative weight {w} on arc ({x}, {y}): Moore-Dijkstra needs w >= 0"
                )
            if settled[y]:
                continue
            if d + w < pi[y]:
                pi[y] = d + w
                pred[y] = x
                heapq.heappush(heap, (pi[y], y))
    return np.array(pi), np.array(pred, dtype=np.int64)


def shortest_path(
    adj: list[list[tuple[int, float]]], source: int, target: int
) -> tuple[float, list[int]]:
    """Shortest distance and node path from `source` to `target`; raises NoRoute if unreachable."""
    pi, pred = moore_dijkstra(adj, source, target)
    if np.isinf(pi[target]):
        raise NoRoute(f"no route from node {source} to node {target}")
    path = [target]
    while path[-1] != source:
        path.append(int(pred[path[-1]]))
    return float(pi[target]), path[::-1]
