"""E6 — sensitivity of the fuel model: k, SFOC and the hotel load ±20 %, n ∈ {2.4, 3.5}; does the
M3 option ranking stay stable (spec §9.1)?"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import kendalltau

from cruise.data.fleet import load_ship
from cruise.data.seed_files import Param, load_parameters
from cruise.experiments.common import Env, ExperimentResult, rebuild_context, safe
from cruise.models import m2
from cruise.models.recover import RecoveryRun, recover_run
from cruise.models.recovery import ranked
from cruise.viz.figures import tornado_figure

COLUMNS = [
    "Perturbation",
    "Coût publié (€)",
    "Coût M2 (€)",
    "Gain (%)",
    "Option choisie (M3)",
    "Classement M3",
    "τ de Kendall",
    "Statut",
]
OK = "ok"


@dataclass(frozen=True)
class SensitivityRow:
    """One perturbation's outcome; the fields follow `COLUMNS`. `ranking` is the M3 option
    labels, best first."""

    perturbation: str
    published_eur: float
    m2_eur: float
    gain_pct: float
    chosen: str
    ranking: Sequence[str]
    tau: float
    status: str


def recalibrated_k(k_ref: float, n_ref: float, n_new: float, v_anchor_kn: float) -> float:
    """`k` that keeps the propulsion power at the anchor speed when the exponent moves from
    `n_ref` to `n_new`: `k_ref · v_anchor^(n_ref − n_new)` [C]."""
    return k_ref * v_anchor_kn ** (n_ref - n_new)


def perturbations(
    params: Mapping[str, Param], cfg: dict, v_anchor_kn: float
) -> list[tuple[str, dict[str, float]]]:
    """`("base", {})`, then each configured parameter × (1 ∓ δ), then each configured `n_exp`
    value with `k_prop` recalibrated at `v_anchor_kn`. The overrides are [H] sensitivity values."""
    exp = cfg["experiments"]
    delta = float(exp["perturbation"])
    out: list[tuple[str, dict[str, float]]] = [("base", {})]
    for name in exp["perturbed"]:
        for factor in (1.0 - delta, 1.0 + delta):
            out.append((f"{name} × {factor:.1f}", {name: params[name].value * factor}))
    k_ref, n_ref = params["k_prop"].value, params["n_exp"].value
    for n in exp["n_exp_values"]:
        out.append(
            (
                f"n_exp = {n:g}",
                {"n_exp": float(n), "k_prop": recalibrated_k(k_ref, n_ref, n, v_anchor_kn)},
            )
        )
    return out


def kendall(base: Sequence[str], other: Sequence[str]) -> float:
    """Kendall τ between two rankings over the options present in both; NaN below two."""
    common = [x for x in base if x in set(other)]
    if len(common) < 2:
        return math.nan
    pos = {x: i for i, x in enumerate(other)}
    return float(kendalltau(range(len(common)), [pos[x] for x in common]).statistic)


def sensitivity_table(rows: Sequence[SensitivityRow]) -> pd.DataFrame:
    """One row per perturbation, columns `COLUMNS`; the ranking is joined with " > "."""
    return pd.DataFrame(
        [
            [
                r.perturbation,
                r.published_eur,
                r.m2_eur,
                r.gain_pct,
                r.chosen,
                " > ".join(r.ranking),
                r.tau,
                r.status,
            ]
            for r in rows
        ],
        columns=COLUMNS,
    )


def storm_ranking(run: RecoveryRun) -> tuple[list[str], str]:
    """Labels of the feasible options of the first solved storm situation that has a choice,
    best first, and the message explaining an empty ranking."""
    for s in run.solved:
        if s.chosen is not None:
            return [r.option.label for r in ranked(s.results)], ""
    if run.solved:
        return [], "aucune option M3 faisable"
    return [], "aucune situation STORM_LEG"


def run(env: Env) -> ExperimentResult:
    """E6: each perturbation's calm plan and storm M3 ranking, compared with the base's."""
    exp = env.cfg["experiments"]
    storm, h_storm = exp["storm_scenario"], float(exp["storm_h_max_m"])

    params = load_parameters()
    anchor = load_ship().v_max_kn
    calm, storm_c = env.context("calm"), env.context(storm, h_storm)

    rows: list[SensitivityRow] = []
    base_ranking: list[str] | None = None
    for name, over in perturbations(params, env.cfg, anchor):
        c = rebuild_context(calm, env.driver, overrides=over)
        plan, err = safe(lambda c=c: m2.plan_with(c, c.h_max_m))
        pub = opt = gain = math.nan
        if plan is not None:
            pub, opt = plan.published.total_eur, plan.optimised.total_eur
            gain = 100.0 * (opt - pub) / pub
        cs = rebuild_context(storm_c, env.driver, overrides=over)
        run_, serr = safe(
            lambda cs=cs: recover_run(cs, env.driver, closed=[], situations=["STORM_LEG"])
        )
        ranking: list[str] = []
        if run_ is not None:
            ranking, serr = storm_ranking(run_)
        if base_ranking is None:
            base_ranking = ranking
            tau = 1.0 if len(ranking) >= 2 else math.nan
        else:
            tau = kendall(base_ranking, ranking)
        status = " ; ".join(m for m in (err, serr) if m) or OK
        rows.append(
            SensitivityRow(
                name, pub, opt, gain, ranking[0] if ranking else "", ranking, tau, status
            )
        )

    table = sensitivity_table(rows)
    notes = [
        "Hypothèse : classement des décisions stable",
        "Conclusion légitime : robustesse des recommandations",
        f"Perturbations de ±{100 * float(exp['perturbation']):.0f} % sur k, SFOC et la charge "
        "hôtelière, et n ∈ {2,4 ; 3,5} : valeurs de sensibilité [H], pas des mesures.",
        f"Pour n ≠ 3, k est recalibré pour garder la puissance de propulsion à {anchor:g} kn "
        "(vitesse maximale, spec §2.2) : k · v^n constant [C].",
        "Gain (%) = 100 · (coût M2 − coût publié) / coût publié, même convention que l'écart "
        "total d'E1 (négatif : M2 moins cher).",
        f"Classement M3 : options faisables de la première situation STORM_LEG de {storm} "
        f"à H_max = {h_storm:.1f} m [H], de la meilleure à la moins bonne ; τ de Kendall "
        "calculé avec le classement de la ligne base sur les options communes.",
    ]
    bad = [r for r in rows if r.status != OK]
    notes += [f"{r.perturbation} : {r.status}" for r in bad]
    figures = {"tornado": tornado_figure(table)}
    if np.isnan(table.loc[0, "Coût M2 (€)"]):  # no base plan: no reference for the bars
        figures = {}
    return ExperimentResult(
        "E6", "Sensibilité du modèle carburant", {"sensitivity": table}, figures, tuple(notes)
    )
