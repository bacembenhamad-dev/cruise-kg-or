"""The hand simplex agrees with HiGHS on random LPs: status, optimum, primal and dual certificates.

100 optimal, 15 infeasible and 15 unbounded LPs (spec §9.2: 100 optimal values compared).
"""

import numpy as np
import pytest
from scipy.optimize import linprog

from cruise.models.simplex import INFEASIBLE, OPTIMAL, UNBOUNDED, simplex


def _random_lp(rng, kind):
    """Random (c, a_ub, b_ub, a_eq, b_eq) of the given kind: optimal, infeasible or unbounded."""
    n = int(rng.integers(2, 9))
    m_ub, m_eq = int(rng.integers(1, 7)), int(rng.integers(0, 4))
    x0 = rng.uniform(0, 5, n)
    a_ub = rng.integers(-5, 6, (m_ub, n)).astype(float)
    a_eq = rng.integers(-5, 6, (m_eq, n)).astype(float)
    c = rng.integers(-5, 6, n).astype(float)
    slack = rng.uniform(0, 3, m_ub)
    if kind == "unbounded":
        a_ub[:, 0] = -np.abs(a_ub[:, 0])
        a_eq[:, 0] = 0.0
        c[0] = -1.0
    b_ub, b_eq = a_ub @ x0 + slack, a_eq @ x0
    if kind != "unbounded":
        a_ub, b_ub = np.vstack([a_ub, np.ones(n)]), np.append(b_ub, x0.sum() + 5)
    if kind == "infeasible":
        a_ub, b_ub = np.vstack([a_ub, np.ones(n)]), np.append(b_ub, -1.0)
    return c, a_ub, b_ub, a_eq, b_eq


@pytest.mark.unit
def test_hand_simplex_matches_highs_on_130_random_lps():
    rng = np.random.default_rng(20261216)
    kinds = ["optimal"] * 100 + ["infeasible"] * 15 + ["unbounded"] * 15
    for kind in kinds:
        c, a_ub, b_ub, a_eq, b_eq = _random_lp(rng, kind)
        res = simplex(c, a_ub, b_ub, a_eq, b_eq)
        hi = linprog(
            c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs"
        )
        assert res.status == {0: OPTIMAL, 2: INFEASIBLE, 3: UNBOUNDED}[hi.status] == kind
        if kind != "optimal":
            continue
        scale = max(1.0, abs(hi.fun))
        assert abs(res.fun - hi.fun) <= 1e-7 * scale
        assert (res.x >= -1e-9).all()
        assert (a_ub @ res.x <= b_ub + 1e-7).all()
        assert np.abs(a_eq @ res.x - b_eq).max(initial=0.0) <= 1e-7
        y_ub, y_eq = res.marginals_ub, res.marginals_eq
        assert abs(b_ub @ y_ub + b_eq @ y_eq - res.fun) <= 1e-6 * scale
        assert (y_ub <= 1e-9).all()
        assert (c - a_ub.T @ y_ub - a_eq.T @ y_eq >= -1e-7).all()
        assert (np.abs(y_ub * (b_ub - a_ub @ res.x)) <= 1e-6 * scale).all()
