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

_NAN = float("nan")
_COMPAT_ROWS = [
    ("AJA", "Ajaccio", True, True, False, None, _NAN),
    ("BCN", "Barcelona", True, True, False, None, _NAN),
    ("BON", "Bonifacio", False, False, False, "longueur", _NAN),
    ("CAG", "Cagliari", True, True, False, None, _NAN),
    ("CEQ", "Cannes", False, False, False, "plafond passagers", _NAN),
    ("CIV", "Civitavecchia", True, True, False, None, _NAN),
    ("GOA", "Genoa", True, True, False, None, _NAN),
    ("LGO", "La Goulette (Tunis)", False, True, True, "tirant d'eau", _NAN),
    ("LIV", "Livorno", True, True, False, None, _NAN),
    ("MRS", "Marseille", True, True, False, None, _NAN),
    ("MSN", "Messina", True, True, False, None, _NAN),
    ("NAP", "Naples", True, True, False, None, _NAN),
    ("PMI", "Palma", True, True, False, None, 3.0),
    ("PMO", "Palermo", True, True, False, None, _NAN),
    ("PRF", "Portofino", False, False, False, "mouillage seulement", 2.0),
    ("SPE", "La Spezia", True, True, False, None, _NAN),
    ("VFR", "Villefranche-sur-Mer", False, False, False, "mouillage seulement", _NAN),
    ("VLT", "Valletta", True, True, False, None, _NAN),
]
# Q1 on the seeded graph for the reference ship with ukc_m=0.5.
COMPAT_2026 = pd.DataFrame(
    _COMPAT_ROWS,
    columns=[
        "port_id",
        "name",
        "ok_conservative",
        "ok_optimistic",
        "conflict",
        "reason",
        "ships_per_day",
    ],
)
COMPAT_2026["reason"] = pd.Series([r[5] for r in _COMPAT_ROWS], dtype=object)

# Q11 for MRS-PMI-LGO-PMO-NAP-LIV-MRS (Palma replaces Barcelona): PMI bans open loop, no BCN tax.
RULES_PMI_2026 = (
    pd.DataFrame(
        [
            (1, "MRS", "PMI", 1.0),
            (2, "PMI", "LGO", 0.5),
            (3, "LGO", "PMO", 0.5),
            (4, "PMO", "NAP", 1.0),
            (5, "NAP", "LIV", 1.0),
            (6, "LIV", "MRS", 1.0),
        ],
        columns=["seq", "dep", "arr", "ets_factor"],
    ),
    pd.DataFrame(
        [
            (1, "PMI", 1.0, True),
            (2, "LGO", 0.0, False),
            (3, "PMO", 1.0, False),
            (4, "NAP", 1.0, False),
            (5, "LIV", 1.0, False),
        ],
        columns=["seq", "port_id", "ets_factor", "open_loop_banned"],
    ),
    pd.DataFrame(columns=["seq", "port_id", "threshold_h", "eur_per_pax_le", "eur_per_pax_gt"]),
)
