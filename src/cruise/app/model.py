"""Pure helpers behind the dashboard's map and optimisation pages (no Streamlit)."""

import dataclasses
import re

import numpy as np
import pandas as pd
import shapely.wkt
from shapely.geometry import LineString

from cruise.app.badges import STATUS_LABELS, kpi_status
from cruise.data.seed_files import Param
from cruise.models.legs import published_times
from cruise.models.m2 import M2Context
from cruise.models.m2_lp import Schedule, ScheduleCost, evaluate_schedule, solve_schedule
from cruise.models.runs import TOTAL_LABELS, RunRecord
from cruise.models.schedule import CruisePlan
from cruise.weather.snapshot import WeatherSnapshot

RUN_LEG_COLUMNS = [
    "Leg",
    "De",
    "À",
    "Distance (nm)",
    "Départ (h)",
    "Arrivée (h)",
    "Vitesse (kn)",
    "Carburant (t)",
    "CO₂ (t)",
    "Coût (€)",
    "Part ETS",
    "Hs max (m)",
    "Dans les limites",
]
_EPS_SUFFIX = re.compile(r":eps[0-9.]+$")


def hour_window(snap: WeatherSnapshot) -> tuple[int, int]:
    """The first and last integer hour from T0 whose nearest snapshot time exists."""
    off = (np.datetime64(snap.replay_t0, "h") - snap.times[0]) / np.timedelta64(1, "h")
    lo = int(np.ceil(-off - 0.5))
    hi = int(np.ceil(len(snap.times) - 0.5 - off)) - 1
    return lo, hi


def resolve_lp(
    plan: CruisePlan, *, eua_eur: float, shore_value_eur_per_h: float
) -> tuple[Schedule, ScheduleCost]:
    """Re-solve the plan's M2 LP at another EUA price and hour-ashore value (routes fixed).

    The LP uses the plan's own tangent points, so at the plan's parameters it reproduces the
    plan's schedule.
    """
    m = len(plan.problem.legs)
    prob = dataclasses.replace(
        plan.problem,
        eua_eur=eua_eur,
        shore_value_eur_per_h=np.full(m - 1, shore_value_eur_per_h),
    )
    sched = solve_schedule(prob, taus=plan.schedule.taus)
    return sched, evaluate_schedule(prob, dep_h=sched.dep_h, arr_h=sched.arr_h)


def pareto_fronts(runs: pd.DataFrame, scenario: str) -> dict[str, pd.DataFrame]:
    """Saved ε-constraint points of `scenario`, one front per configuration.

    A front is named by its run ids without the trailing `:epsNN.NN`, keeping the part after
    `:pareto:`; its points are sorted by hours ashore. `{}` when there are none.
    """
    pts = runs[(runs["kind"] == "pareto") & (runs["scenario_id"] == scenario)]
    fronts: dict[str, pd.DataFrame] = {}
    for rid, grp in pts.groupby(pts["run_id"].map(lambda r: _EPS_SUFFIX.sub("", r))):
        fronts[str(rid).partition(":pareto:")[2]] = grp.sort_values("ashore_h").reset_index(
            drop=True
        )
    return dict(sorted(fronts.items()))


def clicked_run_id(selection, ids: list[str]) -> str | None:
    """The run id of the first clicked chart point (customdata scalar or list) if it is in `ids`.

    `selection` is a Plotly selection state (a mapping with a "points" list).
    """
    points = selection.get("points") if selection else None
    if not points:
        return None
    cd = points[0].get("customdata")
    if isinstance(cd, list | tuple):
        cd = cd[0] if cd else None
    return cd if cd in ids else None


def run_legs_table(rec: RunRecord) -> pd.DataFrame:
    """One French row per leg of a saved run."""
    rows = [
        [
            leg.seq,
            leg.a,
            leg.b,
            leg.nm,
            leg.dep_h,
            leg.arr_h,
            leg.v_kn,
            leg.fuel_t,
            leg.co2_t,
            leg.eur,
            leg.ets_factor,
            leg.max_hs_m,
            leg.within_limits,
        ]
        for leg in rec.legs
    ]
    return pd.DataFrame(rows, columns=RUN_LEG_COLUMNS)


RUN_LIST_LABELS = {
    "run_id": "Run",
    "kind": "Type",
    "scenario_id": "Scénario",
    "total_eur": "Coût total (€)",
    "ashore_h": "Heures à terre",
    "max_hs_m": "Hs max (m)",
    "converged": "Convergé",
    "params_hash": "Empreinte",
}
KIND_LABELS = {"optimised": "optimisé", "pareto": "Pareto"}
ZONE_ALERT_COLUMNS = [
    "Zone",
    "Hs max (m)",
    "Vent max (kn)",
    "Rafales max (kn)",
    "Heures Hs > H_comf",
    "Alerte",
]


def run_list_fr(runs: pd.DataFrame) -> pd.DataFrame:
    """The saved-run list with French headers, kinds and an 8-character hash."""
    out = runs.copy()
    out["kind"] = out["kind"].map(lambda k: KIND_LABELS.get(k, k))
    out["params_hash"] = out["params_hash"].str[:8]
    return out.rename(columns=RUN_LIST_LABELS)


def leg_lines(rec: RunRecord) -> list[LineString]:
    """The legs of a saved run as (lon, lat) lines."""
    return [shapely.wkt.loads(leg.wkt) for leg in rec.legs]


def speed_table(a: RunRecord, b: RunRecord) -> pd.DataFrame:
    """Leg speeds of two runs with the same legs, and B − A."""
    return pd.DataFrame(
        {
            "Leg": [leg.seq for leg in a.legs],
            "Vitesse A (kn)": [leg.v_kn for leg in a.legs],
            "Vitesse B (kn)": [leg.v_kn for leg in b.legs],
            "Écart (kn)": [lb.v_kn - la.v_kn for la, lb in zip(a.legs, b.legs, strict=True)],
        }
    )


def drop_lp_gap(totals: pd.DataFrame) -> pd.DataFrame:
    """`compare_runs` totals without the LP-gap row (solver noise, D11)."""
    return totals[totals.iloc[:, 0] != TOTAL_LABELS["lp_gap"]].reset_index(drop=True)


def zone_alerts_table(df: pd.DataFrame) -> pd.DataFrame:
    """`zone_conditions` output with French column names."""
    return df.set_axis(ZONE_ALERT_COLUMNS, axis=1)


def cruise_hours(c: M2Context) -> tuple[float, float]:
    """Hours from T0 to the published final arrival, clipped to the snapshot window."""
    lo, hi = hour_window(c.snap)
    _, arr = published_times(c.legs, c.dm)
    return max(0.0, float(lo)), min(float(arr[-1]), float(hi))


def spent_eur(cost: ScheduleCost) -> float:
    """Money spent (fuel + ETS + berth): the objective plus the shore-hours value it nets out."""
    return float(cost.total_eur + cost.shore_value_eur)


def with_status(totals: pd.DataFrame, params: dict[str, Param]) -> pd.DataFrame:
    """`compare_runs` totals with a "Statut" column: the weakest status behind each indicator."""
    key = {label: k for k, label in TOTAL_LABELS.items()}
    status = [STATUS_LABELS[kpi_status(key[label], params)] for label in totals["Indicateur"]]
    return totals.assign(Statut=status)
