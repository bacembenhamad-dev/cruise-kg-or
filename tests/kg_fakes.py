"""Shared knowledge-graph fake for the CLI main tests."""

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from cruise.data.fleet import load_ports
from cruise.data.recovery_rules import load_recovery_rules
from cruise.data.regulations import ets_berth_factor, ets_leg_factor, load_regulations
from cruise.kg.queries import ItineraryRules
from tests.constants import (
    BERTH_2026,
    COMPAT_2026,
    ETS_2026,
    KG_RULES,
    LEGS,
    STAY_TAX_2026,
)

OPEN_LOOP_BANNED = frozenset({"BCN", "PMI"})
TAX_PORT = "BCN"
TAX_ROW = (12.0, 6.0, 4.0)


class _Driver:
    def close(self):
        pass


def fake_itinerary_rules(ports: Sequence[str], year: int = 2026) -> ItineraryRules:
    """Test-only mirror of Q11: seed EU flags and ETS shares, open-loop bans, BCN tax."""
    eu = dict(zip(*(load_ports(Path("seed"))[c] for c in ("id", "eu")), strict=True))
    ets = next(r for r in load_regulations(Path("seed")) if r.id == "EU_ETS")
    legs = pd.DataFrame(
        [
            (k, a, b, ets_leg_factor(eu[a], eu[b], year, ets))
            for k, (a, b) in enumerate(zip(ports, ports[1:], strict=False), start=1)
        ],
        columns=["seq", "dep", "arr", "ets_factor"],
    )
    stays = list(enumerate(ports[1:-1], start=1))
    berths = pd.DataFrame(
        [(i, p, ets_berth_factor(eu[p], year, ets), p in OPEN_LOOP_BANNED) for i, p in stays],
        columns=["seq", "port_id", "ets_factor", "open_loop_banned"],
    )
    taxes = pd.DataFrame(
        [(i, p, *TAX_ROW) for i, p in stays if p == TAX_PORT],
        columns=["seq", "port_id", "threshold_h", "eur_per_pax_le", "eur_per_pax_gt"],
    )
    return ItineraryRules(legs, berths, taxes)


def fake_situation_measures(*_) -> pd.DataFrame:
    """Q6 frame built from the seed rules."""
    sits, meas = load_recovery_rules(Path("seed"))
    by_id = {m.id: m for m in meas}
    rows = [
        (s.id, s.name, s.trigger, m, by_id[m].action, by_id[m].model_edit, r)
        for s in sorted(sits, key=lambda s: s.id)
        for r, m in enumerate(s.measures, start=1)
    ]
    cols = ["situation_id", "situation", "trigger", "measure_id", "action", "model_edit", "rank"]
    return pd.DataFrame(rows, columns=cols)


def fake_kg(monkeypatch) -> None:
    """Patch the driver and the KG queries the M2 and M3 contexts read with the 2026 test data."""
    ets = pd.DataFrame(
        [(k, a, b, ETS_2026[k]) for k, (a, b) in enumerate(LEGS, start=1)],
        columns=["seq", "dep", "arr", "ets_factor"],
    )
    monkeypatch.setattr("cruise.kg.driver.get_driver", _Driver)
    monkeypatch.setattr("cruise.kg.queries.leg_ets_factors", lambda *a: ets)
    monkeypatch.setattr("cruise.kg.queries.routing_rules", lambda *a: KG_RULES)
    monkeypatch.setattr("cruise.kg.queries.berth_rules", lambda *a: BERTH_2026)
    monkeypatch.setattr("cruise.kg.queries.stay_taxes", lambda *a: STAY_TAX_2026)
    monkeypatch.setattr("cruise.kg.queries.situation_measures", fake_situation_measures)
    monkeypatch.setattr("cruise.kg.queries.compatible_ports", lambda *a, **k: COMPAT_2026)
    monkeypatch.setattr(
        "cruise.kg.queries.itinerary_rules",
        lambda _driver, _imo, ports, year=2026: fake_itinerary_rules(ports, year),
    )
