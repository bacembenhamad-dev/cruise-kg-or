"""E0 — sea graph distances against NGA Pub. 151 published port-to-port distances."""

import numpy as np
import pandas as pd

from cruise.data.distances import DistanceMatrix
from cruise.data.sea_graph import SeaGraph
from cruise.models.dijkstra import moore_dijkstra


def sea_vs_pub151(graph: SeaGraph, dm: DistanceMatrix) -> pd.DataFrame:
    """Compare graph shortest distances with every published pair.

    One Moore-Dijkstra run per port (undirected graph, so a < b rows only).

    Returns:
        DataFrame with columns a, b, pub151_nm, sea_nm, ratio (= sea_nm / pub151_nm); sea_nm
        is inf and ratio inf when the graph has no route.
    """
    adj = graph.adjacency()
    rows = []
    for i, a in enumerate(dm.ids):
        partners = [j for j in range(i + 1, len(dm.ids)) if dm.kind[i, j] == "pub151"]
        if not partners:
            continue
        pi, _ = moore_dijkstra(adj, graph.index[a])
        for j in partners:
            b = dm.ids[j]
            sea = float(pi[graph.index[b]])
            pub = float(dm.nm[i, j])
            rows.append((a, b, pub, sea, sea / pub if np.isfinite(sea) else np.inf))
    return pd.DataFrame(rows, columns=["a", "b", "pub151_nm", "sea_nm", "ratio"])
