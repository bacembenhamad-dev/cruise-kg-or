"""E1 — published timetable vs M2-optimised plan, with the dual-slope Pareto front (spec §9.1)."""

from collections.abc import Collection, Mapping

import numpy as np
import pandas as pd

from cruise.experiments.common import Env, ExperimentResult, safe
from cruise.models.m2 import CruisePlan, M2Context
from cruise.models.pareto import pareto_front, pareto_table, retime_routes
from cruise.models.routing import retime_route
from cruise.viz.figures import pareto_figure, speeds_figure

TOTALS_COLUMNS = [
    "Scénario",
    "Plan",
    "Carburant (t)",
    "CO₂ (t)",
    "Coût carburant (€)",
    "Coût ETS (€)",
    "Coût total (€)",
    "Heures à terre",
    "Écart total (%)",
    "Statut",
]
LEGS_COLUMNS = [
    "Scénario",
    "Leg",
    "φ ETS",
    "Vitesse publiée (kn)",
    "Vitesse M2 (kn)",
    "Heures de mer publiées",
    "Heures de mer M2",
]
SAFETY_COLUMNS = ["Scénario", "Leg", "Départ publié (h)", "Hs max (m)", "Dans les limites"]
UNSAFE = "publié hors limites"


def totals_table(
    plans: Mapping[str, CruisePlan | str], unsafe: Collection[str] = ()
) -> pd.DataFrame:
    """Published vs M2 totals, two rows per scenario; a `str` plan is a failure message.

    `Écart total (%)` is 100 (M2 − published) / published on the M2 row. A failed scenario is one
    row of NaNs whose `Statut` is the message. The "Publié" row of a scenario in `unsafe` (its
    published plan breaks the limits at the published hours) has `Statut` "publié hors limites".
    """
    rows: list[dict] = []
    for name, plan in plans.items():
        if isinstance(plan, str):
            nan = dict.fromkeys(TOTALS_COLUMNS[2:-1], np.nan)
            rows.append({"Scénario": name, "Plan": "—", **nan, "Statut": plan})
            continue
        pub, opt = plan.published, plan.optimised
        for label, c in (("Publié", pub), ("M2", opt)):
            rows.append(
                {
                    "Scénario": name,
                    "Plan": label,
                    "Carburant (t)": c.fuel_t,
                    "CO₂ (t)": c.co2_t,
                    "Coût carburant (€)": c.fuel_eur,
                    "Coût ETS (€)": c.ets_eur,
                    "Coût total (€)": c.total_eur,
                    "Heures à terre": c.ashore_h,
                    "Écart total (%)": (
                        100.0 * (opt.total_eur - pub.total_eur) / pub.total_eur
                        if label == "M2"
                        else np.nan
                    ),
                    "Statut": UNSAFE if label == "Publié" and name in unsafe else "ok",
                }
            )
    return pd.DataFrame(rows, columns=TOTALS_COLUMNS)


def legs_table(plans: Mapping[str, CruisePlan]) -> pd.DataFrame:
    """Per leg: ETS factor, published vs M2 speed and hours at sea."""
    rows = []
    for name, plan in plans.items():
        pub, sch = plan.published, plan.schedule
        for k, leg in enumerate(plan.problem.legs):
            rows.append(
                [
                    name,
                    f"{leg.a} → {leg.b}",
                    leg.ets_factor,
                    float(pub.v_kn[k]),
                    float(plan.optimised.v_kn[k]),
                    float(plan.pub_arr_h[k] - plan.pub_dep_h[k]),
                    float(sch.arr_h[k] - sch.dep_h[k]),
                ]
            )
    return pd.DataFrame(rows, columns=LEGS_COLUMNS)


def published_safety(c: M2Context, plan: CruisePlan, scenario: str) -> pd.DataFrame:
    """Each published route of `scenario` flown at its published departure hour and speed, in the
    weather of `c`, against the limits of `c`."""
    rows = []
    legs = zip(plan.published_routes, plan.published_problem.legs, strict=True)
    for k, (route, leg) in enumerate(legs):
        r = retime_route(
            c.router,
            c.gw,
            c.cm,
            route,
            t_dep_h=float(plan.pub_dep_h[k]),
            v_kn=float(plan.published.v_kn[k]),
            ets_factor=leg.ets_factor,
            h_max_m=c.h_max_m,
            w_max_kn=c.w_max_kn,
        )
        rows.append(
            [
                scenario,
                f"{leg.a} → {leg.b}",
                float(plan.pub_dep_h[k]),
                float(r.max_hs_m),
                bool(r.within_limits),
            ]
        )
    return pd.DataFrame(rows, columns=SAFETY_COLUMNS)


def pareto_calm_table(c: M2Context, plan: CruisePlan, points: int) -> pd.DataFrame:
    """The ε-front of `plan` with its routes re-timed per point, as the pareto CLI builds it."""
    front = pareto_front(plan.problem, plan.schedule, points)
    routes = [
        retime_routes(
            c.router,
            c.gw,
            c.cm,
            p.problem,
            plan.routes,
            p.schedule,
            h_max_m=c.h_max_m,
            w_max_kn=c.w_max_kn,
        )
        for p in front
    ]
    return pareto_table(front, routes)


def run(env: Env) -> ExperimentResult:
    """E1 on the configured scenarios: totals and legs, the published plan re-checked at its
    published hours in each scenario with a plan, and the Pareto front on calm."""
    scenarios = env.cfg["experiments"]["scenarios"]
    results = {s: safe(lambda s=s: env.plan(s)) for s in scenarios}
    plans = {s: p if p is not None else msg for s, (p, msg) in results.items()}
    ok = {s: p for s, p in plans.items() if not isinstance(p, str)}
    notes = [
        "Hypothèse : gain modeste (littérature : 1–3,5 %) ; redistribution du temps entre legs",
        "Conclusion légitime : gain sous les hypothèses du modèle",
    ]
    notes += [f"Temps de résolution LP ({s}) : {p.schedule.solve_s:.2f} s" for s, p in ok.items()]

    checks: list[pd.DataFrame] = []
    unsafe: list[str] = []
    for s, p in ok.items():
        df, err = safe(lambda s=s, p=p: published_safety(env.context(s), p, s))
        if df is None:
            notes.append(f"Plan publié ({s}) non contrôlé aux heures publiées : {err}")
            continue
        checks.append(df)
        bad = df[~df["Dans les limites"]]
        if not bad.empty:
            unsafe.append(s)
            c = env.context(s)
            legs = ", ".join(
                f"{leg} (Hs max {hs:.2f} m)"
                for leg, hs in zip(bad["Leg"], bad["Hs max (m)"], strict=True)
            )
            notes.append(
                f"Plan publié hors limites ({s}, Hs ≤ {c.h_max_m:g} m, vent ≤ {c.w_max_kn:g} kn) "
                f"aux heures publiées : {legs} ; son coût n'est pas celui d'un plan sûr."
            )

    tables = {"totals": totals_table(plans, unsafe), "legs": legs_table(ok)}
    figures = {}
    part = tables["legs"]
    for s in ok:
        figures[f"speeds_{s}"] = speeds_figure(
            part[part["Scénario"] == s].reset_index(drop=True), s
        )
    if checks:
        tables["published_safety"] = pd.concat(checks, ignore_index=True)
    if "calm" in ok:
        c = env.context("calm")
        tables["pareto_calm"] = pareto_calm_table(c, ok["calm"], env.cfg["pareto"]["points"])
        figures["pareto_calm"] = pareto_figure(tables["pareto_calm"])
    return ExperimentResult("E1", "Plan publié vs optimisé", tables, figures, tuple(notes))
