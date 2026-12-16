"""Hand simplex against HiGHS: the Série exercises and the M2 schedule LP, side by side.

python -m cruise.models.simplex_check <scenario> [--h-max M] [--egcs MODE]
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
from numpy.typing import ArrayLike
from scipy.optimize import linprog

from cruise.models.course_lps import COURSE_LPS, Q21
from cruise.models.m2_lp import LpMatrices, lp_matrices
from cruise.models.simplex import SimplexCycle, SimplexResult, simplex

OUT_DIR = Path("outputs")
VALUE_TOL = 1e-6  # relative gap on z above which the two solvers disagree

CONCORDANCE_COLUMNS = [
    "Programme",
    "Sens",
    "z HiGHS",
    "z maison",
    "Écart",
    "Pivots phase I",
    "Pivots phase II",
    "Temps HiGHS (ms)",
    "Temps maison (ms)",
    "Statut",
]
STATUS_LABELS = {"optimal": "optimum", "infeasible": "irréalisable", "unbounded": "non borné"}
_HIGHS_STATUS = {0: "optimal", 2: "infeasible", 3: "unbounded"}
_TITLE = "Simplexe maison (tableau, phase I / phase II, règle de Bland) contre HiGHS"
_FORMATS = {
    "z HiGHS": "{:.2f}".format,
    "z maison": "{:.2f}".format,
    "Écart": "{:.2e}".format,
    "Temps HiGHS (ms)": "{:.1f}".format,
    "Temps maison (ms)": "{:.1f}".format,
}


def concordance_row(
    label: str,
    sense: str,
    c: ArrayLike,
    a_ub: ArrayLike | None,
    b_ub: ArrayLike | None,
    a_eq: ArrayLike | None = None,
    b_eq: ArrayLike | None = None,
) -> tuple[dict, SimplexResult]:
    """Solve the min-form LP with HiGHS and with the hand simplex; return the table row and the
    hand result.

    The z values are in the problem's own `sense` ("max" reports -fun); both are NaN unless
    the statuses are optimal. `Écart` is z maison - z HiGHS.
    """
    t0 = time.perf_counter()
    ref = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs")
    t_highs = (time.perf_counter() - t0) * 1e3
    t0 = time.perf_counter()
    res = simplex(c, a_ub, b_ub, a_eq, b_eq)
    t_hand = (time.perf_counter() - t0) * 1e3
    sign = -1.0 if sense == "max" else 1.0
    both_optimal = res.status == "optimal" and ref.status == 0
    z_highs = sign * float(ref.fun) if both_optimal else float("nan")
    z_hand = sign * res.fun if both_optimal else float("nan")
    if res.status != "optimal" or ref.status != 0:
        status = STATUS_LABELS[res.status]
        if _HIGHS_STATUS.get(ref.status) != res.status:
            status += " (HiGHS en désaccord)"
    else:
        status = STATUS_LABELS["optimal"]
        if abs(z_hand - z_highs) > VALUE_TOL * max(1.0, abs(z_highs)):
            status += " (écart hors tolérance)"
    row = {
        "Programme": label,
        "Sens": sense,
        "z HiGHS": z_highs,
        "z maison": z_hand,
        "Écart": z_hand - z_highs,
        "Pivots phase I": res.pivots_phase1,
        "Pivots phase II": res.pivots_phase2,
        "Temps HiGHS (ms)": t_highs,
        "Temps maison (ms)": t_hand,
        "Statut": status,
    }
    return row, res


def beale_cycle_line() -> str:
    """Q21 under the largest-coefficient rule: the cycle the hand simplex detects."""
    try:
        simplex(*Q21.min_form(), rule="dantzig")
    except SimplexCycle as exc:
        return f"{Q21.label}, règle du plus grand coefficient : {exc}"
    return f"{Q21.label}, règle du plus grand coefficient : aucun cycle détecté"


def duality_line(lp: LpMatrices, res: SimplexResult) -> str:
    """Strong duality on the M2 LP: b·y read in the final tableau against the optimum z."""
    by = float(lp.b_ub @ res.marginals_ub + lp.b_eq @ res.marginals_eq)
    return f"Dualité forte (M2) : b·y = {by:.2f} €, z = {res.fun:.2f} €, écart {by - res.fun:.2e} €"


def main(argv: list[str] | None = None) -> None:
    """Print the hand simplex vs HiGHS concordance on the Série LPs (Q10, Q11, Q21) and on the
    M2 LP of a scenario, the Beale cycle line and the strong-duality line, and write
    outputs/simplex_<stem>.csv.

    Exits with status 1 when the plan fails, as the m2 CLI, and after printing everything when a
    row disagrees with HiGHS (status mismatch or z out of tolerance).
    """
    from cruise.models.m1 import output_stem, run_header
    from cruise.models.m2 import m2_context, plan_or_exit

    c = m2_context(
        argv,
        "python -m cruise.models.simplex_check",
        "Simplexe maison contre HiGHS sur les exercices de la Série et le PL de la croisière.",
    )
    args = c.args
    print("\n".join(run_header(c.snap, c.h_max_m, c.w_max_kn, args.egcs, c.ctx)))
    plan = plan_or_exit(c, c.h_max_m)
    lp = lp_matrices(plan.problem, plan.schedule.taus)

    rows = [concordance_row(p.label, "max", *p.min_form())[0] for p in COURSE_LPS]
    row_m2, res_m2 = concordance_row(
        f"M2 {args.scenario} (€)", "min", lp.c, lp.a_ub, lp.b_ub, lp.a_eq, lp.b_eq
    )
    df = pd.DataFrame([*rows, row_m2], columns=CONCORDANCE_COLUMNS)
    bad = [r["Programme"] for r in (*rows, row_m2) if r["Statut"] not in STATUS_LABELS.values()]
    print(_TITLE)
    print(df.to_string(index=False, formatters=_FORMATS))
    print(beale_cycle_line())
    print(duality_line(lp, res_m2))

    OUT_DIR.mkdir(exist_ok=True)
    stem = output_stem(args.scenario, args.h_max, args.egcs, c.egcs_default, prefix="simplex")
    csv = OUT_DIR / f"{stem}.csv"
    df.to_csv(csv, index=False)
    print(csv)
    if bad:
        print(f"Simplexe maison en désaccord avec HiGHS : {', '.join(bad)}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
