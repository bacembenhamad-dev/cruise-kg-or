"""M2-DAG against the LP: the schedule as a shortest path in the time graph, ranks vs
Bellman-Ford, and the E2 bracketing PL_J <= OPT <= DAG_Δ.

python -m cruise.models.dag_check <scenario> [--h-max M] [--egcs MODE] [--step-min MIN]
    [--w EUR_PER_H] [--window-tol H]
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from cruise.models.bellman_ford import bellman_ford
from cruise.models.m2_dag import (
    BRACKET_COLUMNS,
    bracket,
    bracket_ok,
    retimed_slots,
    solve_dag,
    taxes_by_stay,
    time_graph,
    unsafe_legs,
)
from cruise.models.m2_lp import (
    ScheduleInfeasible,
    evaluate_schedule,
    solve_schedule,
)

OUT_DIR = Path("outputs")
RANK_TOL = 1e-6  # relative gap on the path length above which ranks and Bellman-Ford disagree
SCHEDULE_COLUMNS = [
    "Leg",
    "Départ PL (h)",
    "Départ DAG (h)",
    "Arrivée PL (h)",
    "Arrivée DAG (h)",
    "Vitesse PL (kn)",
    "Vitesse DAG (kn)",
    "Coût PL (€)",
    "Coût DAG (€)",
]
_TITLE = "M2-DAG : horaires par plus court chemin (rangs) sur le graphe temporel, contre le PL"


def _positive(text: str) -> float:
    value = float(text)
    if not value > 0.0:
        raise argparse.ArgumentTypeError(f"doit être > 0 : {text}")
    return value


def _non_negative(text: str) -> float:
    value = float(text)
    if not value >= 0.0:
        raise argparse.ArgumentTypeError(f"doit être >= 0 : {text}")
    return value


def _add_args(parser: argparse.ArgumentParser) -> None:
    """The DAG CLI's own arguments, added to the M2 parser."""
    parser.add_argument(
        "--step-min",
        type=_positive,
        default=None,
        help="pas Δ du graphe temporel en minutes (défaut : dag.step_min de la config)",
    )
    parser.add_argument(
        "--w",
        type=float,
        default=None,
        help="valeur d'une heure à terre en €/h, la même à chaque escale "
        "(défaut : paramètre shore_value_eur_per_h)",
    )
    parser.add_argument(
        "--window-tol",
        type=_non_negative,
        default=None,
        help="demi-largeur des fenêtres en h (défaut : paramètre window_tol_h)",
    )


def _stem(c, base: str) -> str:
    """`dag_<scenario>` plus the variants that differ from the defaults."""
    args, default_w = c.args, c.params["shore_value_eur_per_h"].value
    stem = base
    if args.w is not None and args.w != default_w:
        stem += f"_w{args.w:g}"
    if args.window_tol is not None:
        stem += f"_tol{args.window_tol:g}"
    if args.step_min is not None and args.step_min != c.cfg["dag"]["step_min"]:
        stem += f"_step{args.step_min:g}"
    return stem


def _schedule_table(prob, lp_hours, lp_cost, dag) -> pd.DataFrame:
    """One row per leg: hours, speeds and exact leg cost of the LP and of the DAG schedule."""
    lp_dep, lp_arr = lp_hours
    nm = np.array([leg.nm for leg in prob.legs])
    return pd.DataFrame(
        {
            "Leg": [f"{leg.a} → {leg.b}" for leg in prob.legs],
            "Départ PL (h)": lp_dep,
            "Départ DAG (h)": dag.dep_h,
            "Arrivée PL (h)": lp_arr,
            "Arrivée DAG (h)": dag.arr_h,
            "Vitesse PL (kn)": nm / (lp_arr - lp_dep),
            "Vitesse DAG (kn)": nm / (dag.arr_h - dag.dep_h),
            "Coût PL (€)": lp_cost.leg_eur,
            "Coût DAG (€)": dag.cost.leg_eur,
        },
        columns=SCHEDULE_COLUMNS,
    )


def main(argv: list[str] | None = None) -> None:
    """Plan the base cruise, then solve it as a shortest path in the time graph (weather per
    departure slot) and print it against the LP schedule: the schedule table, the costs, the stay
    tax, the graph size and timings, ranks vs Bellman-Ford and the E2 bracketing. Writes
    outputs/<stem>_schedule.csv and outputs/<stem>_bracket.csv.

    Exits with status 1 when the plan or the graph is infeasible, when the chosen schedule breaks
    H_max / W_max at its real speeds, when the ranks and
    Bellman-Ford disagree or when the E2 bracketing is violated.
    """
    from cruise.kg.driver import get_driver
    from cruise.kg.queries import stay_taxes
    from cruise.models.m1 import _printable, output_stem, run_header
    from cruise.models.m2 import m2_context, m2_header, plan_or_exit

    c = m2_context(
        argv,
        "python -m cruise.models.dag_check",
        "M2-DAG : horaires par plus court chemin (rangs) sur le graphe temporel, contre le PL.",
        _add_args,
    )
    args = c.args
    if args.window_tol is not None:
        c = replace(c, settings=replace(c.settings, window_tol_h=args.window_tol))
    dag_cfg = c.cfg["dag"]
    step_min = dag_cfg["step_min"] if args.step_min is None else args.step_min
    w = c.params["shore_value_eur_per_h"].value if args.w is None else args.w
    pax = float(c.params["pax_on_board"].value)

    print("\n".join(run_header(c.snap, c.h_max_m, c.w_max_kn, args.egcs, c.ctx)))
    plan = plan_or_exit(c, c.h_max_m)
    print("\n".join(m2_header(plan, c.settings)))

    driver = get_driver()
    try:
        tax_df = stay_taxes(driver, c.cfg["itinerary"]["id"], c.cfg["itinerary"]["year"])
    finally:
        driver.close()
    taxes = taxes_by_stay(tax_df, c.stays)

    m = len(plan.problem.legs)
    prob = replace(plan.problem, shore_value_eur_per_h=np.full(m - 1, float(w)))
    lp = solve_schedule(prob)
    lp_cost = evaluate_schedule(prob, dep_h=lp.dep_h, arr_h=lp.arr_h)
    lp_tax = sum(
        t.eur(lp.dep_h[i] - lp.arr_h[i - 1], pax) for i, t in enumerate(taxes, start=1) if t
    )

    slots = retimed_slots(
        c.router,
        c.gw,
        c.cm,
        plan,
        c.ets,
        c.settings,
        h_max_m=c.h_max_m,
        w_max_kn=c.w_max_kn,
    )
    try:
        graph = time_graph(prob, slots, step_h=step_min / 60.0, taxes=taxes, pax=pax)
        dag = solve_dag(prob, graph)
    except ScheduleInfeasible as exc:
        print(exc)
        sys.exit(1)
    bad = unsafe_legs(
        plan, c.router, c.gw, c.cm, dag, ets=c.ets, h_max_m=c.h_max_m, w_max_kn=c.w_max_kn
    )
    if bad:
        names = ", ".join(f"{k} ({prob.legs[k - 1].a} → {prob.legs[k - 1].b})" for k in bad)
        print(
            "M2-DAG : l'horaire retenu dépasse H_max / W_max aux vitesses réelles "
            f"sur le(s) leg(s) {names}"
        )
        sys.exit(1)
    t0 = time.perf_counter()
    pi_bf, _ = bellman_ford(len(graph.labels), graph.arcs, graph.source)
    bf_s = time.perf_counter() - t0

    sched = _schedule_table(prob, (lp.dep_h, lp.arr_h), lp_cost, dag)
    print(_TITLE)
    print(_printable(sched).to_string(index=False))
    print(f"Coût exact PL (€) : {lp_cost.total_eur:.2f}")
    print(f"Coût exact DAG (€) : {dag.cost.total_eur:.2f}")
    print(f"Écart DAG − PL (€) : {dag.cost.total_eur - lp_cost.total_eur:.2f}")
    print(f"Taxe de croisière (€) : DAG {dag.tax_eur:.2f} ; PL aux mêmes taux {lp_tax:.2f}")
    pl_obj, dag_obj = lp_cost.total_eur + lp_tax, dag.cost.total_eur + dag.tax_eur
    print(f"Objectif avec taxe PL (€) : {pl_obj:.2f}")
    print(f"Objectif avec taxe DAG (€) : {dag_obj:.2f}")
    print(f"Écart avec taxe DAG − PL (€) : {dag_obj - pl_obj:.2f}")
    if w != 0.0:
        print(
            "dont valeur à terre −w·h PL / DAG (€) : "
            f"{-lp_cost.shore_value_eur:.2f} / {-dag.cost.shore_value_eur:.2f}"
        )
        print(
            "Coût monétaire (carburant + ETS + quai) PL / DAG (€) : "
            f"{lp_cost.total_eur + lp_cost.shore_value_eur:.2f} / "
            f"{dag.cost.total_eur + dag.cost.shore_value_eur:.2f}"
        )
    print(f"Heures à terre PL / DAG : {lp_cost.ashore_h:.2f} / {dag.cost.ashore_h:.2f}")

    z = dag.path_eur
    ranks_ok = abs(z - float(pi_bf[graph.target])) <= RANK_TOL * max(1.0, abs(z))
    print(f"Graphe temporel au pas de {step_min:g} min (w = {w:g} €/h, {pax:g} passagers)")
    print(f"Nœuds : {len(graph.labels)} ; Arcs : {len(graph.arcs)}")
    print(f"Arcs élagués (H_max / W_max) par leg : {', '.join(map(str, graph.unsafe_arcs))}")
    print(f"Arcs négatifs : {graph.negative_arcs}")
    print(
        f"Construction (s) : {graph.build_s:.3f} ; Rangs (s) : {dag.solve_s:.3f} ; "
        f"Bellman-Ford (s) : {bf_s:.3f}"
    )
    print(
        "Rangs = Bellman-Ford"
        if ranks_ok
        else f"Rangs ≠ Bellman-Ford : {z:.6f} € contre {float(pi_bf[graph.target]):.6f} €"
    )

    br = bracket(
        prob,
        tangents=dag_cfg["bracket_tangents"],
        steps_h=[s / 60.0 for s in dag_cfg["bracket_steps_min"]],
    )
    br_ok = bracket_ok(br)
    print("Encadrement E2 (météo figée au point fixe)")
    br_print = br.copy()
    br_print["Écart relatif"] = br_print["Écart relatif"].map("{:.3%}".format)
    print(_printable(br_print).to_string(index=False))

    OUT_DIR.mkdir(exist_ok=True)
    stem = _stem(c, output_stem(args.scenario, args.h_max, args.egcs, c.egcs_default, prefix="dag"))
    sched.to_csv(OUT_DIR / f"{stem}_schedule.csv", index=False)
    br[BRACKET_COLUMNS].to_csv(OUT_DIR / f"{stem}_bracket.csv", index=False)
    print(OUT_DIR / f"{stem}_schedule.csv")
    print(OUT_DIR / f"{stem}_bracket.csv")
    if not br_ok:
        print(
            "Encadrement E2 violé : un PL dépasse OPT, un DAG passe sous le PL affiné "
            "ou une suite n'est pas monotone"
        )
    if not (ranks_ok and br_ok):
        sys.exit(1)


if __name__ == "__main__":
    main()
