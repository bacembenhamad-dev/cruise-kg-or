import math
from dataclasses import replace

import pandas as pd
import pytest

from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_itinerary
from cruise.data.recovery_rules import load_recovery_rules
from cruise.models.legs import itinerary_legs, published_times
from cruise.models.recovery import (
    FEASIBLE,
    INFEASIBLE,
    NOT_EVALUATED,
    Option,
    OptionResult,
    Situation,
    base_calls,
    choose,
    closure_situations,
    compliance,
    conflict_situations,
    generate_options,
    option_legs,
    ranked,
    substitute_candidates,
)
from tests.constants import COMPAT_2026

pytestmark = pytest.mark.unit

_Q6_COLUMNS = ["situation_id", "situation", "trigger", "measure_id", "action", "model_edit", "rank"]


@pytest.fixture(scope="module")
def dm():
    return load_distance_matrix()


@pytest.fixture(scope="module")
def t_end(dm):
    return float(published_times(itinerary_legs(load_itinerary(), dm), dm)[1][-1])


@pytest.fixture(scope="module")
def calls(dm, t_end):
    return base_calls(load_itinerary(), t_end)


def STORM(k):
    return Situation("STORM_LEG", k, "tempête")


def CLOSED(k):
    return Situation("PORT_CLOSED", k, "port fermé")


def _rows(*measure_ids, situation="STORM_LEG"):
    """Q6 rows of one situation, restricted to `measure_ids` (all when empty), in rank order."""
    sits, meas = load_recovery_rules()
    by_id = {m.id: m for m in meas}
    s = next(s for s in sits if s.id == situation)
    rows = [
        (s.id, s.name, s.trigger, m, by_id[m].action, by_id[m].model_edit, r)
        for r, m in enumerate(s.measures, start=1)
        if not measure_ids or m in measure_ids
    ]
    return pd.DataFrame(rows, columns=_Q6_COLUMNS)


ALL_STORM_MEASURES = _rows()


def _one(sit, measure_id, calls, dm, *, delays_h=(), shorten_h=(), substitutes=()):
    measures = _rows(measure_id, situation=sit.rule_id)
    opts = generate_options(
        sit, measures, calls, dm, delays_h=delays_h, shorten_h=shorten_h, substitutes=substitutes
    )
    assert len(opts) == 1
    return opts[0]


def _nm(dm, a, b):
    return float(dm.nm[dm.ids.index(a), dm.ids.index(b)])


def replace_port(calls, k, port):
    return tuple(replace(c, port_id=port) if i == k else c for i, c in enumerate(calls))


def _res(oid, *, flags=0, lost=0, changed=0, eur=0.0, status=FEASIBLE):
    option = Option(oid, STORM(1), "KEEP", "keep", "x", (), (), lost, changed)
    nan = math.nan
    return OptionResult(
        option, status, None, tuple(f"f{i}" for i in range(flags)), eur, nan, nan, nan, nan,
        nan, nan, nan, nan, 0, None, (),
    )  # fmt: skip


def test_statuses_are_french():
    assert (FEASIBLE, INFEASIBLE, NOT_EVALUATED) == ("faisable", "infaisable", "non évaluée")


def test_base_calls_pin_the_final_arrival(calls, t_end):
    assert calls[-1].arr_h == t_end and [c.seq for c in calls] == list(range(len(calls)))


def test_shift_delays_the_storm_leg_and_the_next_call(calls, dm):
    o = _one(STORM(1), "DELAY_DEPARTURE", calls, dm, delays_h=[2])
    assert o.calls[0].dep_h == calls[0].dep_h + 2
    assert (o.calls[1].arr_h, o.calls[1].dep_h) == (calls[1].arr_h + 2, calls[1].dep_h + 2)
    assert o.calls[2:] == calls[2:] and o.calls_lost == o.calls_changed == 0
    assert o.label == "Retarder de 2 h le départ de MRS"
    assert o.id == "STORM_LEG:BCN:DELAY_DEPARTURE:2h"


def test_last_leg_storm_only_shifts_the_departure(calls, dm, t_end):
    m = len(calls) - 1
    opts = generate_options(
        STORM(m), ALL_STORM_MEASURES, calls, dm, delays_h=[2], shorten_h=[2], substitutes=["PMI"]
    )
    assert {o.model_edit for o in opts} == {"keep", "shift_call"}
    shift = next(o for o in opts if o.model_edit == "shift_call")
    assert shift.calls[m - 1].dep_h == calls[m - 1].dep_h + 2 and shift.calls[m].arr_h == t_end


def test_shorten_arrives_later_and_keeps_the_departure(calls, dm):
    o = _one(STORM(1), "SHORTEN_STAY", calls, dm, shorten_h=[2])
    assert (o.calls[1].arr_h, o.calls[1].dep_h) == (calls[1].arr_h + 2, calls[1].dep_h)
    assert o.label == "Réduire l'escale de BCN de 2 h"
    stay = calls[1].dep_h - calls[1].arr_h
    assert not generate_options(
        STORM(1), _rows("SHORTEN_STAY"), calls, dm, delays_h=[], shorten_h=[stay], substitutes=[]
    )


def test_skip_brings_the_next_arrival_forward_at_the_replaced_leg_speed(calls, dm):
    o = _one(CLOSED(1), "SKIP_CALL", calls, dm)
    v1 = _nm(dm, "MRS", "BCN") / (calls[1].arr_h - calls[0].dep_h)
    want = min(calls[2].arr_h, calls[0].dep_h + _nm(dm, "MRS", "LGO") / v1)
    assert [c.port_id for c in o.calls] == ["MRS", "LGO", "PMO", "NAP", "LIV", "MRS"]
    assert [c.seq for c in o.calls] == list(range(6))
    assert o.calls[1].arr_h == pytest.approx(want) and o.calls[1].dep_h == calls[2].dep_h
    assert o.slots == (0, 2, 3, 4, 5, 6) and o.calls_lost == 1
    assert o.label == "Sauter BCN"


def test_skip_before_the_last_call_keeps_the_final_arrival(calls, dm, t_end):
    m = len(calls) - 1
    o = _one(CLOSED(m - 1), "SKIP_CALL", calls, dm)
    assert o.calls[-1].arr_h == t_end and len(o.calls) == m


def test_substitute_keeps_the_slot_hours(calls, dm):
    o = _one(CLOSED(1), "SUBSTITUTE_CALL", calls, dm, substitutes=["PMI"])
    assert o.calls[1] == replace(calls[1], port_id="PMI") and o.calls_changed == 1
    assert o.label == "Substituer BCN par PMI" and o.id == "PORT_CLOSED:BCN:SUBSTITUTE_CALL:PMI"
    assert o.slots == tuple(range(len(calls)))


def test_swap_exchanges_ports_and_keeps_hours(calls, dm):
    o = _one(STORM(1), "SWAP_CALLS", calls, dm)
    assert [c.port_id for c in o.calls[:3]] == ["MRS", "LGO", "BCN"]
    assert [(c.arr_h, c.dep_h) for c in o.calls] == [(c.arr_h, c.dep_h) for c in calls]
    assert o.calls_changed == 2 and o.label == "Permuter BCN et LGO"


def test_keep_is_the_published_plan(calls, dm):
    o = _one(STORM(1), "KEEP", calls, dm)
    assert o.calls == calls and o.label == "Conserver le plan" and o.id == "STORM_LEG:BCN:KEEP"


def test_edits_that_do_not_apply_are_skipped(calls, dm):
    m = len(calls) - 1
    for k in (0, m):
        opts = generate_options(
            STORM(k),
            ALL_STORM_MEASURES,
            calls,
            dm,
            delays_h=[2],
            shorten_h=[2],
            substitutes=["PMI"],
        )
        assert not {"skip_call", "substitute_call", "shorten_stay", "swap_calls"} & {
            o.model_edit for o in opts
        }
    swaps = generate_options(
        STORM(m - 1), _rows("SWAP_CALLS"), calls, dm, delays_h=[], shorten_h=[], substitutes=[]
    )
    assert swaps == []


def test_options_follow_the_graph_measures(calls, dm):
    kw = dict(delays_h=[2, 4, 6], shorten_h=[2, 4], substitutes=["PMI", "AJA", "GOA"])
    opts = generate_options(STORM(1), _rows("KEEP", "SKIP_CALL"), calls, dm, **kw)
    assert [o.model_edit for o in opts] == ["keep", "skip_call"]
    full = generate_options(STORM(1), ALL_STORM_MEASURES, calls, dm, **kw)
    assert len(full) == 11 and len({o.id for o in full}) == 11
    assert [o.measure_id for o in full] == [
        "KEEP", *["DELAY_DEPARTURE"] * 3, *["SHORTEN_STAY"] * 2, "SKIP_CALL",
        *["SUBSTITUTE_CALL"] * 3, "SWAP_CALLS",
    ]  # fmt: skip
    assert [o.id.rsplit(":", 1)[1] for o in full[1:4]] == ["2h", "4h", "6h"]


def test_substitute_candidates_nearest_compatible_not_in_itinerary_not_closed(calls, dm):
    # nm from BCN: PMI 140.0 (pub151), AJA 296.5 (gc), GOA 356.0, CAG 379.0, SPE 383.0
    assert substitute_candidates(COMPAT_2026, calls, 1, dm, closed=(), n=3) == ["PMI", "AJA", "GOA"]
    assert substitute_candidates(COMPAT_2026, calls, 1, dm, closed={"PMI"}, n=3) == [
        "AJA", "GOA", "CAG",
    ]  # fmt: skip


def test_option_legs_use_great_circle_for_unpublished_pairs(calls, dm):
    o = _one(CLOSED(1), "SUBSTITUTE_CALL", calls, dm, substitutes=["AJA"])
    assert dm.kind[dm.ids.index("AJA"), dm.ids.index("LGO")] == "gc"
    legs = option_legs(o.calls, dm)
    assert [(leg.a, leg.b) for leg in legs[:2]] == [("MRS", "AJA"), ("AJA", "LGO")]
    assert all(leg.v_kn > 0 and not leg.speed_assumed for leg in legs)
    assert legs[1].v_kn == pytest.approx(
        _nm(dm, "AJA", "LGO") / (o.calls[2].arr_h - o.calls[1].dep_h)
    )


def test_option_legs_reject_a_non_positive_sail_time(calls, dm):
    bad = (calls[0], replace(calls[1], arr_h=calls[0].dep_h), *calls[2:])
    with pytest.raises(ValueError):
        option_legs(bad, dm)


def test_compliance_hard_and_flags(calls):
    assert compliance(calls, COMPAT_2026, closed={"BCN"})[0] == "port fermé : BCN"
    bon = replace_port(calls, 1, "BON")
    assert compliance(bon, COMPAT_2026, closed=())[0].startswith("escale incompatible : BON")
    assert compliance(bon, COMPAT_2026, closed=())[0] == "escale incompatible : BON (longueur)"
    reason, flags = compliance(replace_port(calls, 1, "PMI"), COMPAT_2026, closed=())
    assert reason is None
    assert "LGO : tirant d'eau contradictoire selon les sources" in flags
    assert "PMI : plafond de 3 navires/jour non vérifiable" in flags


def test_compliance_clean_plan_has_no_reason(calls):
    reason, flags = compliance(replace_port(calls, 2, "AJA"), COMPAT_2026, closed=())
    assert reason is None and flags == ()


def test_choose_is_lexicographic():
    a = _res("A", flags=1, eur=1.0)
    b = _res("B", lost=1, eur=0.5)
    c = _res("C", changed=1, eur=3.0)
    d = _res("D", status=INFEASIBLE, eur=0.0)
    assert choose([a, b, c, d]).option.id == "C"
    assert choose([_res("Y", eur=2.0), _res("X", eur=2.0)]).option.id == "X"
    assert choose([d]) is None


def test_closing_the_home_port_raises(calls):
    with pytest.raises(ValueError):
        closure_situations(calls, {"MRS"})


def test_closure_situations_cover_intermediate_calls(calls):
    sits = closure_situations(calls, {"LGO", "BCN", "VLT"})
    assert [(s.rule_id, s.call) for s in sits] == [("PORT_CLOSED", 1), ("PORT_CLOSED", 2)]


def test_conflict_situations_from_q1(calls):
    assert [(s.rule_id, s.call) for s in conflict_situations(COMPAT_2026, calls)] == [
        ("DRAFT_CONFLICT", 2)
    ]
    assert conflict_situations(COMPAT_2026, calls)[0].detail == (
        "LGO : tirant d'eau contradictoire selon les sources"
    )


def test_ranked_first_is_choose():
    rs = [_res("A", eur=3.0), _res("B", status=INFEASIBLE), _res("C", eur=1.0)]
    assert ranked(rs)[0] is choose(rs) and all(r.status == FEASIBLE for r in ranked(rs))
    assert [r.option.id for r in ranked(rs)] == ["C", "A"]
    assert ranked([_res("B", status=INFEASIBLE)]) == [] and choose([]) is None
