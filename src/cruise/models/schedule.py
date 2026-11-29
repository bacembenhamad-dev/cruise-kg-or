"""Settings of the M2 schedule problem, read from the seed parameters and conf/config.yaml."""

import math
from dataclasses import dataclass

from cruise.data.fleet import Ship
from cruise.data.seed_files import Param


@dataclass(frozen=True)
class M2Settings:
    """Everything M2 and the M1 <-> M2 fixed point need besides the routes."""

    window_tol_h: float
    v_min_kn: float
    v_max_kn: float
    p_hotel_mw: float
    tangents: int
    max_passes: int
    tol_h: float
    shore_power_ports: tuple[str, ...]


def m2_settings(params: dict[str, Param], cfg: dict, ship: Ship) -> M2Settings:
    """Build the M2 settings; `v_max_kn` is the ship's service speed.

    Raises:
        ValueError: unless the tolerance is finite and >= 0, 0 < v_min < v_max, tangents >= 2,
            max_passes >= 1 and tol_h > 0.
    """
    sch = cfg["schedule"]
    s = M2Settings(
        window_tol_h=float(params["window_tol_h"].value),
        v_min_kn=float(params["v_min_kn"].value),
        v_max_kn=float(ship.v_service_kn),
        p_hotel_mw=float(params["p_hotel_mw"].value),
        tangents=int(sch["tangents"]),
        max_passes=int(sch["max_passes"]),
        tol_h=float(sch["tol_h"]),
        shore_power_ports=tuple(sch.get("shore_power_ports") or ()),
    )
    if not (math.isfinite(s.window_tol_h) and s.window_tol_h >= 0.0):
        raise ValueError(f"window_tol_h {s.window_tol_h} must be finite and >= 0")
    if not (0.0 < s.v_min_kn < s.v_max_kn):
        raise ValueError(f"need 0 < v_min ({s.v_min_kn}) < v_max ({s.v_max_kn})")
    if s.tangents < 2:
        raise ValueError(f"tangents {s.tangents} must be >= 2")
    if s.max_passes < 1:
        raise ValueError(f"max_passes {s.max_passes} must be >= 1")
    if not (math.isfinite(s.tol_h) and s.tol_h > 0.0):
        raise ValueError(f"tol_h {s.tol_h} must be finite and > 0")
    return s
