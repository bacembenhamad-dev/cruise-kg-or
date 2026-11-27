"""Open-Meteo HTTP client and response parser (standard library only)."""

import json
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from urllib.parse import urlencode

import numpy as np

USER_AGENT = "cruise-kg-or/0.1"


class OpenMeteoError(RuntimeError):
    """The Open-Meteo API returned an error or an unusable payload."""


def request_url(
    base: str,
    lats: Sequence[float],
    lons: Sequence[float],
    start: str,
    end: str,
    model: str,
    variables: Sequence[str],
    extra: dict[str, str] | None = None,
) -> str:
    """Build a GET URL for a batch of points, pinned to one model and GMT timestamps."""
    params = {
        "latitude": ",".join(f"{v:g}" for v in lats),
        "longitude": ",".join(f"{v:g}" for v in lons),
        "start_date": start,
        "end_date": end,
        "hourly": ",".join(variables),
        "models": model,
        "timezone": "GMT",
        **(extra or {}),
    }
    return f"{base}?{urlencode(params, safe=',')}"


def _reason(body: bytes) -> str | None:
    try:
        data = json.loads(body)
    except ValueError:
        return None
    return data.get("reason") if isinstance(data, dict) else None


def fetch_json(url: str, timeout_s: float = 60, retries: int = 3) -> list | dict:
    """GET a URL and decode JSON; retry network errors, 429 and 5xx with backoff.

    Raises:
        OpenMeteoError: on an API error (the API's `reason` is surfaced) or exhausted retries.
    """
    last: Exception | None = None
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            reason = _reason(exc.read()) or f"HTTP {exc.code} {exc.reason}"
            err = OpenMeteoError(f"Open-Meteo error {exc.code}: {reason}")
            if exc.code != 429 and exc.code < 500:
                raise err from exc
            last = err
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last = exc
        if attempt < retries - 1:
            time.sleep(2.0 * 2**attempt)
    raise OpenMeteoError(f"Open-Meteo request failed after {retries} attempts: {last}") from last


def parse_response(
    payload: list | dict, variables: Sequence[str]
) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray, np.ndarray]:
    """Parse a one- or multi-location payload.

    Returns:
        times (datetime64[h], UTC), fields {variable: float32 (t, p), NaN for null},
        returned latitude (p,), returned longitude (p,) (model grid cell centres).

    Raises:
        OpenMeteoError: on an error payload, a missing variable or mismatched time axes.
    """
    if isinstance(payload, dict) and payload.get("error"):
        raise OpenMeteoError(f"Open-Meteo error: {payload.get('reason', 'unknown reason')}")
    items = payload if isinstance(payload, list) else [payload]
    if not items:
        raise OpenMeteoError("empty Open-Meteo payload")
    times: np.ndarray | None = None
    cols: dict[str, list[np.ndarray]] = {v: [] for v in variables}
    for item in items:
        hourly = item.get("hourly") if isinstance(item, dict) else None
        if not hourly or "time" not in hourly:
            raise OpenMeteoError("payload item has no hourly.time")
        t = np.array(hourly["time"], dtype="datetime64[h]")
        if times is None:
            times = t
        elif not np.array_equal(times, t):
            raise OpenMeteoError("locations in one payload have different time axes")
        for v in variables:
            if v not in hourly:
                raise OpenMeteoError(f"variable {v} missing from payload")
            cols[v].append(np.array([np.nan if x is None else x for x in hourly[v]], np.float32))
    fields = {v: np.stack(c, axis=1) for v, c in cols.items()}
    lat = np.array([float(i["latitude"]) for i in items])
    lon = np.array([float(i["longitude"]) for i in items])
    return times, fields, lat, lon
