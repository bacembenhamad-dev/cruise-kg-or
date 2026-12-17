"""Constants shared by unit and integration tests."""

import pandas as pd

from cruise.config import load_config

BBOX = tuple(load_config()["sea_graph"]["bbox"])

LEGS = [
    ("MRS", "BCN"),
    ("BCN", "LGO"),
    ("LGO", "PMO"),
    ("PMO", "NAP"),
    ("NAP", "LIV"),
    ("LIV", "MRS"),
]

KG_RULES = pd.DataFrame(
    [
        ("IT_MPA", "IT_MPA_2NM", "no_go"),
        ("FR_3NM", "FR_OPENLOOP_3NM", "open_loop_ban"),
    ],
    columns=["zone_id", "regulation_id", "rule"],
)

ETS_2026 = {1: 1.0, 2: 0.5, 3: 0.5, 4: 1.0, 5: 1.0, 6: 1.0}

BERTH_2026 = pd.DataFrame(
    [
        (1, "BCN", 1.0, True),
        (2, "LGO", 0.0, False),
        (3, "PMO", 1.0, False),
        (4, "NAP", 1.0, False),
        (5, "LIV", 1.0, False),
    ],
    columns=["seq", "port_id", "ets_factor", "open_loop_banned"],
)

STAY_TAX_2026 = pd.DataFrame(
    [(1, "BCN", 12.0, 6.0, 4.0)],
    columns=["seq", "port_id", "threshold_h", "eur_per_pax_le", "eur_per_pax_gt"],
)
