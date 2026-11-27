import networkx as nx
import numpy as np
import pytest

from cruise.models.floyd import floyd_warshall


@pytest.mark.unit
def test_floyd_matches_networkx_on_random_graphs():
    rng = np.random.default_rng(0)
    for _ in range(50):
        n = int(rng.integers(3, 12))
        edges = [
            (i, j, float(rng.uniform(1, 50)))
            for i in range(n)
            for j in range(n)
            if i != j and rng.random() < 0.4
        ]
        d, _ = floyd_warshall(n, edges)
        g = nx.DiGraph()
        g.add_nodes_from(range(n))
        g.add_weighted_edges_from(edges)
        ref = nx.floyd_warshall_numpy(g, nodelist=range(n))
        np.testing.assert_allclose(d, ref)


@pytest.mark.unit
def test_successors_rebuild_the_shortest_path():
    # 0 -> 1 -> 2 is shorter than the direct arc 0 -> 2
    d, succ = floyd_warshall(3, [(0, 1, 1.0), (1, 2, 1.0), (0, 2, 5.0)])
    assert d[0, 2] == 2.0
    assert succ[0, 2] == 1 and succ[1, 2] == 2


@pytest.mark.unit
def test_unreachable_is_inf_with_no_successor():
    d, succ = floyd_warshall(2, [(0, 1, 3.0)])
    assert np.isinf(d[1, 0]) and succ[1, 0] == -1
