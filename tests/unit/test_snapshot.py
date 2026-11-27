import shutil
from pathlib import Path

import numpy as np
import pytest
import yaml
from shapely.geometry import Point

from cruise.weather.snapshot import (
    SnapshotError,
    index_at,
    load_snapshot,
    manifest_sha256,
    synthetic_calm,
    weather_lattice,
    write_snapshot,
)
from tests.constants import BBOX

T0 = np.datetime64("2025-03-29T12", "h")


def _calm(hours=48):
    return synthetic_calm(np.array([42.0]), np.array([4.5]), T0, hours)


@pytest.mark.unit
def test_snapshot_round_trip_and_tamper(tmp_path):
    snap = _calm()
    out = write_snapshot(snap, tmp_path / "calm")
    back = load_snapshot(out)
    assert back.times[0] == snap.times[0] and back.fields.keys() == snap.fields.keys()
    assert back.kind == "synthetic" and back.replay_t0 == snap.replay_t0
    assert np.array_equal(back.lat, snap.lat)
    (out / "fields.npz").write_bytes((out / "fields.npz").read_bytes() + b"x")
    with pytest.raises(SnapshotError, match="sha256"):
        load_snapshot(out)


def _copy_scenario(tmp_path, sid="mistral_2025_03"):
    out = tmp_path / sid
    shutil.copytree(Path("scenarios/weather") / sid, out)
    return out


def _edit_manifest(out, resign=True, **changes):
    path = out / "manifest.yaml"
    m = yaml.safe_load(path.read_text(encoding="utf-8"))
    for k, v in changes.items():
        if v is _DELETE:
            m.pop(k)
        else:
            m[k] = v
    if resign:
        m["manifest_sha256"] = manifest_sha256(m)
    path.write_text(yaml.safe_dump(m, sort_keys=False), encoding="utf-8")


_DELETE = object()


@pytest.mark.unit
def test_committed_manifests_carry_their_own_sha256(scen):
    for sid in scen:
        m = yaml.safe_load(
            (Path("scenarios/weather") / sid / "manifest.yaml").read_text(encoding="utf-8")
        )
        assert m["manifest_sha256"] == manifest_sha256(m), sid


@pytest.mark.unit
def test_edited_replay_t0_is_rejected(tmp_path):
    out = _copy_scenario(tmp_path)
    text = (out / "manifest.yaml").read_text(encoding="utf-8")
    assert "replay_t0: 2025-03-29T12:00" in text
    (out / "manifest.yaml").write_text(
        text.replace("replay_t0: 2025-03-29T12:00", "replay_t0: 2025-03-29T18:00"),
        encoding="utf-8",
    )
    with pytest.raises(SnapshotError, match="manifest sha256"):
        load_snapshot(out)


@pytest.mark.unit
def test_unknown_kind_is_rejected_even_when_resigned(tmp_path):
    out = _copy_scenario(tmp_path)
    _edit_manifest(out, kind="banana", resign=False)
    with pytest.raises(SnapshotError, match="manifest sha256"):
        load_snapshot(out)
    _edit_manifest(out, kind="banana")
    with pytest.raises(SnapshotError, match="kind"):
        load_snapshot(out)


@pytest.mark.unit
@pytest.mark.parametrize("key", ["window_start", "window_end", "replay_t0", "variables"])
def test_manifest_missing_a_key_is_rejected(tmp_path, key):
    out = _copy_scenario(tmp_path)
    _edit_manifest(out, **{key: _DELETE})
    with pytest.raises(SnapshotError, match=key):
        load_snapshot(out)


@pytest.mark.unit
def test_manifest_window_must_match_the_npz_times(tmp_path):
    out = _copy_scenario(tmp_path)
    _edit_manifest(out, window_start="2025-03-28T00:00")
    with pytest.raises(SnapshotError, match="window_start"):
        load_snapshot(out)


@pytest.mark.unit
@pytest.mark.parametrize("text", ["- just\n- a list\n", "a: [unclosed\n", "replay_t0: 12\n"])
def test_malformed_manifest_is_a_snapshot_error(tmp_path, text):
    out = _copy_scenario(tmp_path)
    (out / "manifest.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(SnapshotError):
        load_snapshot(out)


@pytest.mark.unit
def test_bad_replay_t0_value_is_a_snapshot_error(tmp_path):
    out = _copy_scenario(tmp_path)
    _edit_manifest(out, replay_t0="not a time")
    with pytest.raises(SnapshotError, match="replay_t0"):
        load_snapshot(out)


@pytest.mark.unit
def test_load_missing_dir_raises(tmp_path):
    with pytest.raises(SnapshotError):
        load_snapshot(tmp_path / "nope")


@pytest.mark.unit
def test_index_at_inside_and_outside_window():
    snap = _calm()
    assert index_at(snap, 0) == 0 and index_at(snap, 47) == 47
    with pytest.raises(SnapshotError):
        index_at(snap, 48)
    with pytest.raises(SnapshotError):
        index_at(snap, -1)


@pytest.mark.unit
def test_index_at_offset_and_off_grid():
    snap = _calm()
    snap2 = type(snap)(**{**snap.__dict__, "replay_t0": T0 + np.timedelta64(5, "h")})
    assert index_at(snap2, 3) == 8
    assert index_at(snap, 0.4) == 0 and index_at(snap, 0.6) == 1
    with pytest.raises(SnapshotError):
        index_at(snap, 47.6)


@pytest.mark.unit
def test_index_at_half_hours_round_up():
    snap = _calm()  # replay_t0 on the hour
    assert index_at(snap, 0.5) == 1 and index_at(snap, 1.5) == 2


@pytest.mark.unit
@pytest.mark.parametrize("hour", [float("nan"), float("inf"), float("-inf")])
def test_index_at_non_finite_hour_raises(hour):
    with pytest.raises(SnapshotError, match="finite"):
        index_at(_calm(), hour)


@pytest.mark.unit
def test_lattice_is_sea_only(land):
    lat, lon = weather_lattice(land, BBOX, 0.5)
    assert 250 <= len(lat) <= 550 and not any(land.contains(Point(x, y)) for x, y in zip(lon, lat))
    assert lon.min() >= BBOX[0] and lat.max() <= BBOX[3]


@pytest.mark.unit
def test_returned_coords_round_trip_and_default(tmp_path):
    snap = _calm()
    ret = {"returned_lat": np.array([42.0417]), "returned_lon": np.array([4.625])}
    snap = type(snap)(**{**snap.__dict__, "manifest": {**snap.manifest, **ret}})
    out = write_snapshot(snap, tmp_path / "a")
    back = load_snapshot(out)
    assert back.manifest["returned_lat"][0] == pytest.approx(42.0417)
    assert back.manifest["returned_lon"][0] == pytest.approx(4.625)
    assert "returned_lat" not in (out / "manifest.yaml").read_text(encoding="utf-8")
    dflt = load_snapshot(write_snapshot(_calm(), tmp_path / "b"))
    assert np.array_equal(dflt.manifest["returned_lat"], dflt.lat)
