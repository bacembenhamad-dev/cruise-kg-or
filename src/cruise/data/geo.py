"""Spherical geometry helpers."""

from math import asin, cos, radians, sin, sqrt

import numpy as np
from numpy.typing import ArrayLike
from shapely import transform
from shapely.geometry.base import BaseGeometry

EARTH_RADIUS_NM = 3440.065

# Local nautical-mile plane: spherical azimuthal equidistant projection centred on the
# western Mediterranean. Distances from the centre are exact and the scale error stays
# below 0.5 % over the whole sea_graph bbox, so buffers and distances in nm are isotropic.
_LAT0, _LON0 = radians(40.0), radians(8.0)


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles (a lower bound for any sea route)."""
    p1, p2 = radians(lat1), radians(lat2)
    dp, dl = p2 - p1, radians(lon2 - lon1)
    h = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_NM * asin(sqrt(h))


def haversine_nm_vec(
    lat1: ArrayLike, lon1: ArrayLike, lat2: ArrayLike, lon2: ArrayLike
) -> np.ndarray:
    """Great-circle distance in nm, degrees in, numpy broadcasting over the four arguments."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    h = (
        np.sin((p2 - p1) / 2) ** 2
        + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_NM * np.arcsin(np.sqrt(h))


def _forward(xy: np.ndarray) -> np.ndarray:
    lon, lat = np.radians(xy[:, 0]), np.radians(xy[:, 1])
    dl = lon - _LON0
    cos_c = sin(_LAT0) * np.sin(lat) + cos(_LAT0) * np.cos(lat) * np.cos(dl)
    c = np.arccos(np.clip(cos_c, -1.0, 1.0))
    k = np.divide(c, np.sin(c), out=np.ones_like(c), where=c > 1e-12)
    x = EARTH_RADIUS_NM * k * np.cos(lat) * np.sin(dl)
    y = EARTH_RADIUS_NM * k * (cos(_LAT0) * np.sin(lat) - sin(_LAT0) * np.cos(lat) * np.cos(dl))
    return np.column_stack([x, y])


def _inverse(xy: np.ndarray) -> np.ndarray:
    x, y = xy[:, 0], xy[:, 1]
    rho = np.hypot(x, y)
    c = rho / EARTH_RADIUS_NM
    nonzero = rho > 1e-12
    ratio = np.divide(np.sin(c), rho, out=np.zeros_like(rho), where=nonzero)
    lat = np.arcsin(np.clip(np.cos(c) * sin(_LAT0) + y * ratio * cos(_LAT0), -1.0, 1.0))
    lon = _LON0 + np.arctan2(
        x * np.sin(c), rho * cos(_LAT0) * np.cos(c) - y * sin(_LAT0) * np.sin(c)
    )
    return np.column_stack([np.degrees(lon), np.degrees(lat)])


def to_local_nm(geom: BaseGeometry) -> BaseGeometry:
    """Project a lon/lat geometry to the local nautical-mile plane."""
    return transform(geom, _forward)


def from_local_nm(geom: BaseGeometry) -> BaseGeometry:
    """Inverse of `to_local_nm`: local nautical-mile plane back to lon/lat."""
    return transform(geom, _inverse)


def buffer_nm(geom: BaseGeometry, nm: float) -> BaseGeometry:
    """Buffer a lon/lat geometry by `nm` nautical miles (isotropic, result in lon/lat)."""
    return from_local_nm(to_local_nm(geom).buffer(nm, quad_segs=16))


def line_nm(geom: BaseGeometry) -> float:
    """Length in nm of a lon/lat (Multi)LineString: haversine summed along every part."""
    total = 0.0
    for part in getattr(geom, "geoms", [geom]):
        pts = list(part.coords)
        total += sum(
            haversine_nm(a[1], a[0], b[1], b[0]) for a, b in zip(pts[:-1], pts[1:], strict=True)
        )
    return total
