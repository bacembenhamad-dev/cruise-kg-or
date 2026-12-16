"""Série 1 exercises (TD Programmation linéaire) as data, to check the hand simplex."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CourseLp:
    """A Série exercise: max c_max·x s.c. a_ub x <= b_ub, x >= 0.

    `z_star` is the optimum the Série states, None when it states none.
    """

    key: str
    label: str
    c_max: tuple[float, ...]
    a_ub: tuple[tuple[float, ...], ...]
    b_ub: tuple[float, ...]
    z_star: float | None

    def min_form(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(-c_max, a_ub, b_ub) as float arrays: the min form `simplex` and HiGHS take, z = -fun."""
        return (
            -np.array(self.c_max, dtype=float),
            np.array(self.a_ub, dtype=float),
            np.array(self.b_ub, dtype=float),
        )


Q10 = CourseLp("Q10", "Série 1, Q10", (5, 4), ((1, 2), (2, 1)), (20, 35), 90.0)
Q11 = CourseLp("Q11", "Série 1, Q11", (2, 3), ((-1, 2), (1, 0)), (2, 6), 24.0)
Q21 = CourseLp(
    "Q21",
    "Série 1, Q21 (Beale 1955)",
    (0.75, -150, 0.02, -6),
    ((0.25, -60, -0.04, 9), (0.5, -90, -0.02, 3), (0, 0, 1, 0)),
    (0, 0, 1),
    None,
)
COURSE_LPS = (Q10, Q11, Q21)
