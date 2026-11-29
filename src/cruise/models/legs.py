"""The legs of the itinerary with their published departure hours and implied speeds."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from cruise.data.distances import DistanceMatrix
from cruise.data.fleet import PortCall
from cruise.data.seed_files import SeedError


@dataclass(frozen=True)
class LegSpec:
    """One leg: from call seq-1 to call seq, departing `t_dep_h` hours after T0 at `v_kn`.

    `speed_assumed` is True when the leg has no published arrival and `v_kn` is the mean of the
    other legs' speeds.
    """

    seq: int
    a: str
    b: str
    t_dep_h: float
    v_kn: float
    arr_h: float | None
    speed_assumed: bool


def itinerary_legs(calls: list[PortCall], dm: DistanceMatrix) -> list[LegSpec]:
    """Legs of the itinerary at the speed implied by the published schedule.

    The speed of a leg is its Pub. 151 distance divided by (arrival - previous departure). A leg
    without a published arrival takes the mean speed of the legs that have one.

    Raises:
        SeedError: a leg with no published departure or no Pub. 151 distance, a non-positive
            published sailing time, or no leg with a published arrival.
    """
    pos = {pid: k for k, pid in enumerate(dm.ids)}
    raw: list[tuple[int, str, str, float, float | None, float | None]] = []
    for prev, cur in zip(calls[:-1], calls[1:], strict=True):
        a, b = prev.port_id, cur.port_id
        if prev.dep_h is None:
            raise SeedError(f"leg {a} -> {b}: no published departure from {a}")
        i, j = pos[a], pos[b]
        if dm.kind[i, j] != "pub151":
            raise SeedError(f"leg {a} -> {b}: no published (Pub. 151) distance")
        speed = None
        if cur.arr_h is not None:
            hours = cur.arr_h - prev.dep_h
            if hours <= 0:
                raise SeedError(f"leg {a} -> {b}: published sailing time {hours} h is not > 0")
            speed = float(dm.nm[i, j]) / hours
        raw.append((cur.seq, a, b, float(prev.dep_h), cur.arr_h, speed))
    known = [r[5] for r in raw if r[5] is not None]
    if not known:
        raise SeedError("itinerary: no leg has a published arrival, so no speed is implied")
    mean = sum(known) / len(known)
    return [
        LegSpec(seq, a, b, dep, mean if v is None else v, arr, v is None)
        for seq, a, b, dep, arr, v in raw
    ]


def ets_by_leg(ets: pd.DataFrame, legs: list[LegSpec]) -> dict[int, float]:
    """ETS factor of each leg from the Q2 rows (`seq, dep, arr, ets_factor`).

    Raises:
        SeedError: naming `leg <seq>` when a leg has no row, a row has no leg, or a row's
            (dep, arr) is not the leg's (a, b).
    """
    rows = {int(r.seq): r for r in ets.itertuples(index=False)}
    by_seq = {leg.seq: leg for leg in legs}
    for seq in sorted(by_seq.keys() - rows.keys()):
        raise SeedError(f"leg {seq}: no ETS factor row in the knowledge graph")
    for seq in sorted(rows.keys() - by_seq.keys()):
        raise SeedError(f"leg {seq}: ETS factor row has no leg in the itinerary")
    for seq, leg in by_seq.items():
        r = rows[seq]
        if (r.dep, r.arr) != (leg.a, leg.b):
            raise SeedError(
                f"leg {seq}: ETS row is {r.dep} -> {r.arr}, the itinerary leg is {leg.a} -> {leg.b}"
            )
    return {seq: float(rows[seq].ets_factor) for seq in by_seq}


def published_times(legs: list[LegSpec], dm: DistanceMatrix) -> tuple[np.ndarray, np.ndarray]:
    """Published (departure, arrival) hours of every leg, each of shape (m,).

    A leg without a published arrival arrives at `t_dep_h` plus its Pub. 151 distance over `v_kn`.
    """
    pos = {pid: k for k, pid in enumerate(dm.ids)}
    dep = np.array([leg.t_dep_h for leg in legs], dtype=float)
    arr = np.array(
        [
            leg.arr_h
            if leg.arr_h is not None
            else leg.t_dep_h + float(dm.nm[pos[leg.a], pos[leg.b]]) / leg.v_kn
            for leg in legs
        ],
        dtype=float,
    )
    return dep, arr
