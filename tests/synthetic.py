"""Synthetic builders shared by the tests: weather and graphs for routing, toy cruises for M2."""

import dataclasses

import numpy as np

from cruise.data.geo import haversine_nm_vec
from cruise.data.sea_graph import SeaGraph
from cruise.models.arc_cost import CostModel
from cruise.models.economics import CallEconomics, FuelMix, LegEconomics
from cruise.models.m2_lp import ScheduleProblem, schedule_problem
from cruise.weather.snapshot import UNITS, WeatherSnapshot

_H = np.timedelta64(1, "h")

TWO = dict(pub_dep_h=np.array([0.0, 23.33]), pub_arr_h=np.array([13.33, 36.67]))
THREE = dict(pub_dep_h=np.array([0.0, 23.0, 72.0]), pub_arr_h=np.array([13.0, 62.0, 86.0]))


def snapshot(lat, lon, hs, wind, t0: str = "2026-07-20T17") -> WeatherSnapshot:
    """Synthetic snapshot: `hs` and `wind` have shape (t, p), other fields are zeros."""
    hs, wind = np.asarray(hs, dtype=np.float32), np.asarray(wind, dtype=np.float32)
    t0_ = np.datetime64(t0, "h")
    fields = {v: np.zeros_like(hs) for v in UNITS}
    fields["wave_height"], fields["wind_speed_10m"] = hs, wind
    return WeatherSnapshot(
        scenario_id="synthetic",
        kind="synthetic",
        times=t0_ + np.arange(hs.shape[0]) * _H,
        lat=np.asarray(lat, dtype=float),
        lon=np.asarray(lon, dtype=float),
        fields=fields,
        replay_t0=t0_,
        manifest={},
    )


def with_storm(
    snap: WeatherSnapshot, lat, lon, radius_nm: float, hs: float = 7.0, hours=None
) -> WeatherSnapshot:
    """Copy of `snap` with wave_height = hs within radius_nm of (lat, lon), at `hours` from T0."""
    near = haversine_nm_vec(lat, lon, snap.lat, snap.lon) <= radius_nm
    n = len(snap.times)
    if hours is None:
        rows = np.arange(n)
    else:
        offset = (np.datetime64(snap.replay_t0, "h") - snap.times[0]) / _H
        rows = np.floor(offset + np.asarray(hours, dtype=float) + 0.5).astype(int)
        rows = rows[(rows >= 0) & (rows < n)]
    wave = snap.fields["wave_height"].copy()
    wave[np.ix_(rows, np.flatnonzero(near))] = hs
    return dataclasses.replace(snap, fields={**snap.fields, "wave_height": wave})


def line_graph(lats, lons) -> SeaGraph:
    """Chain of grid nodes n0, n1, ... joined by lane edges of haversine length."""
    lat, lon = np.asarray(lats, dtype=float), np.asarray(lons, dtype=float)
    n = len(lat)
    ids = [f"n{i}" for i in range(n)]
    edges = np.column_stack([np.arange(n - 1), np.arange(1, n)]).astype(np.int64)
    return SeaGraph(
        ids=ids,
        lat=lat,
        lon=lon,
        kind=np.array(["grid"] * n),
        edges=edges,
        nm=haversine_nm_vec(lat[:-1], lon[:-1], lat[1:], lon[1:]),
        edge_kind=np.array(["lane"] * (n - 1)),
        index={i: k for k, i in enumerate(ids)},
    )


def calm_leg(
    cm: CostModel, seq: int, nm: float, ets_factor: float = 1.0, p_hotel_mw: float = 12.0
) -> LegEconomics:
    """Calm leg (rho = 1) from port P{seq-1} to P{seq}, burning the base fuel."""
    base = FuelMix(cm.fuel_eur_per_t, cm.cf_fuel)
    return LegEconomics(
        seq=seq,
        a=f"P{seq - 1}",
        b=f"P{seq}",
        nm=nm,
        fuel_coef=cm.sfoc_t_per_mwh * cm.k_prop * nm,
        n_exp=cm.n_exp,
        hotel_t_per_h=cm.sfoc_t_per_mwh * p_hotel_mw,
        prop=base,
        hotel=base,
        ets_factor=ets_factor,
    )


def calm_stay(
    cm: CostModel, seq: int, ets_factor: float = 1.0, p_hotel_mw: float = 12.0
) -> CallEconomics:
    """Stay at port P{seq} burning the base fuel, no open-loop ban."""
    return CallEconomics(
        seq=seq,
        port_id=f"P{seq}",
        hotel_t_per_h=cm.sfoc_t_per_mwh * p_hotel_mw,
        fuel=FuelMix(cm.fuel_eur_per_t, cm.cf_fuel),
        ets_factor=ets_factor,
        open_loop_banned=False,
    )


def between_one_sided(hv, slack=0.02, eps=1e-6):
    """True when the HiGHS dual of `hv` lies between its two one-sided differences (± slack)."""
    lo, hi = sorted((hv.plus_eur_per_h, hv.minus_eur_per_h))
    return lo - slack * abs(lo) - eps <= hv.dual_eur_per_h <= hi + slack * abs(hi) + eps


def toy_problem(cm, nms, ets, pub, tol=1.0, tangents=12, refine=False) -> ScheduleProblem:
    """Calm toy cruise: one leg per nm and ETS share, timetable `pub` (TWO or THREE) ± tol."""
    legs = [calm_leg(cm, k, nm, e) for k, (nm, e) in enumerate(zip(nms, ets), start=1)]
    stays = [calm_stay(cm, i) for i in range(1, len(nms))]
    return schedule_problem(
        legs,
        stays,
        **pub,
        eua_eur=cm.eua_eur,
        window_tol_h=tol,
        v_min_kn=10.0,
        v_max_kn=21.8,
        tangents=tangents,
        refine=refine,
    )
