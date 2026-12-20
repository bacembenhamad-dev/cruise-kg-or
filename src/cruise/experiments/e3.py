"""E3 — Mistral storm replay: M3 options and choice, H_max sweep, published vs chosen routes."""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from cruise.data.fleet import load_ports
from cruise.data.zones import load_land
from cruise.experiments.common import Env, ExperimentResult
from cruise.models import m2
from cruise.models.pareto import ComfortPoint, comfort_front, comfort_table
from cruise.models.recover import OPTION_COLUMNS, RecoveryRun, option_table, recover_run
from cruise.viz.maps import published_legs, routes_map
from cruise.weather.snapshot import SnapshotError

CHOICE_COLUMNS = [
    "Situation",
    "Port",
    "Mesure choisie",
    "Coût total (€)",
    "Hs max (m)",
    "Exposition (h)",
    "Retard max (h)",
]
NO_OPTION = "aucune option faisable"
LAND_TOLERANCE = 0.01  # display-only simplification, as `app.data.land`


def sweep_table(points: Sequence[ComfortPoint]) -> pd.DataFrame:
    """`comfort_table` with its "ok" status written "faisable"; failures keep their reason."""
    df = comfort_table(list(points))
    df["Statut"] = df["Statut"].replace("ok", "faisable")
    return df


def storm_tables(run: RecoveryRun) -> dict[str, pd.DataFrame]:
    """The M3 option tables of a storm run and one choice row per solved situation.

    Returns:
        "options": `option_table` of each solved situation, `Situation` first; "choice": the
        chosen measure and its totals, NaNs and "aucune option faisable" without a chosen option.
    """
    frames = []
    rows = []
    for s in run.solved:
        df = option_table(s.results, s.chosen)
        df.insert(0, "Situation", s.situation.rule_id)
        frames.append(df)
        b = s.chosen
        if b is None:
            rows.append([s.situation.rule_id, s.port, NO_OPTION, *[np.nan] * 4])
        else:
            rows.append(
                [
                    s.situation.rule_id,
                    s.port,
                    b.option.label,
                    b.total_eur,
                    b.max_hs_m,
                    b.exposure_h,
                    b.lateness_h,
                ]
            )
    options = (
        pd.concat(frames, ignore_index=True)
        if frames
        else pd.DataFrame(columns=["Situation", *OPTION_COLUMNS])
    )
    return {"options": options, "choice": pd.DataFrame(rows, columns=CHOICE_COLUMNS)}


def run(env: Env) -> ExperimentResult:
    """E3 on the configured storm scenario: H_max sweep, then the M3 recovery at the storm H_max."""
    exp = env.cfg["experiments"]
    storm, h_storm = exp["storm_scenario"], float(exp["storm_h_max_m"])
    c = env.context(storm)
    points = comfort_front(lambda h: m2.plan_with(c, h), exp["h_max_sweep_m"])
    snapshot_error = ""
    try:
        rec = recover_run(
            env.context(storm, h_storm), env.driver, closed=[], situations=["STORM_LEG"]
        )
    except SnapshotError as exc:
        rec, snapshot_error = RecoveryRun([], [], []), str(exc)
    tables = {**storm_tables(rec), "h_max_sweep": sweep_table(points)}

    chosen = next((s.chosen for s in rec.solved if s.chosen is not None), None)
    series = {"Publié": published_legs(c.router.graph, c.calls, c.zones)}
    stops = {x.port_id for x in c.calls}
    if chosen is not None:
        series["Option choisie"] = [r.line for r in chosen.routes]
        stops |= {x.port_id for x in chosen.option.calls}
    ports = load_ports()
    land = load_land().simplify(LAND_TOLERANCE, preserve_topology=True)
    figures = {
        "routes": routes_map(
            series,
            ports[ports["id"].isin(stops)],
            land,
            title="E3 — Tempête (Mistral rejoué) : route publiée et mesure retenue",
        )
    }

    notes = [
        "Hypothèse : élagage d'arcs ; contournement, décalage du départ (DAG) ou mesure M3 ; "
        "aucune violation de H_safe",
        "Conclusion légitime : valeur de la prise en compte de la météo dans ce scénario",
        f"H_max = {h_storm:.1f} m pour la reprise M3 : valeur de sensibilité [H], "
        "pas une limite de la compagnie.",
        "La météo est un rejeu (Mistral 28–31/03/2025), pas une observation de cette croisière.",
    ]
    if snapshot_error:
        notes.append(f"Météo hors de la fenêtre du scénario : {snapshot_error}")
    elif not rec.solved:
        notes.append("Aucune situation STORM_LEG détectée : le plan publié reste faisable.")
    elif chosen is None:
        notes.append("Aucune option faisable : la carte ne montre que le plan publié.")
    elif any(s.chosen is None for s in rec.solved):
        notes.append("Certaines situations n'ont aucune option faisable (voir choice).")
    return ExperimentResult(
        "E3", "Tempête — rejeu Mistral 28–31/03/2025", tables, figures, tuple(notes)
    )
