"""Port-to-port distance matrix: NGA Pub. 151 where published, great circle otherwise."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cruise.data.fleet import load_ports
from cruise.data.geo import haversine_nm
from cruise.data.seed_files import SEED_DIR, SeedError, read_seed_csv, require_known_sources
from cruise.models.floyd import floyd_warshall

DISTANCE_FILE = "distances_pub151.csv"


@dataclass(frozen=True)
class DistanceMatrix:
    """Symmetric port distance matrix.

    kind[i, j] is "pub151" (published sea distance), "gc" (great-circle lower bound, no
    published value) or "self" on the diagonal. gc_nm holds the great circle for every pair.
    """

    ids: list[str]
    nm: np.ndarray
    kind: np.ndarray
    gc_nm: np.ndarray
    source: np.ndarray


def load_distance_matrix(seed_dir: Path = SEED_DIR) -> DistanceMatrix:
    """Build the full matrix over the ports of seed/ports.csv."""
    ports = load_ports(seed_dir)
    ids = list(ports["id"])
    n = len(ids)
    pos = {pid: k for k, pid in enumerate(ids)}
    lat, lon = ports["lat"].to_numpy(), ports["lon"].to_numpy()
    gc = np.array(
        [[haversine_nm(lat[i], lon[i], lat[j], lon[j]) for j in range(n)] for i in range(n)]
    )

    rows = read_seed_csv(Path(seed_dir) / DISTANCE_FILE)
    require_known_sources(rows["source_id"], seed_dir, DISTANCE_FILE)
    unknown = sorted((set(rows["a"]) | set(rows["b"])) - set(ids))
    if unknown:
        raise SeedError(f"{DISTANCE_FILE}: unknown ports {unknown}")
    if set(rows["kind"]) - {"pub151"}:
        raise SeedError(f"{DISTANCE_FILE}: only published (pub151) rows belong in the seed file")

    nm = gc.copy()
    kind = np.full((n, n), "gc", dtype=object)
    source = np.full((n, n), "", dtype=object)
    for r in rows.itertuples(index=False):
        i, j = pos[r.a], pos[r.b]
        if kind[i, j] == "pub151":
            raise SeedError(f"{DISTANCE_FILE}: pair {r.a}-{r.b} listed twice")
        nm[i, j] = nm[j, i] = float(r.nm)
        kind[i, j] = kind[j, i] = "pub151"
        source[i, j] = source[j, i] = r.source_id
    np.fill_diagonal(nm, 0.0)
    np.fill_diagonal(kind, "self")
    return DistanceMatrix(ids=ids, nm=nm, kind=kind, gc_nm=gc, source=source)


def triangle_violations(dm: DistanceMatrix, tol: float = 0.0) -> list[tuple[str, str, str, float]]:
    """Published pairs longer than a chain of other published legs (a data-quality alert).

    Floyd-Warshall runs on the published arcs only: a great-circle value is a lower bound, so a
    shortcut through it would prove nothing.

    Returns:
        (a, b, first intermediate port, excess nm) for each pair with nm(a, b) > shortest + tol.
    """
    n = len(dm.ids)
    pub = [(i, j) for i in range(n) for j in range(n) if dm.kind[i, j] == "pub151"]
    d, succ = floyd_warshall(n, [(i, j, float(dm.nm[i, j])) for i, j in pub])
    return [
        (dm.ids[i], dm.ids[j], dm.ids[succ[i, j]], float(dm.nm[i, j] - d[i, j]))
        for i, j in pub
        if i < j and dm.nm[i, j] > d[i, j] + tol
    ]
