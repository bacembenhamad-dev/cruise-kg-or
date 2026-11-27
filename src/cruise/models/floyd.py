"""M0 — Floyd-Warshall all-pairs shortest paths (course Ch8)."""

import numpy as np


def floyd_warshall(n: int, edges: list[tuple[int, int, float]]) -> tuple[np.ndarray, np.ndarray]:
    """All-pairs shortest paths on a directed graph with non-negative weights.

    Recurrence: d_r(i, j) = min(d_{r-1}(i, j), d_{r-1}(i, r) + d_{r-1}(r, j)).

    Args:
        n: number of nodes, labelled 0..n-1.
        edges: (i, j, w) arcs; parallel arcs keep the lightest.

    Returns:
        (d, succ): d[i, j] is the shortest distance (inf if unreachable); succ[i, j] is the
        node after i on a shortest i -> j path (-1 if unreachable, i on the diagonal).
    """
    d = np.full((n, n), np.inf)
    np.fill_diagonal(d, 0.0)
    succ = np.full((n, n), -1, dtype=int)
    np.fill_diagonal(succ, np.arange(n))
    for i, j, w in edges:
        if w < d[i, j]:
            d[i, j], succ[i, j] = w, j
    for r in range(n):
        via = d[:, r, None] + d[None, r, :]
        better = via < d
        d = np.where(better, via, d)
        succ = np.where(better, succ[:, r, None], succ)
    return d, succ
