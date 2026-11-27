"""Frozen, checksummed weather snapshots: write once, read many, never refetch."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
import yaml
from shapely.geometry.base import BaseGeometry

ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0), https://open-meteo.com/en/licence"
UNITS = {
    "wave_height": "m",
    "wave_direction": "deg",
    "wave_period": "s",
    "swell_wave_height": "m",
    "wind_speed_10m": "kn",
    "wind_direction_10m": "deg",
    "wind_gusts_10m": "kn",
}
_FIELDS_FILE = "fields.npz"
_MANIFEST_FILE = "manifest.yaml"
_COORD_KEYS = ("returned_lat", "returned_lon")
_H = np.timedelta64(1, "h")


class SnapshotError(RuntimeError):
    """A snapshot is missing, corrupt, tampered with, or queried outside its window."""


@dataclass(frozen=True)
class WeatherSnapshot:
    """Hourly fields (t, p) at lattice points. `kind` is "replay" or "synthetic".

    `manifest` carries provenance (endpoints, models, retrieved_at, raw_sha256, lattice_deg,
    units) and optionally `returned_lat` / `returned_lon` arrays (model grid cells).
    """

    scenario_id: str
    kind: str
    times: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    fields: dict[str, np.ndarray]
    replay_t0: np.datetime64
    manifest: dict


def weather_lattice(
    land: BaseGeometry, bbox: tuple[float, float, float, float], step_deg: float = 0.5
) -> tuple[np.ndarray, np.ndarray]:
    """Lattice points lon_min + i*step, lat_min + j*step inside the bbox and not on land."""
    lon_min, lat_min, lon_max, lat_max = bbox
    xs = lon_min + step_deg * np.arange(int(np.floor((lon_max - lon_min) / step_deg + 1e-9)) + 1)
    ys = lat_min + step_deg * np.arange(int(np.floor((lat_max - lat_min) / step_deg + 1e-9)) + 1)
    gx, gy = np.meshgrid(xs, ys)
    x, y = gx.ravel(), gy.ravel()
    keep = ~shapely.contains_xy(land, x, y)
    return y[keep], x[keep]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _iso(t: np.datetime64) -> str:
    return str(np.datetime64(t, "h")) + ":00"


def write_snapshot(snap: WeatherSnapshot, out_dir: Path) -> Path:
    """Write fields.npz + manifest.yaml (with the sha256 of the exact npz bytes)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(snap.manifest)
    ret_lat = np.asarray(meta.pop("returned_lat", snap.lat), dtype=float)
    ret_lon = np.asarray(meta.pop("returned_lon", snap.lon), dtype=float)
    times_h = np.asarray(snap.times, dtype="datetime64[h]")
    np.savez_compressed(
        out / _FIELDS_FILE,
        times=times_h.astype(np.int64),
        lat=snap.lat,
        lon=snap.lon,
        returned_lat=ret_lat,
        returned_lon=ret_lon,
        **snap.fields,
    )
    units = meta.pop("units", {})
    for derived in ("fields_sha256", "variables"):
        meta.pop(derived, None)
    manifest = {
        "scenario_id": snap.scenario_id,
        "kind": snap.kind,
        "window_start": _iso(times_h[0]),
        "window_end": _iso(times_h[-1]),
        "replay_t0": _iso(snap.replay_t0),
        "lattice_deg": meta.pop("lattice_deg", None),
        "n_points": int(len(snap.lat)),
        "variables": {v: units.get(v, UNITS.get(v, "")) for v in snap.fields},
        "endpoints": meta.pop("endpoints", {}),
        "models": meta.pop("models", {}),
        "retrieved_at": meta.pop("retrieved_at", None),
        "raw_sha256": meta.pop("raw_sha256", {}),
        "attribution": meta.pop("attribution", ATTRIBUTION),
    }
    for k in ("scenario_id", "kind", "window_start", "window_end", "replay_t0", "n_points"):
        meta.pop(k, None)
    manifest.update(meta)
    manifest["fields_sha256"] = _sha256(out / _FIELDS_FILE)
    (out / _MANIFEST_FILE).write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return out


def load_snapshot(out_dir: Path) -> WeatherSnapshot:
    """Load a snapshot, verifying the npz checksum before reading it.

    Raises:
        SnapshotError: if files are missing or the sha256 does not match the manifest.
    """
    out = Path(out_dir)
    mpath, npath = out / _MANIFEST_FILE, out / _FIELDS_FILE
    if not mpath.exists() or not npath.exists():
        raise SnapshotError(f"snapshot incomplete or missing: {out}")
    manifest = yaml.safe_load(mpath.read_text(encoding="utf-8"))
    if _sha256(npath) != manifest.get("fields_sha256"):
        raise SnapshotError(f"{npath}: sha256 does not match manifest (file changed)")
    with np.load(npath, allow_pickle=False) as z:
        data = {k: z[k] for k in z.files}
    manifest.update({k: data.pop(k) for k in _COORD_KEYS if k in data})
    times = data.pop("times").astype("datetime64[h]")
    lat, lon = data.pop("lat"), data.pop("lon")
    missing = [v for v in manifest["variables"] if v not in data]
    if missing:
        raise SnapshotError(f"{npath}: variables missing from npz: {missing}")
    return WeatherSnapshot(
        scenario_id=manifest["scenario_id"],
        kind=manifest["kind"],
        times=times,
        lat=lat,
        lon=lon,
        fields={v: data[v] for v in manifest["variables"]},
        replay_t0=np.datetime64(manifest["replay_t0"], "h"),
        manifest=manifest,
    )


def load_scenarios(root: Path = Path("scenarios/weather")) -> dict[str, WeatherSnapshot]:
    """Load every frozen scenario folder under root, keyed by folder name."""
    root = Path(root)
    if not root.is_dir():
        raise SnapshotError(f"no scenario folder: {root}")
    return {
        d.name: load_snapshot(d) for d in sorted(root.iterdir()) if (d / _MANIFEST_FILE).exists()
    }


def index_at(snap: WeatherSnapshot, hour_from_t0: float) -> int:
    """Nearest time index of `replay_t0 + hour_from_t0`; never clamps, never interpolates.

    Half hours round up (h + 0.5 -> h + 1), the same way in every scenario.

    Raises:
        SnapshotError: if the hour is not finite or the index is outside [0, len(times)).
    """
    hour = float(hour_from_t0)
    if not np.isfinite(hour):
        raise SnapshotError(f"hour {hour_from_t0} is not finite")
    offset = (np.datetime64(snap.replay_t0, "h") - snap.times[0]) / _H + hour
    idx = int(np.floor(offset + 0.5))
    if not 0 <= idx < len(snap.times):
        raise SnapshotError(
            f"hour {hour_from_t0} (index {idx}) outside the snapshot window of {len(snap.times)} h"
        )
    return idx


def synthetic_calm(lat, lon, t0: np.datetime64, hours: int) -> WeatherSnapshot:
    """All-zero weather for `hours` hours from t0 (the no-weather baseline)."""
    t0 = np.datetime64(t0, "h")
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    times = t0 + np.arange(hours) * _H
    fields = {v: np.zeros((hours, len(lat)), np.float32) for v in UNITS}
    return WeatherSnapshot(
        scenario_id="calm",
        kind="synthetic",
        times=times,
        lat=lat,
        lon=lon,
        fields=fields,
        replay_t0=t0,
        manifest={"attribution": "synthetic, no external data"},
    )
