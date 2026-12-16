"""Immutable record of one optimisation run, and the side-by-side comparison of two runs."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
import shapely

from cruise.data.seed_files import Param
from cruise.models.m2_lp import HourValue, Schedule, ScheduleCost, ScheduleProblem
from cruise.models.routing import LegRoute
from cruise.models.schedule import M2Settings

RUN_KINDS = ("optimised", "pareto")
TOTAL_KEYS = (
    "nm",
    "fuel_t",
    "co2_t",
    "fuel_eur",
    "ets_eur",
    "total_eur",
    "ashore_h",
    "exposure_h",
    "max_hs_m",
    "lp_gap",
)
TOTAL_LABELS: dict[str, str] = dict(
    zip(
        TOTAL_KEYS,
        (
            "Distance (nm)",
            "Carburant (t)",
            "CO₂ (t)",
            "Coût carburant (€)",
            "Coût ETS (€)",
            "Coût total (€)",
            "Heures à terre",
            "Heures au-dessus de H_comf",
            "Hs max (m)",
            "Écart PL / exact",
        ),
        strict=True,
    )
)


@dataclass(frozen=True)
class LegRecord:
    """One leg of a run: route totals, schedule hours and cost."""

    seq: int
    a: str
    b: str
    nm: float
    dep_h: float
    arr_h: float
    v_kn: float
    fuel_t: float
    co2_t: float
    eur: float
    ets_factor: float
    max_hs_m: float
    within_limits: bool
    wkt: str


@dataclass(frozen=True)
class RunRecord:
    """One run: its parameters and their hash, totals, legs and duals."""

    run_id: str
    kind: str
    scenario_id: str
    params: dict[str, float | int | str | bool | None]
    params_hash: str
    totals: dict[str, float]
    legs: tuple[LegRecord, ...]
    duals: dict[str, float]
    converged: bool

    def __post_init__(self) -> None:
        """Validate the kind and the totals keys, so `dataclasses.replace` is checked too.

        Raises:
            ValueError: for a kind outside RUN_KINDS or totals keys other than TOTAL_KEYS.
        """
        if self.kind not in RUN_KINDS:
            raise ValueError(f"kind must be one of {RUN_KINDS}, got {self.kind!r}")
        if set(self.totals) != set(TOTAL_KEYS):
            raise ValueError(f"totals keys must be {TOTAL_KEYS}, got {tuple(self.totals)}")


def run_id(itinerary_id: str, kind: str, stem: str, epsilon_h: float | None = None) -> str:
    """Run identifier `itinerary:kind:stem`, plus `:epsNN.NN` for an ε-constraint point."""
    rid = f"{itinerary_id}:{kind}:{stem}"
    return rid if epsilon_h is None else f"{rid}:eps{epsilon_h:.2f}"


def run_params(
    settings: M2Settings,
    *,
    scenario_id: str,
    egcs: str,
    h_max_m: float,
    w_max_kn: float,
    eua_eur: float,
    ashore_min_h: float | None,
) -> dict:
    """The flat parameter dict of a run: scenario inputs plus every M2 setting."""
    return {
        "scenario_id": scenario_id,
        "egcs": egcs,
        "h_max_m": h_max_m,
        "w_max_kn": w_max_kn,
        "eua_eur": eua_eur,
        "ashore_min_h": ashore_min_h,
        "window_tol_h": settings.window_tol_h,
        "v_min_kn": settings.v_min_kn,
        "v_max_kn": settings.v_max_kn,
        "p_hotel_mw": settings.p_hotel_mw,
        "tangents": settings.tangents,
        "refine_tangents": settings.refine_tangents,
        "max_passes": settings.max_passes,
        "tol_h": settings.tol_h,
        "shore_power_ports": ",".join(settings.shore_power_ports),
    }


def params_hash(params: dict, seed_params: dict[str, Param], fields_sha256: str) -> str:
    """sha256 of the run parameters, every seed parameter value and the weather fields hash."""
    payload = {
        "run": params,
        "seed": {name: seed_params[name].value for name in sorted(seed_params)},
        "weather": fields_sha256,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def run_record(
    *,
    kind: str,
    run_id: str,
    scenario_id: str,
    params: dict,
    params_hash: str,
    problem: ScheduleProblem,
    schedule: Schedule,
    cost: ScheduleCost,
    routes: list[LegRoute],
    duals: list[HourValue],
    converged: bool,
) -> RunRecord:
    """Build the record of a solved plan: per-leg values, totals and the LP duals."""
    legs = []
    for k, (leg, route) in enumerate(zip(problem.legs, routes, strict=True)):
        prop, hotel = float(cost.prop_fuel_t[k]), float(cost.hotel_sea_fuel_t[k])
        legs.append(
            LegRecord(
                seq=leg.seq,
                a=route.a,
                b=route.b,
                nm=route.nm,
                dep_h=float(schedule.dep_h[k]),
                arr_h=float(schedule.arr_h[k]),
                v_kn=float(schedule.v_kn[k]),
                fuel_t=prop + hotel,
                co2_t=prop * leg.prop.cf + hotel * leg.hotel.cf,
                eur=float(cost.leg_eur[k]),
                ets_factor=leg.ets_factor,
                max_hs_m=route.max_hs_m,
                within_limits=route.within_limits,
                wkt=shapely.to_wkt(route.line, rounding_precision=5),
            )
        )
    totals = {
        "nm": float(sum(r.nm for r in routes)),
        "fuel_t": cost.fuel_t,
        "co2_t": cost.co2_t,
        "fuel_eur": cost.fuel_eur,
        "ets_eur": cost.ets_eur,
        "total_eur": cost.total_eur,
        "ashore_h": cost.ashore_h,
        "exposure_h": float(sum(r.exposure_h for r in routes)),
        "max_hs_m": float(np.fmax.reduce([r.max_hs_m for r in routes])),
        "lp_gap": (cost.total_eur - schedule.objective_eur) / cost.total_eur,
    }
    return RunRecord(
        run_id=run_id,
        kind=kind,
        scenario_id=scenario_id,
        params=params,
        params_hash=params_hash,
        totals=totals,
        legs=tuple(legs),
        duals={hv.row: hv.dual_eur_per_h for hv in duals},
        converged=converged,
    )


def compare_runs(a: RunRecord, b: RunRecord) -> dict[str, pd.DataFrame]:
    """Side-by-side French tables of two runs: params, totals, legs and duals.

    Raises:
        ValueError: when the two runs do not have the same (seq, a, b) legs.
    """
    from cruise.models.m2 import row_label

    keys_a = [(leg.seq, leg.a, leg.b) for leg in a.legs]
    keys_b = [(leg.seq, leg.a, leg.b) for leg in b.legs]
    if keys_a != keys_b:
        raise ValueError(f"les deux runs n'ont pas les mêmes trajets : {keys_a} / {keys_b}")

    names = list(a.params) + [n for n in b.params if n not in a.params]
    params = pd.DataFrame(
        [
            [n, a.params.get(n), b.params.get(n)]
            for n in names
            if a.params.get(n) != b.params.get(n)
        ],
        columns=["Paramètre", "A", "B"],
    )

    rows = []
    for key in TOTAL_KEYS:
        va, vb = a.totals[key], b.totals[key]
        pct = 100 * (vb - va) / va if va != 0 else float("nan")
        rows.append([TOTAL_LABELS[key], va, vb, vb - va, pct])
    totals = pd.DataFrame(rows, columns=["Indicateur", "A", "B", "B − A", "Écart (%)"])

    legs = pd.DataFrame(
        [
            [
                la.seq,
                la.a,
                la.b,
                la.dep_h,
                lb.dep_h,
                la.v_kn,
                lb.v_kn,
                lb.v_kn - la.v_kn,
                la.nm,
                lb.nm,
            ]
            for la, lb in zip(a.legs, b.legs, strict=True)
        ],
        columns=[
            "Leg",
            "De",
            "À",
            "Départ A (h)",
            "Départ B (h)",
            "Vitesse A (kn)",
            "Vitesse B (kn)",
            "Δ vitesse (kn)",
            "nm A",
            "nm B",
        ],
    )

    ports = [a.legs[0].a] + [leg.b for leg in a.legs] if a.legs else []
    row_names = list(a.duals) + [n for n in b.duals if n not in a.duals]
    nan = float("nan")
    duals = pd.DataFrame(
        [[row_label(n, ports), a.duals.get(n, nan), b.duals.get(n, nan)] for n in row_names],
        columns=["Contrainte", "A (€/h)", "B (€/h)"],
    )
    return {"params": params, "totals": totals, "legs": legs, "duals": duals}
