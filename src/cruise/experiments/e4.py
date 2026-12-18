"""E4 — regulation: EUA price sweep (routes fixed), ETS factor by leg, phase-in years."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np
import pandas as pd

from cruise.experiments.common import Env, ExperimentResult, rebuild_context, safe
from cruise.models import m2
from cruise.models.m2 import CruisePlan
from cruise.models.m2_lp import active_duals, evaluate_schedule, solve_schedule
from cruise.viz.figures import eua_figure

SPEEDS_COLUMNS = ["EUA (€/t)", "Leg", "φ ETS", "Vitesse (kn)"]
TOTALS_COLUMNS = [
    "EUA (€/t)",
    "Carburant (t)",
    "Coût ETS (€)",
    "Coût total (€)",
    "Heures à terre",
]
DUALS_COLUMNS = ["EUA (€/t)", "Contrainte", "Dual (€/h)"]
PHASE_IN_COLUMNS = [
    "Année",
    "φ par leg",
    "Coût ETS (€)",
    "Coût total (€)",
    "Carburant (t)",
    "Statut",
]


def eua_sweep(plan: CruisePlan, eua_values: Sequence[float]) -> dict[str, pd.DataFrame]:
    """Re-solve `plan.problem` at each EUA price, tangents (hence routes) of `plan` fixed.

    Returns:
        "speeds": per price and leg, φ and speed; "totals": per price, fuel, ETS and total cost,
        hours ashore of the exact-curve evaluation; "duals": binding rows with their dual (€/h).
    """
    speeds, totals, duals = [], [], []
    for x in eua_values:
        prob = replace(plan.problem, eua_eur=float(x))
        sched = solve_schedule(prob, taus=plan.schedule.taus)
        cost = evaluate_schedule(prob, dep_h=sched.dep_h, arr_h=sched.arr_h)
        for k, leg in enumerate(prob.legs):
            speeds.append([float(x), f"{leg.a} → {leg.b}", leg.ets_factor, float(cost.v_kn[k])])
        totals.append(
            [float(x), cost.fuel_t, cost.ets_eur, cost.total_eur, cost.ashore_h],
        )
        duals += [[float(x), h.row, h.dual_eur_per_h] for h in active_duals(prob, sched)]
    return {
        "speeds": pd.DataFrame(speeds, columns=SPEEDS_COLUMNS),
        "totals": pd.DataFrame(totals, columns=TOTALS_COLUMNS),
        "duals": pd.DataFrame(duals, columns=DUALS_COLUMNS),
    }


def phase_in_table(plans: Mapping[int, CruisePlan | str]) -> pd.DataFrame:
    """One row per year: φ by leg and the optimised costs; a failed year is its message."""
    rows = []
    for year, plan in plans.items():
        if isinstance(plan, str):
            rows.append([year, "—", np.nan, np.nan, np.nan, plan])
            continue
        c = plan.optimised
        phis = " / ".join(str(round(float(leg.ets_factor), 3)) for leg in plan.problem.legs)
        rows.append([year, phis, c.ets_eur, c.total_eur, c.fuel_t, ""])
    return pd.DataFrame(rows, columns=PHASE_IN_COLUMNS)


def _sweep_or_empty(plan: CruisePlan | None, values: Sequence[float]) -> dict[str, pd.DataFrame]:
    if plan is None:
        cols = {"speeds": SPEEDS_COLUMNS, "totals": TOTALS_COLUMNS, "duals": DUALS_COLUMNS}
        return {k: pd.DataFrame(columns=c) for k, c in cols.items()}
    return eua_sweep(plan, values)


def run(env: Env) -> ExperimentResult:
    """E4: EUA sweep on calm and on the storm scenario, then the phase-in years on calm."""
    exp = env.cfg["experiments"]
    values = [float(v) for v in exp["eua_sweep_eur"]]
    storm = exp["storm_scenario"]
    tables: dict[str, pd.DataFrame] = {}
    figures = {}
    notes = [
        "Hypothèse : vitesses plus élevées sur les legs à 50 % (KKT §4) ; coût carbone croissant",
        "Conclusion légitime : sensibilité de la décision aux règles",
        "Balayage EUA : routes et tangentes du plan fixées, seul le prix change.",
        "Scrubbers « hybrid » uniquement : le suivi de Q9 `in_force_from` reste à faire.",
    ]
    for scenario, with_duals in (("calm", True), (storm, False)):
        plan, err = safe(lambda s=scenario: env.plan(s))
        t = _sweep_or_empty(plan, values)
        tables[f"speeds_{scenario}"] = t["speeds"]
        tables[f"totals_{scenario}"] = t["totals"]
        if with_duals:
            tables[f"duals_{scenario}"] = t["duals"]
        figures[f"eua_{scenario}"] = eua_figure(t["speeds"])
        if err:
            notes.append(f"Scénario {scenario} sans plan : {err}")

    c = env.context("calm")
    plans: dict[int, CruisePlan | str] = {}
    for year in exp["phase_in_years"]:
        cy = rebuild_context(c, env.driver, year=int(year))
        plan, err = safe(lambda cy=cy: m2.plan_with(cy, cy.h_max_m))
        plans[int(year)] = err if plan is None else plan
    tables["phase_in"] = phase_in_table(plans)
    title = "Réglementation — prix EUA, φ, phase-in"
    return ExperimentResult("E4", title, tables, figures, tuple(notes))
