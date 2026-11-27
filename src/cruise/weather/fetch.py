"""Fetch a weather scenario once and freeze it (CLI: python -m cruise.weather.fetch <id>)."""

import argparse
import gzip
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import yaml
from shapely.geometry import box

from cruise.config import load_config
from cruise.data.seed_files import SEED_DIR
from cruise.data.zones import load_land
from cruise.weather.openmeteo import OpenMeteoError, fetch_json, parse_response, request_url
from cruise.weather.snapshot import (
    ATTRIBUTION,
    SnapshotError,
    WeatherSnapshot,
    synthetic_calm,
    weather_lattice,
    write_snapshot,
)

PAUSE_S = 1.0


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fetch_api(
    name: str,
    api: dict,
    lat: np.ndarray,
    lon: np.ndarray,
    start: str,
    end: str,
    batch: int,
    raw_dir: Path,
    raw_sha256: dict[str, str],
    from_cache: bool,
) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray, np.ndarray, int]:
    """Fetch (or reload from raw_dir) one API over all batches.

    Returns times, fields (t, p), returned lat/lon and the number of HTTP requests made.
    """
    variables = api["variables"]
    parts: list[tuple] = []
    for b, i in enumerate(range(0, len(lat), batch)):
        fname = f"{name}_{b:02d}.json.gz"
        if from_cache:
            raw = (raw_dir / fname).read_bytes()
            payload = json.loads(gzip.decompress(raw))
        else:
            url = request_url(
                api["url"], lat[i : i + batch], lon[i : i + batch], start, end,
                api["model"], variables, api.get("extra"),
            )  # fmt: skip
            payload = fetch_json(url)
            raw = gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0)
            (raw_dir / fname).write_bytes(raw)
        raw_sha256[fname] = hashlib.sha256(raw).hexdigest()
        times, fields, rlat, rlon = parse_response(payload, variables)
        n = len(lat[i : i + batch])
        if len(rlat) != n:
            raise OpenMeteoError(f"{name} batch {b}: asked for {n} points, got {len(rlat)}")
        parts.append((times, fields, rlat, rlon))
        if not from_cache:
            time.sleep(PAUSE_S)
    times = parts[0][0]
    if any(not np.array_equal(p[0], times) for p in parts):
        raise OpenMeteoError(f"{name}: batches have different time axes")
    fields = {v: np.concatenate([p[1][v] for p in parts], axis=1) for v in variables}
    return (
        times,
        fields,
        np.concatenate([p[2] for p in parts]),
        np.concatenate([p[3] for p in parts]),
        0 if from_cache else len(parts),
    )


def _requested_lattice(land, bbox, step, n_raw):
    """Lattice the raw batches were requested on, as a superset of the current lattice.

    The first fetches used a land mask clipped exactly to the bbox, which left land points on the
    bbox edge in the lattice; the current mask is clipped with a margin. When the cached batches
    hold more points than the current lattice, rebuild that earlier lattice from the clipped mask.
    """
    lat, lon = weather_lattice(land, bbox, step)
    if len(lat) == n_raw:
        return lat, lon
    lat, lon = weather_lattice(land.intersection(box(*bbox)), bbox, step)
    if len(lat) != n_raw:
        raise SnapshotError(f"cached batches hold {n_raw} points, no known lattice has that size")
    return lat, lon


def fetch_scenario(
    scenario_id: str,
    cfg: dict,
    seed_dir: Path = SEED_DIR,
    out_root: Path = Path("scenarios/weather"),
    raw_root: Path = Path("data/cache/weather"),
    from_cache: bool = False,
) -> Path:
    """Fetch (replay) or generate (synthetic) one scenario and write it under out_root.

    With `from_cache` the snapshot is rebuilt from the raw batches in raw_root instead of calling
    the API; their sha256 must match the existing manifest. Points whose marine variables are
    NaN over the whole window are dropped and listed in the manifest (`dropped_points`).

    Raises:
        OpenMeteoError: on an API error or when marine and wind time axes differ.
        SnapshotError: on an unknown scenario, a window mismatch or a raw checksum mismatch.
    """
    wcfg = cfg["weather"]
    scen = wcfg["scenarios"].get(scenario_id)
    if scen is None:
        raise SnapshotError(f"unknown scenario {scenario_id!r}: {sorted(wcfg['scenarios'])}")
    bbox = tuple(cfg["sea_graph"]["bbox"])
    step = wcfg["lattice_deg"]
    land = load_land(seed_dir)
    t0 = np.datetime64(scen["replay_t0"], "h")
    out_dir = Path(out_root) / scenario_id
    if scen["kind"] == "synthetic":
        lat, lon = weather_lattice(land, bbox, step)
        dropped = {tuple(p) for p in _dropped_by_replays(out_root)}
        keep = [i for i in range(len(lat)) if (float(lat[i]), float(lon[i])) not in dropped]
        snap = synthetic_calm(lat[keep], lon[keep], t0, int(scen["hours"]))
        snap.manifest.update(lattice_deg=step)
        return write_snapshot(snap, out_dir)

    raw_dir = Path(raw_root) / scenario_id
    previous: dict = {}
    if from_cache:
        previous = yaml.safe_load((out_dir / "manifest.yaml").read_text(encoding="utf-8"))
        n_raw = int(previous.get("n_points", 0)) + len(previous.get("dropped_points", []))
        lat, lon = _requested_lattice(land, bbox, step, n_raw)
    else:
        lat, lon = weather_lattice(land, bbox, step)
        raw_dir.mkdir(parents=True, exist_ok=True)
    start, end, batch = scen["start"], scen["end"], int(wcfg["batch_points"])
    raw_sha256: dict[str, str] = {}
    endpoints, models, got = {}, {}, {}
    n_requests = 0
    for name in ("marine", "wind"):
        api = wcfg[name]
        got[name] = _fetch_api(
            name, api, lat, lon, start, end, batch, raw_dir, raw_sha256, from_cache
        )
        n_requests += got[name][4]
        endpoints[name], models[name] = api["url"], api["model"]
    if from_cache and raw_sha256 != previous.get("raw_sha256"):
        raise SnapshotError(f"{raw_dir}: raw batches do not match the sha256 in the manifest")
    (t_m, f_m, rlat_m, rlon_m, _), (t_w, f_w, rlat_w, rlon_w, _) = got["marine"], got["wind"]
    if not np.array_equal(t_m, t_w):
        raise OpenMeteoError(
            f"marine and wind time axes differ: {t_m[0]}..{t_m[-1]} ({len(t_m)} h) vs "
            f"{t_w[0]}..{t_w[-1]} ({len(t_w)} h)"
        )
    expected = (np.datetime64(end) - np.datetime64(start)) / np.timedelta64(1, "D") * 24 + 24
    if len(t_m) != int(expected):
        raise OpenMeteoError(f"expected {int(expected)} hourly steps, got {len(t_m)}")

    fields = {**f_m, **f_w}
    no_marine = np.all([np.isnan(f_m[v]).all(axis=0) for v in f_m], axis=0)
    keep = ~no_marine
    offset = max(np.abs(rlat_w - lat)[keep].max(), np.abs(rlon_w - lon)[keep].max())
    snap = WeatherSnapshot(
        scenario_id=scenario_id,
        kind="replay",
        times=t_m,
        lat=lat[keep],
        lon=lon[keep],
        fields={v: a[:, keep] for v, a in fields.items()},
        replay_t0=t0,
        manifest={
            "returned_lat": rlat_m[keep],
            "returned_lon": rlon_m[keep],
            "endpoints": endpoints,
            "models": models,
            "retrieved_at": previous["retrieved_at"] if from_cache else _now(),
            "raw_sha256": raw_sha256,
            "lattice_deg": step,
            "http_requests": previous["http_requests"] if from_cache else n_requests,
            "wind_max_cell_offset_deg": float(offset),
            "dropped_points": [
                [float(a), float(b)] for a, b in zip(lat[no_marine], lon[no_marine])
            ],
            "dropped_points_n": int(no_marine.sum()),
            "attribution": ATTRIBUTION,
            **({"rebuilt_at": _now()} if from_cache else {}),
        },
    )
    return write_snapshot(snap, out_dir)


def _dropped_by_replays(out_root: Path) -> list:
    """Points dropped from any frozen replay scenario (so every scenario shares one lattice)."""
    out: list = []
    for m in sorted(Path(out_root).glob("*/manifest.yaml")):
        out += yaml.safe_load(m.read_text(encoding="utf-8")).get("dropped_points", [])
    return out


def main(argv: list[str] | None = None) -> None:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scenario_id")
    ap.add_argument("--from-cache", action="store_true", help="rebuild from data/cache/weather")
    args = ap.parse_args(argv)
    print(fetch_scenario(args.scenario_id, load_config(), from_cache=args.from_cache))


if __name__ == "__main__":
    main()
