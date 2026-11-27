"""Fetch a weather scenario once and freeze it (CLI: python -m cruise.weather.fetch <id>)."""

import argparse
import gzip
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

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
_H = np.timedelta64(1, "h")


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
) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray, np.ndarray, int]:
    """Fetch one API over all batches; returns times, fields (t, p), returned lat/lon, requests."""
    variables = api["variables"]
    parts: list[tuple] = []
    for b, i in enumerate(range(0, len(lat), batch)):
        url = request_url(
            api["url"], lat[i : i + batch], lon[i : i + batch], start, end,
            api["model"], variables, api.get("extra"),
        )  # fmt: skip
        payload = fetch_json(url)
        raw = gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0)
        fname = f"{name}_{b:02d}.json.gz"
        (raw_dir / fname).write_bytes(raw)
        raw_sha256[fname] = hashlib.sha256(raw).hexdigest()
        times, fields, rlat, rlon = parse_response(payload, variables)
        n = len(lat[i : i + batch])
        if len(rlat) != n:
            raise OpenMeteoError(f"{name} batch {b}: asked for {n} points, got {len(rlat)}")
        parts.append((times, fields, rlat, rlon))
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
        len(parts),
    )


def fetch_scenario(
    scenario_id: str,
    cfg: dict,
    seed_dir: Path = SEED_DIR,
    out_root: Path = Path("scenarios/weather"),
    raw_root: Path = Path("data/cache/weather"),
) -> Path:
    """Fetch (replay) or generate (synthetic) one scenario and write it under out_root.

    Raises:
        OpenMeteoError: on an API error or when marine and wind time axes differ.
        SnapshotError: on an unknown scenario or a window that does not cover the request.
    """
    wcfg = cfg["weather"]
    scen = wcfg["scenarios"].get(scenario_id)
    if scen is None:
        raise SnapshotError(f"unknown scenario {scenario_id!r}: {sorted(wcfg['scenarios'])}")
    bbox = tuple(cfg["sea_graph"]["bbox"])
    step = wcfg["lattice_deg"]
    lat, lon = weather_lattice(load_land(seed_dir), bbox, step)
    t0 = np.datetime64(scen["replay_t0"], "h")
    out_dir = Path(out_root) / scenario_id
    if scen["kind"] == "synthetic":
        snap = synthetic_calm(lat, lon, t0, int(scen["hours"]))
        snap.manifest.update(lattice_deg=step)
        return write_snapshot(snap, out_dir)

    raw_dir = Path(raw_root) / scenario_id
    raw_dir.mkdir(parents=True, exist_ok=True)
    start, end, batch = scen["start"], scen["end"], int(wcfg["batch_points"])
    raw_sha256: dict[str, str] = {}
    endpoints, models, got = {}, {}, {}
    n_requests = 0
    for name in ("marine", "wind"):
        api = wcfg[name]
        got[name] = _fetch_api(name, api, lat, lon, start, end, batch, raw_dir, raw_sha256)
        n_requests += got[name][4]
        endpoints[name], models[name] = api["url"], api["model"]
    (t_m, f_m, rlat_m, rlon_m, _), (t_w, f_w, rlat_w, rlon_w, _) = got["marine"], got["wind"]
    if not np.array_equal(t_m, t_w):
        raise OpenMeteoError(
            f"marine and wind time axes differ: {t_m[0]}..{t_m[-1]} ({len(t_m)} h) vs "
            f"{t_w[0]}..{t_w[-1]} ({len(t_w)} h)"
        )
    expected = (np.datetime64(end) - np.datetime64(start)) / np.timedelta64(1, "D") * 24 + 24
    if len(t_m) != int(expected):
        raise OpenMeteoError(f"expected {int(expected)} hourly steps, got {len(t_m)}")
    snap = WeatherSnapshot(
        scenario_id=scenario_id,
        kind="replay",
        times=t_m,
        lat=lat,
        lon=lon,
        fields={**f_m, **f_w},
        replay_t0=t0,
        manifest={
            "returned_lat": rlat_m,
            "returned_lon": rlon_m,
            "endpoints": endpoints,
            "models": models,
            "retrieved_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "raw_sha256": raw_sha256,
            "lattice_deg": step,
            "http_requests": n_requests,
            "wind_max_cell_offset_deg": float(
                max(np.abs(rlat_w - lat).max(), np.abs(rlon_w - lon).max())
            ),
            "attribution": ATTRIBUTION,
        },
    )
    return write_snapshot(snap, out_dir)


def main(argv: list[str] | None = None) -> None:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scenario_id")
    args = ap.parse_args(argv)
    print(fetch_scenario(args.scenario_id, load_config()))


if __name__ == "__main__":
    main()
