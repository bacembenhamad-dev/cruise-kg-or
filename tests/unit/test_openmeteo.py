import json
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pytest

from cruise.weather.openmeteo import OpenMeteoError, fetch_json, parse_response, request_url

FIXTURES = Path(__file__).parent.parent / "fixtures"
MARINE = "https://marine-api.open-meteo.com/v1/marine"


def _load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.unit
def test_url_pins_model_and_utc():
    url = request_url(
        MARINE, [42.04], [4.63], "2025-03-29", "2025-04-05", "meteofrance_wave",
        ["wave_height"], {"cell_selection": "sea"},
    )  # fmt: skip
    q = parse_qs(urlparse(url).query)
    assert q["models"] == ["meteofrance_wave"] and q["timezone"] == ["GMT"]
    assert q["start_date"] == ["2025-03-29"] and q["cell_selection"] == ["sea"]
    assert q["hourly"] == ["wave_height"] and q["latitude"] == ["42.04"]


@pytest.mark.unit
def test_parse_keeps_null_as_nan_and_returned_coords():
    times, f, lat, lon = parse_response(_load("openmeteo_marine_2pts.json"), ["wave_height"])
    assert f["wave_height"].shape == (4, 2) and np.isnan(f["wave_height"][1, 1])
    assert f["wave_height"].dtype == np.float32
    assert lat[0] == pytest.approx(42.0417) and times[0] == np.datetime64("2025-03-29T00", "h")
    assert times.dtype == np.dtype("datetime64[h]") and lon.shape == (2,)


@pytest.mark.unit
def test_parse_single_object_is_one_point():
    one = _load("openmeteo_marine_2pts.json")[0]
    _, f, lat, _ = parse_response(one, ["wave_height"])
    assert f["wave_height"].shape == (4, 1) and lat.shape == (1,)


@pytest.mark.unit
def test_error_payload_raises_with_reason():
    with pytest.raises(OpenMeteoError, match="Invalid value"):
        parse_response(_load("openmeteo_error.json"), ["wave_height"])


@pytest.mark.unit
def test_missing_variable_raises():
    with pytest.raises(OpenMeteoError, match="wave_period"):
        parse_response(_load("openmeteo_marine_2pts.json"), ["wave_period"])


@pytest.mark.unit
def test_fetch_json_surfaces_400_reason(monkeypatch):
    body = (FIXTURES / "openmeteo_error.json").read_bytes()

    def fake(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, BytesIO(body))

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    with pytest.raises(OpenMeteoError, match="Invalid value"):
        fetch_json("https://example.invalid/x", retries=3)


def _http_error(code):
    return urllib.error.HTTPError("u", code, "x", {}, BytesIO(b"{}"))


@pytest.mark.unit
@pytest.mark.parametrize("exc", [_http_error(429), _http_error(503), urllib.error.URLError("down")])
def test_fetch_json_retries_then_raises(monkeypatch, exc):
    calls, sleeps = [], []

    def fake(req, timeout):
        calls.append(1)
        raise exc

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    monkeypatch.setattr("time.sleep", sleeps.append)
    with pytest.raises(OpenMeteoError, match="3 attempts"):
        fetch_json("https://example.invalid/x", retries=3)
    assert len(calls) == 3 and sleeps == [2.0, 4.0]


@pytest.mark.unit
def test_fetch_json_recovers_after_transient_error(monkeypatch):
    class Resp(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    seq = [_http_error(500), Resp(b'{"ok": 1}')]

    def fake(req, timeout):
        item = seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert fetch_json("https://example.invalid/x") == {"ok": 1}


@pytest.mark.unit
def test_fetch_json_400_does_not_retry(monkeypatch):
    calls = []

    def fake(req, timeout):
        calls.append(1)
        raise _http_error(400)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    with pytest.raises(OpenMeteoError):
        fetch_json("https://example.invalid/x")
    assert len(calls) == 1
