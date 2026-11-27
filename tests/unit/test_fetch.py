from urllib.parse import parse_qs, urlparse

import pytest

from cruise.config import load_config
from cruise.weather import fetch
from cruise.weather.openmeteo import OpenMeteoError


def _fake(hours_by_api):
    def fake_fetch_json(url):
        q = parse_qs(urlparse(url).query)
        n = len(q["latitude"][0].split(","))
        hours = hours_by_api["marine" if "marine" in url else "wind"]
        times = [f"2025-03-29T{h % 24:02d}:00" for h in range(hours)]
        variables = q["hourly"][0].split(",")
        hourly = {"time": times} | {v: [1.0] * hours for v in variables}
        return [{"latitude": 40.0, "longitude": 5.0, "hourly": hourly} for _ in range(n)]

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
