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
