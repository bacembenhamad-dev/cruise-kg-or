"""Ranks and shortest path without circuit (course Ch7) against networkx and Bellman-Ford."""

import networkx as nx
import numpy as np
import pytest

from cruise.models.bellman_ford import bellman_ford
from cruise.models.ranks import Circuit, rank_shortest_path, ranks


def _random_dag(rng, n=30, m=120):
    order = rng.permutation(n)
    arcs = []
    for _ in range(m):
        i, j = sorted(rng.choice(n, size=2, replace=False))
        arcs.append((int(order[i]), int(order[j]), float(rng.uniform(-10, 10))))
    return arcs


def _assert_pred_paths_cost_pi(arcs, src, pi, pred):
    cheapest = {}
    for u, v, w in arcs:
        cheapest[(u, v)] = min(w, cheapest.get((u, v), np.inf))
    assert pred[src] == -1
    for v in np.flatnonzero(np.isfinite(pi)):
        cost, cur = 0.0, int(v)
        while cur != src:
            p = int(pred[cur])
            cost += cheapest[(p, cur)]
            cur = p
        assert cost == pytest.approx(pi[v], rel=1e-12, abs=1e-12)


@pytest.mark.unit
def test_ranks_are_networkx_generations():
    rng = np.random.default_rng(20261217)
    for _ in range(50):
        arcs = _random_dag(rng)
        g = nx.MultiDiGraph()
        g.add_nodes_from(range(30))
        g.add_weighted_edges_from(arcs)
        r = ranks(30, arcs)
        for level, nodes in enumerate(nx.topological_generations(g)):
            assert set(np.flatnonzero(r == level)) == set(nodes)


@pytest.mark.unit
def test_rank_shortest_path_matches_bellman_ford_with_negative_arcs():
    rng = np.random.default_rng(20261217)
    negative = 0
    for _ in range(50):
        arcs = _random_dag(rng)
        negative += sum(w < 0 for _, _, w in arcs)
        src = arcs[0][0]
        pi, pred = rank_shortest_path(30, arcs, src)
        np.testing.assert_allclose(pi, bellman_ford(30, arcs, src)[0], rtol=1e-12, atol=1e-12)
        g = nx.MultiDiGraph()
        g.add_weighted_edges_from(arcs)
        for v, d in nx.single_source_bellman_ford_path_length(g, src).items():
            assert pi[v] == pytest.approx(d, rel=1e-12, abs=1e-12)
        _assert_pred_paths_cost_pi(arcs, src, pi, pred)
    assert negative > 0


@pytest.mark.unit
def test_circuit_is_reported():
    with pytest.raises(Circuit) as err:
        rank_shortest_path(4, [(0, 1, 1.0), (1, 2, -1.0), (2, 1, 1.0), (2, 3, 1.0)], 0)
    assert err.value.nodes == [1, 2, 3]


@pytest.mark.unit
def test_unreached_nodes_stay_at_infinity():
    pi, pred = rank_shortest_path(3, [(1, 2, -5.0)], 0)
    assert pi[0] == 0.0 and np.isinf(pi[1:]).all() and list(pred) == [-1, -1, -1]


@pytest.mark.unit
@pytest.mark.parametrize("n, arcs, src", [(0, [], 0), (2, [], 2), (2, [(0, 2, 1.0)], 0)])
def test_bad_inputs_raise(n, arcs, src):
    with pytest.raises(ValueError):
        rank_shortest_path(n, arcs, src)
