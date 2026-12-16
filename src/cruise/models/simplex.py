"""Hand-written dense tableau simplex that verifies the M2-PL optimum (spec §4, §9.2).

Course methods: the simplex tableau and Bland's rule (Ch4), the marginal prices read in the
final tableau (Ch5), and the two-phase method, Phase I / Phase II (Ch6). It takes the form M2
hands to HiGHS: min c·x s.c. A_ub x <= b_ub, A_eq x = b_eq, x >= 0; a max problem is passed as
-c and its z is -fun. HiGHS remains the pipeline's solver; this simplex only checks it.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

OPTIMAL = "optimal"
INFEASIBLE = "infeasible"
UNBOUNDED = "unbounded"

_RULES = ("bland", "dantzig")
_PHASE1_TOL = 1e-7  # a Phase I optimum above this × max(1, ‖b‖∞) means infeasible


@dataclass(frozen=True, eq=False)
class SimplexResult:
    """Outcome of :func:`simplex`.

    x, fun and the marginals are NaN unless `status` is OPTIMAL. The marginals follow SciPy's
    convention, ∂fun/∂b, so they compare directly to `linprog`'s ineqlin / eqlin marginals.
    """

    status: str
    x: np.ndarray
    fun: float
    marginals_ub: np.ndarray
    marginals_eq: np.ndarray
    pivots_phase1: int
    pivots_phase2: int


class SimplexCycle(Exception):
    """A basis came back within one phase: the rule cycles.

    `first` and `pivots` are the running pivot counts (both phases on one counter) when the
    basis was first seen and when it returned.
    """

    def __init__(self, first: int, pivots: int) -> None:
        super().__init__(f"le simplexe cycle : la base du pivot {first} revient au pivot {pivots}")
        self.first, self.pivots = first, pivots


class _Tableau:
    """Constraint rows then the cost row (reduced costs, -z in the rhs); the rhs is last."""

    def __init__(self, t: np.ndarray, basis: np.ndarray, max_pivots: int) -> None:
        self.t, self.basis, self.max_pivots, self.pivots = t, basis, max_pivots, 0

    def pivot(self, r: int, j: int) -> None:
        if self.pivots == self.max_pivots:
            raise RuntimeError(f"simplex needs more than {self.max_pivots} pivots")
        t = self.t
        t[r] /= t[r, j]
        col = t[:, j].copy()
        col[r] = 0.0
        t -= np.outer(col, t[r])
        self.basis[r] = j
        self.pivots += 1

    def optimise(self, allowed: np.ndarray, rule: str, tol: float) -> bool:
        """Pivot until no `allowed` column has a reduced cost < -tol; False when unbounded.

        Raises SimplexCycle when a basis of this phase comes back.
        """
        seen = {tuple(sorted(self.basis.tolist())): self.pivots}
        while True:
            d = self.t[-1, :-1]
            entering = np.flatnonzero(allowed & (d < -tol))
            if entering.size == 0:
                return True
            j = entering[0] if rule == "bland" else entering[np.argmin(d[entering])]
            col = self.t[:-1, j]
            rows = np.flatnonzero(col > tol)
            if rows.size == 0:
                return False
            ratios = np.maximum(self.t[rows, -1], 0.0) / col[rows]
            tied = rows[ratios <= ratios.min() + tol]
            self.pivot(tied[np.argmin(self.basis[tied])], j)
            key = tuple(sorted(self.basis.tolist()))
            if key in seen:
                raise SimplexCycle(seen[key], self.pivots)
            seen[key] = self.pivots


def _block(
    a: ArrayLike | None, b: ArrayLike | None, n: int, name: str
) -> tuple[np.ndarray, np.ndarray]:
    """Constraint block as float arrays of shapes (m, n) and (m,); ValueError otherwise."""
    if a is None and b is None:
        return np.zeros((0, n)), np.zeros(0)
    if a is None or b is None:
        raise ValueError(f"a_{name} and b_{name} must be given together")
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    if a.ndim != 2 or a.shape[1] != n or b.shape != (a.shape[0],):
        raise ValueError(f"a_{name} {a.shape} and b_{name} {b.shape} must be (m, {n}) and (m,)")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError(f"a_{name} and b_{name} must be finite")
    return a, b


def _not_optimal(status: str, n: int, m_ub: int, m_eq: int, p1: int, p2: int) -> SimplexResult:
    nan = np.nan
    return SimplexResult(
        status, np.full(n, nan), nan, np.full(m_ub, nan), np.full(m_eq, nan), p1, p2
    )


def simplex(
    c: ArrayLike,
    a_ub: ArrayLike | None = None,
    b_ub: ArrayLike | None = None,
    a_eq: ArrayLike | None = None,
    b_eq: ArrayLike | None = None,
    *,
    rule: str = "bland",
    tol: float = 1e-9,
    max_pivots: int = 50_000,
) -> SimplexResult:
    """Two-phase tableau simplex for min c·x s.c. a_ub x <= b_ub, a_eq x = b_eq, x >= 0.

    Columns are x, one slack per <= row, then the artificials. Rows with b < 0 are negated (a
    <= row's slack becomes a surplus). Phase I gives an artificial to every = row and to every
    negated <= row, and minimises their sum. An artificial left basic at level 0 is pivoted out
    on the first non-artificial column with |entry| > tol in its row; with none, the row is
    redundant and dropped. Phase II restores the cost c and bars the artificials from
    entering. Bland's rule takes the smallest entering index; "dantzig" the most negative
    reduced cost. Both let the minimum-ratio row (ties within tol) whose basic variable has
    the smallest index leave.

    Args:
        c: costs, shape (n,).
        a_ub, b_ub: <= rows, shapes (m_ub, n) and (m_ub,), or both None.
        a_eq, b_eq: = rows, shapes (m_eq, n) and (m_eq,), or both None.
        rule: "bland" or "dantzig".
        tol: zero tolerance on reduced costs, pivot entries and ratio ties.
        max_pivots: RuntimeError when more pivots are needed, both phases counted.

    Returns:
        A SimplexResult. The marginals ∂fun/∂b are read in the final tableau: minus the
        reduced cost of each row's slack, or of its artificial for = rows, with the sign
        flipped where Phase I negated the row (a surplus column carries that flip itself).
        A dropped redundant row has marginal 0.
    """
    if rule not in _RULES:
        raise ValueError(f"rule must be one of {_RULES}, got {rule!r}")
    c = np.array(c, dtype=float)
    if c.ndim != 1 or not np.isfinite(c).all():
        raise ValueError(f"c must be a finite 1-D array, got shape {c.shape}")
    n = c.size
    a_ub, b_ub = _block(a_ub, b_ub, n, "ub")
    a_eq, b_eq = _block(a_eq, b_eq, n, "eq")
    m_ub, m_eq = b_ub.size, b_eq.size
    m = m_ub + m_eq
    b = np.concatenate([b_ub, b_eq])
    sign = np.where(b < 0, -1.0, 1.0)
    art_rows = np.concatenate([np.flatnonzero(b_ub < 0), np.arange(m_ub, m)])
    n_art = art_rows.size
    n_cols = n + m_ub + n_art
    is_art = np.arange(n_cols) >= n + m_ub

    t = np.zeros((m + 1, n_cols + 1))
    t[:m_ub, :n], t[m_ub:m, :n] = a_ub, a_eq
    t[:m_ub, n : n + m_ub] = np.eye(m_ub)
    t[:m, -1] = b
    t[:m] *= sign[:, None]
    t[art_rows, n + m_ub + np.arange(n_art)] = 1.0
    basis = np.empty(m, dtype=np.int64)
    basis[:m_ub] = n + np.arange(m_ub)
    basis[art_rows] = n + m_ub + np.arange(n_art)
    tab = _Tableau(t, basis, max_pivots)

    if n_art:
        t[-1] = -t[art_rows].sum(axis=0)
        t[-1, n + m_ub : n_cols] = 0.0
        if not tab.optimise(np.ones(n_cols, dtype=bool), rule, tol):
            raise RuntimeError("phase I reported unbounded although its objective is >= 0")
        if -t[-1, -1] > _PHASE1_TOL * max(1.0, np.abs(b).max()):
            return _not_optimal(INFEASIBLE, n, m_ub, m_eq, tab.pivots, 0)
        keep = np.ones(m, dtype=bool)
        for r in np.flatnonzero(is_art[tab.basis]):
            # Level 0 (D6): a leftover below the tolerance must not reach the entering variable.
            t[r, -1] = 0.0
            nonzero = np.flatnonzero(~is_art & (np.abs(t[r, :-1]) > tol))
            if nonzero.size:
                tab.pivot(r, nonzero[0])
            else:
                keep[r] = False
        # A dropped row's artificial column is zero in every kept row, so its marginal is 0.
        tab.t, tab.basis = t[np.append(keep, True)], tab.basis[keep]
    p1 = tab.pivots

    t = tab.t
    cost = np.zeros(n_cols)
    cost[:n] = c
    t[-1, :-1] = cost - cost[tab.basis] @ t[:-1, :-1]
    t[-1, -1] = -cost[tab.basis] @ t[:-1, -1]
    if not tab.optimise(~is_art, rule, tol):
        return _not_optimal(UNBOUNDED, n, m_ub, m_eq, p1, tab.pivots - p1)
    x = np.zeros(n_cols)
    x[tab.basis] = t[:-1, -1]
    d = t[-1, :-1]
    return SimplexResult(
        OPTIMAL,
        x[:n],
        float(c @ x[:n]),
        -d[n : n + m_ub],
        -sign[m_ub:] * d[n_cols - m_eq :],
        p1,
        tab.pivots - p1,
    )
