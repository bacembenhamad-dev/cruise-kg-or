import networkx as nx
import numpy as np
import pytest

from cruise.models.dijkstra import NoRoute, moore_dijkstra, shortest_path


@pytest.mark.unit
def test_dijkstra_matches_networkx_on_random_graphs():
    rng = np.random.default_rng(1)
    for _ in range(50):
        n = int(rng.integers(3, 30))
        edges = [
            (i, j, float(rng.uniform(1, 50)))
            for i in range(n)
            for j in range(n)
            if i != j and rng.random() < 0.3
        ]
        adj = [[] for _ in range(n)]
        for i, j, w in edges:
            adj[i].append((j, w))
        pi, _ = moore_dijkstra(adj, 0)
        g = nx.DiGraph()
        g.add_nodes_from(range(n))
        g.add_weighted_edges_from(edges)
        ref = nx.single_source_dijkstra_path_length(g, 0)
        assert all(pi[v] == pytest.approx(ref.get(v, np.inf)) for v in range(n))


@pytest.mark.unit
def test_path_weights_sum_to_pi():
    adj = [[(1, 1.0), (2, 5.0)], [(2, 1.0)], []]
    d, path = shortest_path(adj, 0, 2)
    assert (d, path) == (2.0, [0, 1, 2])


@pytest.mark.unit
def test_no_route_and_negative_weight():
    with pytest.raises(NoRoute):
        shortest_path([[], []], 0, 1)
    with pytest.raises(ValueError):
        moore_dijkstra([[(1, -1.0)], []], 0)


@pytest.mark.unit
def test_target_stops_the_search_and_keeps_its_distance_exact():
    # chain 0-1-2-3 plus a far node 4: with target=1, node 3 must stay unsettled (inf)
    adj = [[(1, 1.0)], [(2, 1.0)], [(3, 1.0)], [(4, 1.0)], []]
    pi, pred = moore_dijkstra(adj, 0, target=1)
    assert pi[1] == 1.0 and pred[1] == 0
    assert np.isinf(pi[3]) and pred[3] == -1


@pytest.mark.unit
def test_source_equals_target_and_predecessors():
    adj = [[(1, 2.0)], [(0, 2.0)]]
    assert shortest_path(adj, 0, 0) == (0.0, [0])
    pi, pred = moore_dijkstra(adj, 0)
    assert pred.tolist() == [-1, 0] and pi.tolist() == [0.0, 2.0]
