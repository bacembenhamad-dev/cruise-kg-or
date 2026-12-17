"""Fake M3 option results for tests that must not run the models."""

import math
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString

from cruise.models.recovery import FEASIBLE
from cruise.models.recovery import OptionResult as R


def _dag():
    return SimpleNamespace(dep_h=np.arange(6) * 10.0, arr_h=np.arange(6) * 10.0 + 5.0)


def _routes():
    line = LineString([(5.36, 43.30), (2.17, 41.37)])
    return tuple(SimpleNamespace(nm=100.0, line=line) for _ in range(6))


def fake_result(option, status, total=math.nan, flags=()):
    """An OptionResult of `status`; feasible ones carry a fake DAG and six routes with a line."""
    nan = math.nan
    ok = status == FEASIBLE
    return R(
        option,
        status,
        None if ok else "raison",
        flags,
        total,
        1.0 if ok else nan,
        2.0 if ok else nan,
        3.0 if ok else nan,
        300.0 if ok else nan,
        4.0 if ok else nan,
        2.5 if ok else nan,
        5.0 if ok else nan,
        0.0 if ok else nan,
        0,
        _dag() if ok else None,
        _routes() if ok else (),
    )
