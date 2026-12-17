"""Rank algorithm and shortest path on a graph without circuit (course Ch7).

The rank of a node is the round in which it loses all its predecessors when the nodes of rank
0, 1, ... are removed layer by layer; a node left over lies on or after a circuit. Relaxing the
nodes in increasing rank settles each one after all its predecessors, so one pass over the arcs
gives the exact shortest paths, negative arcs included, in O(n + m). Dijkstra does not apply
here: it assumes non-negative weights, and a negative stay arc (P7) breaks its settled-node
invariant. P7 uses this on the time-expanded schedule graph, which has no circuit by construction.
"""

from collections.abc import Sequence

import numpy as np


class Circuit(ValueError):
    """Raised when the graph has a circuit; `nodes` are the nodes left without a rank (sorted)."""

    nodes: list[int]


def _check(n: int, arcs: Sequence[tuple[int, int, float]]) -> None:
    if n < 1:
        raise ValueError(f"n must be at least 1, got {n}")
    for u, v, _ in arcs:
        if not (0 <= u < n and 0 <= v < n):
            raise ValueError(f"arc ({u}, {v}) has an endpoint outside 0..{n - 1}")


def _ranks(n: int, arcs: Sequence[tuple[int, int, float]]) -> tuple[list[int], list[list[int]]]:
    """Return (rank per node, nodes by rank); raise Circuit if some node never gets a rank."""
    out: list[list[int]] = [[] for _ in range(n)]
    indeg = [0] * n
    for u, v, _ in arcs:
        out[u].append(v)
        indeg[v] += 1
    layer = [v for v in range(n) if indeg[v] == 0]
    rank = [-1] * n
    layers: list[list[int]] = []
    while layer:
        for v in layer:
            rank[v] = len(layers)
        layers.append(layer)
        nxt = []
        for u in layer:
            for v in out[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    nxt.append(v)
        layer = nxt
    left = [v for v in range(n) if rank[v] < 0]
    if left:
        exc = Circuit(f"circuit: {len(left)} nodes never lose their predecessors")
        exc.nodes = left
        raise exc
    return rank, layers


def ranks(n: int, arcs: Sequence[tuple[int, int, float]]) -> np.ndarray:
    """Rank of every node (course Ch7): 0 for nodes without predecessor, then layer by layer.

    Args:
        n: number of nodes (0..n-1).
        arcs: (u, v, w) triples; weights are ignored, parallel arcs allowed.

    Returns:
        int64 array, rank[v] = r when v's predecessors all have a rank below r once ranks
        0..r-1 are removed.

    Raises:
        Circuit: some node never loses its predecessors.
        ValueError: n < 1 or an arc endpoint outside 0..n-1.
    """
    _check(n, arcs)
    return np.array(_ranks(n, arcs)[0], dtype=np.int64)


def rank_shortest_path(
    n: int, arcs: Sequence[tuple[int, int, float]], source: int
) -> tuple[np.ndarray, np.ndarray]:
    """Shortest paths from `source` on a graph without circuit, negative arcs allowed (Ch7).

    Nodes are relaxed in increasing rank, so every predecessor is final before its successors.
    Parallel arcs keep the cheapest.

    Args:
        n: number of nodes (0..n-1).
        arcs: (u, v, w) triples.
        source: start node.

    Returns:
        (pi, pred) like `bellman_ford`: pi[v] is the shortest distance (inf if unreached),
        pred[v] the node before v on a shortest path (-1 for the source and unreached nodes).

    Raises:
        Circuit: the graph has a circuit, reached from `source` or not.
        ValueError: n < 1, `source` or an arc endpoint outside 0..n-1.
    """
    _check(n, arcs)
    if not 0 <= source < n:
        raise ValueError(f"source {source} outside 0..{n - 1}")
    _, layers = _ranks(n, arcs)
    out: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    for u, v, w in arcs:
        out[u].append((v, w))
    inf = float("inf")
    pi = [inf] * n
    pred = [-1] * n
    pi[source] = 0.0
    for layer in layers:
        for u in layer:
            du = pi[u]
            if du == inf:
                continue
            for v, w in out[u]:
                if du + w < pi[v]:
                    pi[v] = du + w
                    pred[v] = u
    return np.array(pi), np.array(pred, dtype=np.int64)
