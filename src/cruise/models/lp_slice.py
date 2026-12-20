"""Two-leg slice of the M2 linear programme around one call (spec §10, Ch2 lecture géométrique).

Around the stay i, the departure D_{i-1} and the arrival A_{i+1} are held at the optimum; the two
sailing times x = t_i (in) and y = t_{i+1} (out) vary, with A_i = D_{i-1} + x and D_i = A_{i+1} - y.
Speed bounds, the stay's windows and the minimum stay are half-planes in (x, y); their
intersection is a convex polygon. The cost on it is the exact total (`evaluate_schedule`).
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

from cruise.models.m2_lp import Schedule, ScheduleProblem, evaluate_schedule

_DUP_H = 1e-9  # vertices closer than this are one vertex
_BIG_H = 1e6  # extent of the half-plane polygon used to clip the box


@dataclass(frozen=True)
class LpSlice:
    """The slice: polygon, cost grid, M2 optimum and grid minimum, in hours and EUR."""

    call: str  # port id of the stay between the two legs
    legs: tuple[str, str]  # ("BCN → LGO", "LGO → PMO")
    vertices: np.ndarray  # (V, 2) hours (t_in, t_out), counter-clockwise
    t_in: np.ndarray  # (n,) grid
    t_out: np.ndarray  # (n,) grid
    cost_eur: np.ndarray  # (n, n) exact total_eur, NaN outside the polygon; [i_out, i_in]
    m2_point: tuple[float, float]
    m2_cost_eur: float
    grid_min_point: tuple[float, float]
    grid_min_cost_eur: float
    vertex_cost_eur: np.ndarray  # (V,) exact total_eur at each vertex


def lp_slice(prob: ScheduleProblem, sched: Schedule, call: str, n_grid: int = 81) -> LpSlice:
    """Slice of the LP in the two sailing times around the stay at port `call`.

    Args:
        prob: the M2 problem.
        sched: its schedule; D_{i-1} and A_{i+1} are read from it and held fixed.
        call: port id of the intermediate stay.
        n_grid: grid points per axis over the polygon's bounding box.

    Raises:
        ValueError: `call` is not an intermediate stay, `n_grid` < 2, or the slice is empty.
    """
    ports = [s.port_id for s in prob.stays]
    if call not in ports:
        raise ValueError(f"{call!r} is not an intermediate stay of {ports}")
    if n_grid < 2:
        raise ValueError(f"n_grid must be >= 2, got {n_grid}")
    i = ports.index(call) + 1  # stay i sits between legs i (in) and i+1 (out)
    leg_in, leg_out = prob.legs[i - 1], prob.legs[i]
    d_prev, a_next = float(sched.dep_h[i - 1]), float(sched.arr_h[i])
    x_lo = max(leg_in.nm / prob.v_max_kn[i - 1], prob.arr_lo_h[i - 1] - d_prev)
    x_hi = min(leg_in.nm / prob.v_min_kn, prob.arr_hi_h[i - 1] - d_prev)
    y_lo = max(leg_out.nm / prob.v_max_kn[i], a_next - prob.dep_hi_h[i - 1])
    y_hi = min(leg_out.nm / prob.v_min_kn, a_next - prob.dep_lo_h[i - 1])
    if x_lo > x_hi or y_lo > y_hi:
        raise ValueError(f"empty slice around {call}")
    s_max = a_next - d_prev - float(prob.min_stay_h[i - 1])  # x + y <= s_max
    half_plane = Polygon(
        [(-_BIG_H, s_max + _BIG_H), (_BIG_H, s_max - _BIG_H), (-_BIG_H, s_max - _BIG_H)]
    )
    region = box(x_lo, y_lo, x_hi, y_hi).intersection(half_plane)
    if not isinstance(region, Polygon) or region.is_empty or region.area <= 0.0:
        raise ValueError(f"empty slice around {call}")
    ring = np.asarray(orient(region, sign=1.0).exterior.coords)[:-1]
    keep = [0]
    for j in range(1, len(ring)):
        if np.max(np.abs(ring[j] - ring[keep[-1]])) > _DUP_H:
            keep.append(j)
    if len(keep) > 1 and np.max(np.abs(ring[keep[-1]] - ring[keep[0]])) <= _DUP_H:
        keep.pop()
    vertices = ring[keep]

    def cost(x: float, y: float) -> float:
        dep, arr = sched.dep_h.astype(float), sched.arr_h.astype(float)
        arr[i - 1], dep[i] = d_prev + x, a_next - y
        return evaluate_schedule(prob, dep_h=dep, arr_h=arr).total_eur

    t_in = np.linspace(vertices[:, 0].min(), vertices[:, 0].max(), n_grid)
    t_out = np.linspace(vertices[:, 1].min(), vertices[:, 1].max(), n_grid)
    xx, yy = np.meshgrid(t_in, t_out)
    inside = shapely.contains_xy(region.buffer(_DUP_H), xx, yy)
    z = np.full(xx.shape, np.nan)
    for r, c in zip(*np.nonzero(inside)):
        z[r, c] = cost(xx[r, c], yy[r, c])
    if np.all(np.isnan(z)):
        raise ValueError(f"no grid point inside the slice around {call}")
    r, c = np.unravel_index(np.nanargmin(z), z.shape)
    m2 = (float(sched.arr_h[i - 1] - sched.dep_h[i - 1]), float(sched.arr_h[i] - sched.dep_h[i]))
    return LpSlice(
        call=call,
        legs=(f"{leg_in.a} → {leg_in.b}", f"{leg_out.a} → {leg_out.b}"),
        vertices=vertices,
        t_in=t_in,
        t_out=t_out,
        cost_eur=z,
        m2_point=m2,
        m2_cost_eur=evaluate_schedule(prob, dep_h=sched.dep_h, arr_h=sched.arr_h).total_eur,
        grid_min_point=(float(t_in[c]), float(t_out[r])),
        grid_min_cost_eur=float(z[r, c]),
        vertex_cost_eur=np.array([cost(x, y) for x, y in vertices]),
    )


def lp_slice_table(sl: LpSlice) -> pd.DataFrame:
    """Vertices, M2 optimum and grid minimum of the slice, in hours and EUR."""
    rows = [
        (f"Sommet {k}", x, y, c)
        for k, ((x, y), c) in enumerate(zip(sl.vertices, sl.vertex_cost_eur), start=1)
    ]
    rows.append(("Optimum M2", *sl.m2_point, sl.m2_cost_eur))
    rows.append(("Minimum de la grille", *sl.grid_min_point, sl.grid_min_cost_eur))
    return pd.DataFrame(
        [(p, float(x), float(y), float(c)) for p, x, y, c in rows],
        columns=["Point", "t entrant (h)", "t sortant (h)", "Coût total (€)"],
    )
