"""Shared knowledge-graph fake for the CLI main tests."""

import pandas as pd

from tests.constants import BERTH_2026, ETS_2026, KG_RULES, LEGS, STAY_TAX_2026


class _Driver:
    def close(self):
        pass


def fake_kg(monkeypatch) -> None:
    """Patch the driver and the four KG queries the M2 context reads with the 2026 test data."""
    ets = pd.DataFrame(
        [(k, a, b, ETS_2026[k]) for k, (a, b) in enumerate(LEGS, start=1)],
        columns=["seq", "dep", "arr", "ets_factor"],
    )
    monkeypatch.setattr("cruise.kg.driver.get_driver", _Driver)
    monkeypatch.setattr("cruise.kg.queries.leg_ets_factors", lambda *a: ets)
    monkeypatch.setattr("cruise.kg.queries.routing_rules", lambda *a: KG_RULES)
    monkeypatch.setattr("cruise.kg.queries.berth_rules", lambda *a: BERTH_2026)
    monkeypatch.setattr("cruise.kg.queries.stay_taxes", lambda *a: STAY_TAX_2026)
