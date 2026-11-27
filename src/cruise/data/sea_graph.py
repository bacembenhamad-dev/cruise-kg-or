"""Sea grid graph: regular lon/lat grid of sea nodes, 16-neighbour lanes, port access links."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString, Point, box
from shapely.geometry.base import BaseGeometry

from cruise.config import load_config
from cruise.data.fleet import load_ports
from cruise.data.geo import EARTH_RADIUS_NM, buffer_nm
from cruise.data.seed_files import SEED_DIR, SeedError
from cruise.data.zones import BBox, Zone, load_land
from cruise.models.dijkstra import NoRoute, shortest_path

# Half set of the 16-neighbour stencil as (di, dj) = (lon steps, lat steps); undirected.
LANE_OFFSETS = [(0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (1, -2), (2, -1)]
MAX_PORT_LINKS = 8
CACHE_VERSION = 2  # 2: parts of the grid that reach no port are dropped


@dataclass(frozen=True, eq=False)
class SeaGraph:
    """Undirected sea graph. Node arrays are aligned on `ids`; edge arrays on rows of `edges`."""

    ids: list[str]
    lat: np.ndarray
    lon: np.ndarray
    kind: np.ndarray  # "grid" | "port"
    edges: np.ndarray  # (m, 2) int node indices
    nm: np.ndarray  # (m,) great-circle length in nautical miles
    edge_kind: np.ndarray  # "lane" | "access"
    index: dict[str, int]
    n_dropped: int = 0  # grid nodes dropped because their part of the grid reaches no port

    def adjacency(self) -> list[list[tuple[int, float]]]:
        """Undirected adjacency lists: adj[u] = [(v, nm), ...]."""
        adj: list[list[tuple[int, float]]] = [[] for _ in self.ids]
        for (a, b), w in zip(self.edges.tolist(), self.nm.tolist(), strict=True):
            adj[a].append((b, w))
            adj[b].append((a, w))
        return adj


def _haversine_nm_vec(lat1, lon1, lat2, lon2) -> np.ndarray:
    p1, p2 = np.radians(lat1), np.radians(lat2)
    h = (
        np.sin((p2 - p1) / 2) ** 2
        + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_NM * np.arcsin(np.sqrt(h))


def _segments(lon: np.ndarray, lat: np.ndarray, a: np.ndarray, b: np.ndarray):
    coords = np.stack(
        [np.column_stack([lon[a], lat[a]]), np.column_stack([lon[b], lat[b]])], axis=1
    )
    return shapely.linestrings(coords)


def _grid_lanes(land: BaseGeometry, bbox: BBox, res_deg: float):
    lon_min, lat_min, lon_max, lat_max = bbox
    ni = int(np.floor((lon_max - lon_min) / res_deg + 1e-9)) + 1
    nj = int(np.floor((lat_max - lat_min) / res_deg + 1e-9)) + 1
    jj, ii = np.meshgrid(np.arange(nj), np.arange(ni), indexing="ij")
    lon_all = lon_min + ii * res_deg
    lat_all = lat_min + jj * res_deg
    sea = ~shapely.contains_xy(land, lon_all.ravel(), lat_all.ravel()).reshape(nj, ni)
    node_of = np.full((nj, ni), -1, dtype=np.int64)
    node_of[sea] = np.arange(int(sea.sum()))
    lon, lat = lon_all[sea], lat_all[sea]
    ids = [f"W{j}_{i}" for j, i in zip(jj[sea], ii[sea], strict=True)]

    pairs = []
    for di, dj in LANE_OFFSETS:
        j0, j1 = max(0, -dj), min(nj, nj - dj)
        i0, i1 = 0, ni - di
        a = node_of[j0:j1, i0:i1]
        b = node_of[j0 + dj : j1 + dj, i0 + di : i1 + di]
        ok = (a >= 0) & (b >= 0)
        pairs.append(np.column_stack([a[ok], b[ok]]))
    cand = np.concatenate(pairs)
    if len(cand):
        crosses = shapely.intersects(land, _segments(lon, lat, cand[:, 0], cand[:, 1]))
        cand = cand[~crosses]
    return ids, lon, lat, cand


def _port_components(n: int, edges: np.ndarray, is_port: np.ndarray) -> np.ndarray:
    """Mask of the nodes whose connected component (over all edges) holds at least one port."""
    parent = np.arange(n)

    def root(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges.tolist():
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[ra] = rb
    roots = np.array([root(x) for x in range(n)])
    return np.isin(roots, roots[is_port])


def build_sea_graph(
    land: BaseGeometry,
    ports: pd.DataFrame,
    bbox: BBox,
    res_deg: float,
    port_link_nm: float,
    port_clearance_nm: float,
    clearance_overrides_nm: dict[str, float] | None = None,
) -> SeaGraph:
    """Build the grid graph over `bbox`, then attach every port with access links.

    Grid nodes inside land are dropped; a lane is kept only if both ends are sea and the
    segment does not touch land. A port links to up to 8 nearest grid nodes within
    `port_link_nm` whose segment stays clear of land once land is cut back by a
    `port_clearance_nm` disc around the port (ports sit on the coast; `clearance_overrides_nm`
    gives a per-port radius). Raises SeedError naming a port that cannot be linked.

    Finally the parts of the graph that hold no port (sea pockets that no lane leaves) are
    dropped; `n_dropped` counts their nodes. Without any port the grid is kept whole.
    """
    shapely.prepare(land)
    ids, lon, lat, lanes = _grid_lanes(land, bbox, res_deg)
    n_grid = len(ids)
    lane_nm = _haversine_nm_vec(
        lat[lanes[:, 0]], lon[lanes[:, 0]], lat[lanes[:, 1]], lon[lanes[:, 1]]
    )

    p_ids, p_lat, p_lon = [], [], []
    acc_edges: list[tuple[int, int]] = []
    acc_nm: list[float] = []
    overrides = clearance_overrides_nm or {}
    margin = port_link_nm / 60 * 2 + res_deg
    for k, row in enumerate(ports.itertuples(index=False)):
        pid, plat, plon = str(row.id), float(row.lat), float(row.lon)
        dist = _haversine_nm_vec(plat, plon, lat, lon)
        order = np.argsort(dist, kind="stable")
        order = order[dist[order] <= port_link_nm]
        local = land.intersection(box(plon - margin, plat - margin, plon + margin, plat + margin))
        links: list[int] = []
        disc = overrides.get(pid, port_clearance_nm)
        clear = local.difference(buffer_nm(Point(plon, plat), disc))
        for g in order:
            if len(links) == MAX_PORT_LINKS:
                break
            seg = shapely.linestrings([[plon, plat], [lon[g], lat[g]]])
            if not shapely.intersects(clear, seg):
                links.append(int(g))
        acc_edges += [(n_grid + k, g) for g in links]
        acc_nm += [float(dist[g]) for g in links]
        if not links:
            raise SeedError(f"port {pid}: no sea node within {port_link_nm:g} nm")
        p_ids.append(pid)
        p_lat.append(plat)
        p_lon.append(plon)

    all_ids = ids + p_ids
    edges = np.concatenate([lanes, np.array(acc_edges, dtype=np.int64).reshape(-1, 2)])
    kind = np.array(["grid"] * n_grid + ["port"] * len(p_ids))
    keep = np.ones(len(all_ids), dtype=bool)
    if p_ids:
        keep = _port_components(len(all_ids), edges, kind == "port")
    new_of = np.cumsum(keep) - 1
    e_keep = keep[edges[:, 0]] & keep[edges[:, 1]]
    kept_ids = [s for s, k in zip(all_ids, keep.tolist(), strict=True) if k]
    return SeaGraph(
        ids=kept_ids,
        lat=np.concatenate([lat, np.array(p_lat, dtype=float)])[keep],
        lon=np.concatenate([lon, np.array(p_lon, dtype=float)])[keep],
        kind=kind[keep],
        edges=new_of[edges[e_keep]],
        nm=np.concatenate([lane_nm, np.array(acc_nm, dtype=float)])[e_keep],
        edge_kind=np.array(["lane"] * len(lanes) + ["access"] * len(acc_edges))[e_keep],
        index={s: i for i, s in enumerate(kept_ids)},
        n_dropped=int((~keep).sum()),
    )


def _cache_key(seed_dir: Path, section: dict) -> str:
    h = hashlib.sha256()
    h.update(str(CACHE_VERSION).encode())
    h.update((seed_dir / "geo" / "land_wmed.geojson").read_bytes())
    h.update((seed_dir / "ports.csv").read_bytes())
    h.update(json.dumps(section, sort_keys=True).encode())
    return h.hexdigest()


def load_sea_graph(
    seed_dir: Path = SEED_DIR, cfg: dict | None = None, cache_dir: Path = Path("data/cache")
) -> SeaGraph:
    """Build (or load from `cache_dir`) the sea graph from seed land, ports and `sea_graph` config.

    `cfg` is the full config dict (default: conf/config.yaml). The cache file name carries a
    sha256 of the land file, ports.csv and the config section, so any change rebuilds it.
    """
    seed_dir, cache_dir = Path(seed_dir), Path(cache_dir)
    section = (cfg or load_config())["sea_graph"]
    path = cache_dir / f"sea_graph_{_cache_key(seed_dir, section)}.npz"
    if path.exists():
        with np.load(path, allow_pickle=False) as z:
            ids = z["ids"].tolist()
            return SeaGraph(
                ids=ids,
                lat=z["lat"],
                lon=z["lon"],
                kind=z["kind"],
                edges=z["edges"],
                nm=z["nm"],
                edge_kind=z["edge_kind"],
                index={s: i for i, s in enumerate(ids)},
                n_dropped=int(z["n_dropped"]),
            )
    g = build_sea_graph(
        load_land(seed_dir),
        load_ports(seed_dir),
        tuple(section["bbox"]),
        float(section["res_deg"]),
        float(section["port_link_nm"]),
        float(section["port_clearance_nm"]),
        dict(section.get("port_clearance_overrides_nm") or {}),
    )
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(
        tmp,
        ids=np.array(g.ids),
        lat=g.lat,
        lon=g.lon,
        kind=g.kind,
        edges=g.edges,
        nm=g.nm,
        edge_kind=g.edge_kind,
        n_dropped=g.n_dropped,
    )
    tmp.replace(path)
    return g


def route_geometry(graph: SeaGraph, a: str, b: str) -> tuple[float, LineString]:
    """Shortest sea route between port nodes `a` and `b`.

    Returns (sea_nm, line) with the line's coordinates in (lon, lat) order from `a` to `b`.
    Raises NoRoute when the graph has no path.
    """
    nm, path = shortest_path(graph.adjacency(), graph.index[a], graph.index[b])
    return nm, LineString(np.column_stack([graph.lon[path], graph.lat[path]]))


def reachable_without(
    graph: SeaGraph,
    zone: Zone,
    ports: Sequence[str] = ("MRS", "BCN", "LGO", "PMO", "NAP", "LIV"),
) -> bool:
    """True if every listed port reaches every other once the lanes crossing `zone` are removed.

    Access links stay (D.M. 2 March 2012, art. 1 c. 1: the maritime authority may set other
    limits for port entry and exit); only `lane` edges intersecting the zone are dropped.
    """
    segs = _segments(graph.lon, graph.lat, graph.edges[:, 0], graph.edges[:, 1])
    shapely.prepare(zone.geometry)
    keep = (graph.edge_kind == "access") | ~shapely.intersects(zone.geometry, segs)
    adj: list[list[tuple[int, float]]] = [[] for _ in graph.ids]
    for (a, b), w in zip(graph.edges[keep].tolist(), graph.nm[keep].tolist(), strict=True):
        adj[a].append((b, w))
        adj[b].append((a, w))
    src = graph.index[ports[0]]
    for p in ports[1:]:
        try:
            shortest_path(adj, src, graph.index[p])
        except NoRoute:
            return False
    return True
