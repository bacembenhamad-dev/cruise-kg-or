"""Leg and berth economics for the M2-PL schedule: the M1 route reduced to the coefficients the
linear program needs, and the per-stay berth data from Q9.

Propulsion fuel at speed v over a leg is `fuel_coef * v**(n_exp - 1)`; the hotel load burns
`hotel_t_per_h` for every hour at sea. Each fuel is a :class:`FuelMix` of the base fuel and the
compliant fuel, weighted by how much of the leg lies in an open-loop-ban zone.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from cruise.data.fleet import PortCall
from cruise.data.seed_files import SeedError
from cruise.models.arc_cost import CostModel, fuel_t
from cruise.models.routing import LegRoute


@dataclass(frozen=True)
class FuelMix:
    """Price and carbon factor of the fuel burnt in a leg or a stay."""

    eur_per_t: float
    cf: float  # tCO2 per t of fuel

    def cost_per_t(self, eua_eur: float, ets_factor: float) -> float:
        """EUR per tonne burnt: fuel price plus the covered share of its carbon."""
        return self.eur_per_t + self.cf * eua_eur * ets_factor


@dataclass(frozen=True)
class LegEconomics:
    """One leg's fuel coefficients: propulsion `fuel_coef * v**(n_exp - 1)` t, hotel per hour."""

    seq: int
    a: str
    b: str
    nm: float
    fuel_coef: float
    n_exp: float
    hotel_t_per_h: float  # SFOC * P_h
    prop: FuelMix
    hotel: FuelMix
    ets_factor: float

    def prop_fuel_t(self, sail_h: float | np.ndarray) -> float | np.ndarray:
        """Propulsion fuel in tonnes for a sailing time `sail_h` (float or array)."""
        return self.fuel_coef * (self.nm / np.asarray(sail_h, dtype=float)) ** (self.n_exp - 1.0)


@dataclass(frozen=True)
class CallEconomics:
    """One stay's hotel burn and fuel; `hotel_t_per_h` is 0 on shore power."""

    seq: int
    port_id: str
    hotel_t_per_h: float
    fuel: FuelMix
    ets_factor: float
    open_loop_banned: bool


def fuel_t_per_h(cm: CostModel, p_hotel_mw: float, v_kn: float) -> float:
    """Calm fuel burn per hour at sea in t/h: SFOC * (P_hotel + k * v^n)."""
    return cm.sfoc_t_per_mwh * (p_hotel_mw + cm.k_prop * v_kn**cm.n_exp)


def _mix(cm: CostModel, weights: np.ndarray, compliant: np.ndarray) -> FuelMix:
    """Fuel mix where `compliant` arcs burn the compliant fuel, averaged by `weights`."""
    total = float(weights.sum())
    share = float(weights[compliant].sum()) / total if total > 0.0 else 0.0
    return FuelMix(
        cm.fuel_eur_per_t + share * (cm.compliant_eur_per_t - cm.fuel_eur_per_t),
        cm.cf_fuel + share * (cm.cf_compliant - cm.cf_fuel),
    )


def leg_economics(
    cm: CostModel, route: LegRoute, seq: int, ets_factor: float, p_hotel_mw: float
) -> LegEconomics:
    """Reduce a routed leg to its fuel coefficients and fuel mixes.

    Propulsion is weighted by each arc's fuel (sea state included), the hotel load by each arc's
    length (a constant speed spends time in proportion to distance). Missing Hs reads as calm.
    """
    arc_fuel = fuel_t(cm, route.arc_nm, 1.0, route.arc_hs)  # per unit of v^(n-1)
    compliant = np.asarray(route.arc_compliant, dtype=bool)
    return LegEconomics(
        seq=seq,
        a=route.a,
        b=route.b,
        nm=route.nm,
        fuel_coef=float(arc_fuel.sum()),
        n_exp=cm.n_exp,
        hotel_t_per_h=cm.sfoc_t_per_mwh * p_hotel_mw,
        prop=_mix(cm, arc_fuel, compliant),
        hotel=_mix(cm, np.asarray(route.arc_nm, dtype=float), compliant),
        ets_factor=ets_factor,
    )


def call_economics(
    cm: CostModel,
    berths: pd.DataFrame,
    calls: list[PortCall],
    p_hotel_mw: float,
    shore_power_ports: Sequence[str] = (),
) -> list[CallEconomics]:
    """One :class:`CallEconomics` per stay (seq 1..m-1) from the Q9 rows `berths`.

    A port with an open-loop ban burns the compliant fuel at berth, others the base fuel.

    Raises:
        SeedError: when the seqs are not exactly 1..len(calls)-2 or a port differs from the
            itinerary's call at that seq.
    """
    seqs = [int(s) for s in berths["seq"]]
    if sorted(seqs) != list(range(1, len(calls) - 1)):
        raise SeedError(f"berth rows cover seqs {sorted(seqs)}, expected 1..{len(calls) - 2}")
    base = FuelMix(cm.fuel_eur_per_t, cm.cf_fuel)
    compliant = FuelMix(cm.compliant_eur_per_t, cm.cf_compliant)
    shore = set(shore_power_ports)
    out = []
    for row in berths.sort_values("seq").itertuples(index=False):
        seq = int(row.seq)
        if row.port_id != calls[seq].port_id:
            raise SeedError(
                f"berth row {seq} is {row.port_id}, the itinerary calls at {calls[seq].port_id}"
            )
        banned = bool(row.open_loop_banned)
        out.append(
            CallEconomics(
                seq=seq,
                port_id=row.port_id,
                hotel_t_per_h=0.0 if row.port_id in shore else cm.sfoc_t_per_mwh * p_hotel_mw,
                fuel=compliant if banned else base,
                ets_factor=float(row.ets_factor),
                open_loop_banned=banned,
            )
        )
    return out
