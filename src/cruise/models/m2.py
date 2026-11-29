"""M2 tables, header and warnings (French): published schedule vs the M2-PL schedule.

Tables keep full precision; round for printing with `m1._printable`.
"""

import numpy as np
import pandas as pd

from cruise.models.m1 import leg_warnings, run_header
from cruise.models.m2_lp import active_duals, value_of_hour
from cruise.models.routing import RoutingContext
from cruise.models.schedule import CruisePlan, M2Settings
from cruise.weather.snapshot import WeatherSnapshot

LEG_COLUMNS = [
    "Leg",
    "De",
    "À",
    "nm",
    "Départ publié (h)",
    "Départ M2 (h)",
    "Arrivée publiée (h)",
    "Arrivée M2 (h)",
    "Vitesse publiée (kn)",
    "Vitesse M2 (kn)",
    "Part ETS",
    "Carburant publié (t)",
    "Carburant M2 (t)",
    "Coût publié (€)",
    "Coût M2 (€)",
    "Écart tangentes (%)",
]
CALL_COLUMNS = [
    "N°",
    "Port",
    "Arrivée publiée (h)",
    "Arrivée M2 (h)",
    "Départ publié (h)",
    "Départ M2 (h)",
    "Durée publiée (h)",
    "Durée M2 (h)",
    "Part ETS à quai",
    "Boucle ouverte interdite",
    "Carburant à quai M2 (t)",
    "Coût à quai M2 (€)",
]
TOTAL_COLUMNS = ["Indicateur", "Publié", "M2", "Écart", "Écart (%)"]
TOTAL_ROWS = [
    "Carburant (t)",
    "CO₂ (t)",
    "Coût carburant (€)",
    "Coût ETS (€)",
    "Coût total (€)",
    "Heures à terre",
]
HOUR_COLUMNS = ["Contrainte", "Dual (€/h)", "Diff. finie +δ (€/h)", "Diff. finie −δ (€/h)"]

_RELAXED = "(gain si relâchée d'1 h)"
_WINDOW_LABELS = {
    "arr_hi": "Arrivée au plus tard à",
    "arr_lo": "Arrivée au plus tôt à",
    "dep_hi": "Départ au plus tard de",
    "dep_lo": "Départ au plus tôt de",
}


def row_label(name: str, ports: list[str]) -> str:
    """French label of an LP row; `ports` are the call port ids 0..m.

    Raises:
        ValueError: for a row name outside the stay, cruise-hour, window and speed families.
    """
    if name == "t_end":
        return "Heure de croisière en plus (gain)"
    family, _, idx = name.rpartition("_")
    if not idx.isdigit():
        raise ValueError(f"unknown row {name!r}")
    i = int(idx)
    if family == "stay":
        return f"Heure d'escale obligatoire en plus à {ports[i]} (coût)"
    if family in _WINDOW_LABELS:
        return f"{_WINDOW_LABELS[family]} {ports[i]} {_RELAXED}"
    if family in ("vmax", "vmin"):
        return f"Vitesse {family[1:]}, trajet {i} {_RELAXED}"
    raise ValueError(f"unknown row {name!r}")


def m2_legs_table(plan: CruisePlan) -> pd.DataFrame:
    """One row per leg: published vs M2 hours, speed, fuel (propulsion + hotel at sea) and cost.

    "Écart tangentes (%)" = 100 (exact - y) / exact on the propulsion fuel.
    """
    pub, opt, sch = plan.published, plan.optimised, plan.schedule
    exact = opt.prop_fuel_t
    rows = []
    for k, leg in enumerate(plan.problem.legs):
        rows.append(
            [
                leg.seq,
                leg.a,
                leg.b,
                leg.nm,
                plan.pub_dep_h[k],
                sch.dep_h[k],
                plan.pub_arr_h[k],
                sch.arr_h[k],
                pub.v_kn[k],
                opt.v_kn[k],
                leg.ets_factor,
                pub.prop_fuel_t[k] + pub.hotel_sea_fuel_t[k],
                opt.prop_fuel_t[k] + opt.hotel_sea_fuel_t[k],
                pub.leg_eur[k],
                opt.leg_eur[k],
                100.0 * (exact[k] - sch.fuel_lp_t[k]) / exact[k],
            ]
        )
    return pd.DataFrame(rows, columns=LEG_COLUMNS)


def m2_calls_table(plan: CruisePlan) -> pd.DataFrame:
    """One row per call with a stay (calls 1..m-1): published vs M2 hours and berth burn."""
    opt, sch = plan.optimised, plan.schedule
    rows = []
    for i, stay in enumerate(plan.problem.stays, start=1):
        pa, pd_ = plan.pub_arr_h[i - 1], plan.pub_dep_h[i]
        ma, md = sch.arr_h[i - 1], sch.dep_h[i]
        rows.append(
            [
                i,
                stay.port_id,
                pa,
                ma,
                pd_,
                md,
                pd_ - pa,
                md - ma,
                stay.ets_factor,
                stay.open_loop_banned,
                opt.berth_fuel_t[i - 1],
                opt.stay_eur[i - 1],
            ]
        )
    return pd.DataFrame(rows, columns=CALL_COLUMNS)


def m2_totals_table(plan: CruisePlan) -> pd.DataFrame:
    """Published vs M2 cruise totals, with the difference M2 - published and its percentage."""
    pub, opt = plan.published, plan.optimised
    keys = ["fuel_t", "co2_t", "fuel_eur", "ets_eur", "total_eur", "ashore_h"]
    rows = []
    for label, key in zip(TOTAL_ROWS, keys, strict=True):
        p, m = float(getattr(pub, key)), float(getattr(opt, key))
        rows.append([label, p, m, m - p, 100.0 * (m - p) / p if p else np.nan])
    return pd.DataFrame(rows, columns=TOTAL_COLUMNS)


def hour_value_table(plan: CruisePlan, ports: list[str]) -> pd.DataFrame:
    """Value of an hour: the stays and the cruise end, then every binding window or speed row.

    Differences are `HourValue.plus_eur_per_h` and `minus_eur_per_h` unchanged (NaN where the
    re-solve is infeasible); each row's sense is documented on `HourValue`.
    """
    values = value_of_hour(plan.problem, plan.schedule) + active_duals(plan.problem, plan.schedule)
    rows = [
        [row_label(v.row, ports), v.dual_eur_per_h, v.plus_eur_per_h, v.minus_eur_per_h]
        for v in values
    ]
    return pd.DataFrame(rows, columns=HOUR_COLUMNS)


def m2_header(
    plan: CruisePlan,
    snap: WeatherSnapshot,
    settings: M2Settings,
    egcs: str,
    h_max_m: float,
    w_max_kn: float,
    ctx: RoutingContext,
) -> list[str]:
    """M1 header lines plus the M2 assumptions, fixed-point outcome and LP gap."""
    prob = plan.problem
    lines = run_header(snap, h_max_m, w_max_kn, egcs, ctx)
    lines.append(
        f"Fenêtres : horaires publiés ± {settings.window_tol_h:g} h ; "
        "escale minimale = durée publiée (supposé)"
    )
    if plan.legs[-1].arr_h is None:
        lines.append(
            f"Arrivée finale à {prob.legs[-1].b} non publiée : T_end = {prob.t_end_h:.2f} h "
            "(vitesse moyenne des autres trajets, supposé)"
        )
    shore = ", ".join(settings.shore_power_ports) or "aucun"
    lines.append(
        f"Vitesses {settings.v_min_kn:g}–{settings.v_max_kn:g} kn ; {settings.tangents} "
        f"tangentes ; hôtel {settings.p_hotel_mw:g} MW ; courant de quai : {shore}"
    )
    state = "convergé" if plan.converged else "non convergé"
    lines.append(
        f"Point fixe M1 ↔ M2 : {plan.passes} passe(s), {state} (écart max {plan.max_shift_h:.2f} h)"
    )
    exact = plan.optimised.total_eur
    gap = (exact - plan.schedule.objective_eur) / exact  # tangents under-estimate: >= 0
    lines.append(f"Écart PL / coût exact : {gap:.2%}")
    return lines


def m2_warnings(plan: CruisePlan, h_max_m: float, w_max_kn: float) -> list[str]:
    """Fixed-point non-convergence warning, then the M1 leg warnings of the last pass."""
    lines = []
    if not plan.converged:
        lines.append(
            f"Point fixe M1 ↔ M2 non convergé après {plan.passes} passes "
            f"(écart max {plan.max_shift_h:.2f} h) : routes et horaires peuvent différer"
        )
    return lines + leg_warnings(plan.legs, plan.routes, h_max_m, w_max_kn)
