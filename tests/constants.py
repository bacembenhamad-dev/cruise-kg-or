"""Constants shared by unit and integration tests."""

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
