"""M3 schedule recovery, pure part: situations, options as edited published plans, compliance
and the lexicographic choice. No M1, no Neo4j."""

import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

import pandas as pd

from cruise.data.distances import DistanceMatrix
from cruise.data.fleet import PortCall
from cruise.models.legs import LegSpec
from cruise.models.m2_dag import DagSchedule
from cruise.models.routing import LegRoute

FEASIBLE, INFEASIBLE, NOT_EVALUATED = "faisable", "infaisable", "non évaluée"


@dataclass(frozen=True)
class Situation:
    """A disruption at base call `call` (for a storm, the arrival call k of leg k)."""

    rule_id: str
    call: int
    detail: str


@dataclass(frozen=True)
class Option:
    """An edited published plan; `slots[i]` is the base call whose hours call i occupies."""

    id: str
    situation: Situation
    measure_id: str
    model_edit: str
    label: str
    calls: tuple[PortCall, ...]
    slots: tuple[int, ...]
    calls_lost: int
    calls_changed: int


@dataclass(frozen=True)
class OptionResult:
    """An option's evaluation; the numbers are NaN and `dag` None unless `faisable`."""

    option: Option
    status: str
    reason: str | None
    flags: tuple[str, ...]
    total_eur: float
    tax_eur: float
    fuel_t: float
    co2_t: float
    nm: float
    ashore_h: float
    max_hs_m: float
    exposure_h: float
    lateness_h: float
    unsafe_arcs: int
    dag: DagSchedule | None
    routes: tuple[LegRoute, ...]


def _renumber(calls: Sequence[PortCall]) -> tuple[PortCall, ...]:
    return tuple(replace(c, seq=i) for i, c in enumerate(calls))


def base_calls(calls: Sequence[PortCall], t_end_h: float) -> tuple[PortCall, ...]:
    """The published calls with the last arrival set to the fixed end of the cruise."""
    out = list(_renumber(calls))
    out[-1] = replace(out[-1], arr_h=t_end_h)
    return tuple(out)


def closure_situations(calls: Sequence[PortCall], closed: Collection[str]) -> list[Situation]:
    """One PORT_CLOSED situation per intermediate call at a closed port.

    Raises:
        ValueError: a closed port is the port of the first or last call.
    """
    for home in {calls[0].port_id, calls[-1].port_id} & set(closed):
        raise ValueError(f"the home port {home} cannot be closed")
    return [
        Situation("PORT_CLOSED", k, f"{c.port_id} : port fermé (hypothèse de scénario)")
        for k, c in enumerate(calls)
        if 0 < k < len(calls) - 1 and c.port_id in closed
    ]


def conflict_situations(compat: pd.DataFrame, calls: Sequence[PortCall]) -> list[Situation]:
    """One DRAFT_CONFLICT situation per intermediate call whose Q1 row has `conflict` True."""
    by_port = {r.port_id: r for r in compat.itertuples(index=False)}
    return [
        Situation(
            "DRAFT_CONFLICT",
            k,
            f"{c.port_id} : {by_port[c.port_id].reason} contradictoire selon les sources",
        )
        for k, c in enumerate(calls)
        if 0 < k < len(calls) - 1 and c.port_id in by_port and by_port[c.port_id].conflict
    ]


def _nm(dm: DistanceMatrix, a: str, b: str) -> float:
    return float(dm.nm[dm.ids.index(a), dm.ids.index(b)])


def substitute_candidates(
    compat: pd.DataFrame,
    calls: Sequence[PortCall],
    k: int,
    dm: DistanceMatrix,
    *,
    closed: Collection[str],
    n: int,
) -> list[str]:
    """The `n` ports nearest to call k's port that are conservatively compatible, not in the
    itinerary and not closed; ties are broken by id."""
    taken = {c.port_id for c in calls} | set(closed)
    ok = [
        p
        for p in compat.loc[compat["ok_conservative"], "port_id"]
        if p not in taken and p in dm.ids
    ]
    here = calls[k].port_id
    return sorted(ok, key=lambda p: (_nm(dm, here, p), p))[:n]


def _shift(calls, k, d):
    out = list(calls)
    out[k - 1] = replace(out[k - 1], dep_h=out[k - 1].dep_h + d)
    if k < len(calls) - 1:
        out[k] = replace(out[k], arr_h=out[k].arr_h + d, dep_h=out[k].dep_h + d)
    return out


def _skip(calls, k, dm):
    prev, cur, nxt = calls[k - 1], calls[k], calls[k + 1]
    out = list(calls)
    if k + 1 < len(calls) - 1:
        v = _nm(dm, prev.port_id, cur.port_id) / (cur.arr_h - prev.dep_h)
        faster = prev.dep_h + _nm(dm, prev.port_id, nxt.port_id) / v
        out[k + 1] = replace(nxt, arr_h=min(nxt.arr_h, faster))
    del out[k]
    return out


def _swap(calls, k):
    a, b = calls[k], calls[k + 1]
    out = list(calls)
    out[k] = replace(a, port_id=b.port_id)
    out[k + 1] = replace(b, port_id=a.port_id)
    return out


def generate_options(
    sit: Situation,
    measures: pd.DataFrame,
    calls: Sequence[PortCall],
    dm: DistanceMatrix,
    *,
    delays_h: Sequence[float],
    shorten_h: Sequence[float],
    substitutes: Sequence[str],
) -> list[Option]:
    """Expand the situation's Q6 measures (in rank order) into edited plans.

    Edits that do not apply at this call are skipped, never raised.
    """
    k, m = sit.call, len(calls) - 1
    port = calls[k].port_id
    inner = 0 < k < m
    slots = tuple(range(len(calls)))
    options: list[Option] = []

    def add(row, edited, label, suffix="", *, slot=slots, lost=0, changed=0):
        oid = f"{sit.rule_id}:{port}:{row.measure_id}{suffix}"
        options.append(
            Option(
                oid,
                sit,
                row.measure_id,
                row.model_edit,
                label,
                _renumber(edited),
                slot,
                lost,
                changed,
            )
        )

    for row in measures.itertuples(index=False):
        match row.model_edit:
            case "keep":
                add(row, calls, "Conserver le plan")
            case "shift_call" if k >= 1:
                for d in delays_h:
                    label = f"Retarder de {d:g} h le départ de {calls[k - 1].port_id}"
                    add(row, _shift(calls, k, d), label, f":{d:g}h")
            case "shorten_stay" if inner:
                stay = calls[k].dep_h - calls[k].arr_h
                for h in shorten_h:
                    if h < stay:
                        edited = list(calls)
                        edited[k] = replace(calls[k], arr_h=calls[k].arr_h + h)
                        add(row, edited, f"Réduire l'escale de {port} de {h:g} h", f":{h:g}h")
            case "skip_call" if inner:
                add(
                    row,
                    _skip(calls, k, dm),
                    f"Sauter {port}",
                    slot=slots[:k] + slots[k + 1 :],
                    lost=1,
                )
            case "substitute_call" if inner:
                for p in substitutes:
                    edited = list(calls)
                    edited[k] = replace(calls[k], port_id=p)
                    add(row, edited, f"Substituer {port} par {p}", f":{p}", changed=1)
            case "swap_calls" if 0 < k < m - 1:
                other = calls[k + 1].port_id
                add(row, _swap(calls, k), f"Permuter {port} et {other}", changed=2)
    return options


def option_legs(calls: Sequence[PortCall], dm: DistanceMatrix) -> list[LegSpec]:
    """Legs of an edited plan at the speed its hours imply (Pub. 151, else great circle).

    Raises:
        ValueError: a leg has a sail time <= 0.
    """
    legs = []
    for prev, cur in zip(calls[:-1], calls[1:], strict=True):
        hours = cur.arr_h - prev.dep_h
        if hours <= 0:
            raise ValueError(f"leg {prev.port_id} -> {cur.port_id}: sail time {hours} h is not > 0")
        v = _nm(dm, prev.port_id, cur.port_id) / hours
        legs.append(LegSpec(cur.seq, prev.port_id, cur.port_id, prev.dep_h, v, cur.arr_h, False))
    return legs


def compliance(
    calls: Sequence[PortCall], compat: pd.DataFrame, closed: Collection[str]
) -> tuple[str | None, tuple[str, ...]]:
    """The hard reason (closed port, or incompatible under every source) or None, and the flags
    (contradictory sources, daily call cap that cannot be checked)."""
    by_port = {r.port_id: r for r in compat.itertuples(index=False)}
    flags: list[str] = []
    for c in calls:
        p = c.port_id
        if p in closed:
            return f"port fermé : {p}", ()
        row = by_port.get(p)
        if row is None:
            raise ValueError(f"port {p} has no compatibility row")
        if not row.ok_optimistic:
            return f"escale incompatible : {p} ({row.reason})", ()
        if row.conflict:
            flags.append(f"{p} : {row.reason} contradictoire selon les sources")
        if not math.isnan(row.ships_per_day):
            flags.append(f"{p} : plafond de {row.ships_per_day:g} navires/jour non vérifiable")
    return None, tuple(dict.fromkeys(flags))


def ranked(results: Sequence[OptionResult]) -> list[OptionResult]:
    """Feasible options, best first: fewest flags, calls lost, calls changed, then lowest cost,
    then id."""
    return sorted(
        (r for r in results if r.status == FEASIBLE),
        key=lambda r: (
            len(r.flags),
            r.option.calls_lost,
            r.option.calls_changed,
            r.total_eur,
            r.option.id,
        ),
    )


def choose(results: Sequence[OptionResult]) -> OptionResult | None:
    """Best feasible option (first of `ranked`), None when none is feasible."""
    best = ranked(results)
    return best[0] if best else None
