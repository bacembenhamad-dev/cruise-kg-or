"""E2 — bracketing PL_J <= OPT <= DAG_Δ on static weather (spec §9.1)."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np
import pandas as pd

from cruise.data.seed_files import load_parameters
from cruise.experiments.common import Env, ExperimentResult, safe
from cruise.models.lp_slice import lp_slice, lp_slice_table
from cruise.models.m2 import CruisePlan
from cruise.models.m2_dag import BRACKET_COLUMNS, bracket, bracket_ok
from cruise.viz.figures import bracket_figure, lp_slice_figure

SCENARIOS = ("calm", "mistral_2025_03")


def bracket_tables(
    plans: Mapping[str, CruisePlan],
    tangents: Sequence[int],
    steps_min: Sequence[float],
    *,
    w_eur_per_h: float | None = None,
) -> pd.DataFrame:
    """E2 bracketing of each plan's problem, as `dag_check` brackets it.

    Args:
        plans: plan per scenario name.
        tangents: nested tangent counts J of the PL.
        steps_min: nested time steps Δ of the DAG, in minutes.
        w_eur_per_h: value of an hour ashore; None reads `shore_value_eur_per_h` from the seed.

    Returns:
        `bracket` rows of every scenario, with `Scénario` first and `Encadrement vérifié` last
        (`bracket_ok` of that scenario's rows).
    """
    w = (
        float(load_parameters()["shore_value_eur_per_h"].value)
        if w_eur_per_h is None
        else w_eur_per_h
    )
    frames = []
    for name, plan in plans.items():
        m = len(plan.problem.legs)
        prob = replace(plan.problem, shore_value_eur_per_h=np.full(m - 1, float(w)))
        df = bracket(prob, tangents=tangents, steps_h=[s / 60.0 for s in steps_min])
        df.insert(0, "Scénario", name)
        df["Encadrement vérifié"] = bracket_ok(df)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def run(env: Env) -> ExperimentResult:
    """E2 on the calm and Mistral fixed points, over the config grids; a scenario whose plan or
    bracket fails on a model error is left out with a note."""
    dag = env.cfg["dag"]
    notes = [
        "Hypothèse : PL ≤ OPT ≤ DAG, écart → 0",
        "Conclusion légitime : cohérence mathématique des deux méthodes",
    ]
    frames = {}
    for s in SCENARIOS:
        df, err = safe(
            lambda s=s: bracket_tables(
                {s: env.plan(s)}, dag["bracket_tangents"], dag["bracket_steps_min"]
            )
        )
        if df is None:
            notes.append(f"Scénario {s} ignoré : {err}")
        else:
            frames[s] = df
    bracket_df = (
        pd.concat(frames.values(), ignore_index=True)
        if frames
        else pd.DataFrame(columns=["Scénario", *BRACKET_COLUMNS, "Encadrement vérifié"])
    )
    figures = {f"bracket_{s}": bracket_figure(df, s) for s, df in frames.items()}
    tables = {"bracket": bracket_df}
    try:
        sl, err = safe(
            lambda: lp_slice(
                (plan := env.plan("calm")).problem,
                plan.schedule,
                env.cfg["experiments"]["lp_slice_call"],
                env.cfg["experiments"]["lp_slice_grid"],
            )
        )
    except ValueError as exc:  # unknown call, empty slice or bad grid: the slice only is skipped
        sl, err = None, str(exc)
    if sl is None:
        notes.append(f"Coupe à 2 legs ignorée : {err}")
    else:
        tables["lp2d"] = lp_slice_table(sl)
        figures["lp2d"] = lp_slice_figure(sl)
        notes.append(
            "Coupe à 2 legs : coût exact (pas les tangentes), départ de l'escale précédente "
            "et arrivée à la suivante fixés à l'optimum M2."
        )
    return ExperimentResult("E2", "Encadrement PL ≤ OPT ≤ DAG", tables, figures, tuple(notes))
