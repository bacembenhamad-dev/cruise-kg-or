import gzip
import json
from urllib.parse import parse_qs, urlparse

import numpy as np
import pytest

from cruise.config import load_config
from cruise.weather import fetch
from cruise.weather.openmeteo import OpenMeteoError
from cruise.weather.snapshot import SnapshotError


def _fake(hours_by_api):
    def fake_fetch_json(url):
        q = parse_qs(urlparse(url).query)
        n = len(q["latitude"][0].split(","))
        hours = hours_by_api["marine" if "marine" in url else "wind"]
        times = [f"2025-03-29T{h % 24:02d}:00" for h in range(hours)]
        variables = q["hourly"][0].split(",")
        hourly = {"time": times} | {v: [1.0] * hours for v in variables}
        return [{"latitude": 40.0, "longitude": 5.0, "hourly": dict(hourly)} for _ in range(n)]

    return fake_fetch_json


def _cfg():
    cfg = load_config()
    cfg["weather"]["batch_points"] = 200
    cfg["weather"]["scenarios"]["t"] = {
        "kind": "replay",
        "start": "2025-03-29",
        "end": "2025-03-29",
        "replay_t0": "2025-03-29T12:00",
    }
    return cfg


@pytest.mark.unit
def test_fetch_scenario_merges_both_apis_and_writes_raw(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "PAUSE_S", 0)
    monkeypatch.setattr(fetch, "fetch_json", _fake({"marine": 24, "wind": 24}))
    out = fetch.fetch_scenario("t", _cfg(), out_root=tmp_path / "o", raw_root=tmp_path / "r")
    from cruise.weather.snapshot import load_snapshot

    snap = load_snapshot(out)
    assert set(snap.fields) >= {"wave_height", "wind_gusts_10m"} and len(snap.times) == 24
    assert snap.manifest["http_requests"] == 6 and len(snap.manifest["raw_sha256"]) == 6
    assert len(list((tmp_path / "r" / "t").glob("*.json.gz"))) == 6


@pytest.mark.unit
def test_fetch_scenario_fails_loudly_when_time_axes_differ(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "PAUSE_S", 0)
    monkeypatch.setattr(fetch, "fetch_json", _fake({"marine": 24, "wind": 23}))
    with pytest.raises(OpenMeteoError, match="time axes differ"):
        fetch.fetch_scenario("t", _cfg(), out_root=tmp_path / "o", raw_root=tmp_path / "r")


def _fake_with_dead_first_point(hours=24):
    base = _fake({"marine": hours, "wind": hours})

    def fake(url):
        items = base(url)
        if "marine" in url:
            for k in items[0]["hourly"]:
                if k != "time":
                    items[0]["hourly"][k] = [None] * hours
        return items

    return fake


@pytest.mark.unit
def test_points_without_marine_data_are_dropped_and_listed(monkeypatch, tmp_path):
    from cruise.weather.snapshot import load_snapshot

    monkeypatch.setattr(fetch, "PAUSE_S", 0)
    monkeypatch.setattr(fetch, "fetch_json", _fake_with_dead_first_point())
    cfg = _cfg()
    cfg["weather"]["batch_points"] = 1000
    out = fetch.fetch_scenario("t", cfg, out_root=tmp_path / "o", raw_root=tmp_path / "r")
    snap = load_snapshot(out)
    m = snap.manifest
    assert m["dropped_points_n"] == 1 and len(m["dropped_points"]) == 1
    assert snap.fields["wave_height"].shape[1] == m["n_points"] == len(snap.lat)
    assert not np.isnan(snap.fields["wave_height"]).any()
    assert m["dropped_points"][0] not in np.column_stack([snap.lat, snap.lon]).tolist()


@pytest.mark.unit
def test_from_cache_rebuilds_without_http_and_keeps_retrieved_at(monkeypatch, tmp_path):
    from cruise.weather.snapshot import load_snapshot

    monkeypatch.setattr(fetch, "PAUSE_S", 0)
    monkeypatch.setattr(fetch, "fetch_json", _fake_with_dead_first_point())
    cfg = _cfg()
    cfg["weather"]["batch_points"] = 1000
    kw = {"out_root": tmp_path / "o", "raw_root": tmp_path / "r"}
    first = load_snapshot(fetch.fetch_scenario("t", cfg, **kw)).manifest

    def no_http(url):
        raise AssertionError("network used")

    monkeypatch.setattr(fetch, "fetch_json", no_http)
    again = load_snapshot(fetch.fetch_scenario("t", cfg, from_cache=True, **kw)).manifest
    assert again["retrieved_at"] == first["retrieved_at"] and again["rebuilt_at"]
    assert again["dropped_points"] == first["dropped_points"]
    assert again["http_requests"] == first["http_requests"]
    raw = tmp_path / "r" / "t" / "wind_00.json.gz"
    good = raw.read_bytes()
    other = json.loads(gzip.decompress(good))
    other[0]["hourly"]["wind_speed_10m"][0] = 99.0
    raw.write_bytes(gzip.compress(json.dumps(other).encode(), mtime=0))
    with pytest.raises(SnapshotError, match="sha256"):
        fetch.fetch_scenario("t", cfg, from_cache=True, **kw)
    raw.write_bytes(b"")
    with pytest.raises(json.JSONDecodeError):
        fetch.fetch_scenario("t", cfg, from_cache=True, **kw)
