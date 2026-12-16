"""Bellman-Ford (course Ch8) against networkx and Moore-Dijkstra."""

import networkx as nx
import numpy as np
import pytest

from cruise.models.bellman_ford import NegativeCycle, bellman_ford
from cruise.models.dijkstra import moore_dijkstra


def _random_arcs(rng, n, shift=None):
    return [
        (i, j, float(rng.uniform(1, 50) + (0 if shift is None else shift[i] - shift[j])))
        for i in range(n)
        for j in range(n)
        if i != j and rng.random() < 0.3
    ]


@pytest.mark.unit
def test_bellman_ford_matches_networkx_with_negative_arcs():
    rng, negatives = np.random.default_rng(2), 0
    for _ in range(50):
        n = int(rng.integers(3, 30))
        arcs = _random_arcs(rng, n, shift=rng.uniform(0, 30, n))  # potentials: no negative cycle
        negatives += sum(w < 0 for *_, w in arcs)
        pi, _ = bellman_ford(n, arcs, 0)
        g = nx.DiGraph()
        g.add_nodes_from(range(n))
        g.add_weighted_edges_from(arcs)
        ref = nx.single_source_bellman_ford_path_length(g, 0)
        assert all(pi[v] == pytest.approx(ref.get(v, np.inf)) for v in range(n))
    assert negatives > 0


@pytest.mark.unit
def test_bellman_ford_equals_moore_dijkstra_on_non_negative_graphs():  # spec §4 M1 oracle
    rng = np.random.default_rng(3)
    for _ in range(50):
        n = int(rng.integers(3, 30))
        arcs = _random_arcs(rng, n)
        adj = [[] for _ in range(n)]
        for i, j, w in arcs:
            adj[i].append((j, w))
        assert moore_dijkstra(adj, 0)[0] == pytest.approx(bellman_ford(n, arcs, 0)[0])


@pytest.mark.unit
def test_absorbing_circuit_is_detected_only_when_reachable():
    with pytest.raises(NegativeCycle, match="cycle"):
        bellman_ford(4, [(0, 1, 1.0), (1, 2, -2.0), (2, 3, 1.0), (3, 1, -1.0)], 0)
    pi, _ = bellman_ford(3, [(1, 2, -1.0), (2, 1, -1.0)], 0)
    assert pi[0] == 0
    assert np.isinf(pi[1:]).all()


@pytest.mark.unit
def test_bellman_ford_predecessors_and_unreached():
    pi, pred = bellman_ford(3, [(0, 1, 2.0), (1, 2, -1.0), (0, 2, 3.0)], 0)
    assert pi.tolist() == [0.0, 2.0, 1.0]
    assert pred.tolist() == [-1, 0, 1]
    pi, pred = bellman_ford(2, [], 0)
    assert np.isinf(pi[1])
    assert pred[1] == -1


@pytest.mark.unit
def test_negative_cycle_reports_its_nodes():
    arcs = [(0, 1, 1.0), (1, 2, -3.0), (2, 1, 1.0), (2, 3, 1.0)]
    with pytest.raises(NegativeCycle) as exc:
        bellman_ford(4, arcs, 0)
    cyc = exc.value.cycle
    w = {(u, v): c for u, v, c in arcs}
    pairs = list(zip(cyc, cyc[1:] + cyc[:1]))
    assert set(cyc) == {1, 2} and all(p in w for p in pairs) and sum(w[p] for p in pairs) < 0
