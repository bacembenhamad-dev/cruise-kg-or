"""Build the committed land masks from Natural Earth (run once: python -m cruise.data.build_geo).

Downloads ne_10m_land, ne_10m_minor_islands and ne_10m_admin_0_countries (v5.1.1, public
domain) into data/cache/raw/, clips them to the sea_graph bbox grown by MARGIN_DEG and writes
seed/geo/land_wmed.geojson (land + minor islands) and seed/geo/france_wmed.geojson.

`--mpa` instead sends one Overpass query (OpenStreetMap, ODbL) for the Italian marine protected
areas, caches the raw answer in data/cache/raw/it_mpa_overpass.json and writes the raw,
unbuffered polygons of the state MPAs to seed/geo/it_mpa_osm.geojson (`--from-cache` skips the
request; WWF "Oasi blu" and FAI reserves are left out).
"""

import argparse
import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path

import shapely
from shapely.geometry import LineString, box, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

from cruise.config import load_config
from cruise.data.seed_files import SEED_DIR
from cruise.data.zones import load_land

BASE_URL = "https://naciscdn.org/naturalearth/10m"
RAW_DIR = Path("data/cache/raw")
SIMPLIFY_DEG = 0.0  # raise (<= 0.001) only if a GeoJSON exceeds 3 MB
MARGIN_DEG = 1.0  # land past the bbox edge, so edge grid points fall inside land, not on its border

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_QUERY = """[out:json][timeout:180];
area["ISO3166-1"="IT"][admin_level=2]->.it;
(
  relation["boundary"="protected_area"]["name"~"area marina protetta|AMP |parco sommerso|riserva marina|secche",i](area.it)(35,6,44.6,16.5);
  relation["boundary"="protected_area"]["protection_title"~"marin",i](area.it)(35,6,44.6,16.5);
  relation["boundary"="national_park"]["name"~"arcipelago",i](area.it)(35,6,44.6,16.5);
);
out geom;
"""  # noqa: E501
MPA_CACHE = "it_mpa_overpass.json"
# Reserves the query returns that are not state marine protected areas (the decree's scope):
# WWF "Oasi blu" (protection_title "Oasi marina") and FAI (Fondo per l'Ambiente Italiano) sites.
NON_STATE_RULES = (
    ("protection_title", re.compile(r"Oasi")),
    ("operator", re.compile(r"\bFAI\b")),
    ("owner", re.compile(r"\bFAI\b")),
    ("name", re.compile(r"Baia di Ieranto")),
)
MPA_SIMPLIFY_DEG = 0.0005  # applied only if the GeoJSON exceeds MPA_MAX_BYTES
MPA_MAX_BYTES = 3_000_000

BBox = tuple[float, float, float, float]


def clip_to_bbox(geom: BaseGeometry, bbox: BBox) -> BaseGeometry:
    """Clip a geometry to (lon_min, lat_min, lon_max, lat_max)."""
    return geom.intersection(box(*bbox))


def geometry_from_shapes(shapes: Iterable) -> BaseGeometry:
    """Union of shapes exposing `__geo_interface__`, each repaired if invalid."""
    parts = []
    for s in shapes:
        g = shape(s.__geo_interface__)
        parts.append(g if g.is_valid else shapely.make_valid(g))
    return unary_union(parts)


def _download(kind: str, name: str, raw_dir: Path) -> Path:
    path = raw_dir / f"{name}.zip"
    if not path.exists():
        raw_dir.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        for attempt in range(3):  # the CDN occasionally truncates a transfer
            try:
                urllib.request.urlretrieve(f"{BASE_URL}/{kind}/{name}.zip", part)
                break
            except urllib.error.ContentTooShortError:
                if attempt == 2:
                    raise
        part.replace(path)
    return path


def _read_shapes(zip_path: Path, bbox: BBox, where: Callable[[dict], bool] | None = None) -> list:
    """Shapes of a zipped shapefile meeting bbox (and whose record passes `where`)."""
    import shapefile  # pyshp: dev dependency, this build script only

    with zipfile.ZipFile(zip_path) as zf:
        member = {Path(n).suffix: n for n in zf.namelist()}
        reader = shapefile.Reader(
            shp=io.BytesIO(zf.read(member[".shp"])),
            shx=io.BytesIO(zf.read(member[".shx"])),
            dbf=io.BytesIO(zf.read(member[".dbf"])),
        )
        out = []
        for sr in reader.iterShapeRecords():
            if sr.shape.shapeType == shapefile.NULL:
                continue
            x0, y0, x1, y1 = sr.shape.bbox
            if x1 < bbox[0] or x0 > bbox[2] or y1 < bbox[1] or y0 > bbox[3]:
                continue
            if where is None or where(sr.record.as_dict()):
                out.append(sr.shape)
        return out


def _write_geojson(geom: BaseGeometry, path: Path, name: str) -> None:
    if SIMPLIFY_DEG:
        geom = geom.simplify(SIMPLIFY_DEG, preserve_topology=True)
    geom = shapely.set_precision(geom, 1e-6)
    fc = {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {"name": name}, "geometry": mapping(geom)}],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fc, separators=(",", ":")) + "\n", encoding="utf-8")


def build(seed_dir: Path = SEED_DIR, raw_dir: Path = RAW_DIR) -> None:
    """Download Natural Earth, clip to the sea_graph bbox and write the two GeoJSON files."""
    sea_bbox: BBox = tuple(load_config()["sea_graph"]["bbox"])
    bbox = (
        sea_bbox[0] - MARGIN_DEG,
        sea_bbox[1] - MARGIN_DEG,
        sea_bbox[2] + MARGIN_DEG,
        sea_bbox[3] + MARGIN_DEG,
    )
    land_shapes = _read_shapes(_download("physical", "ne_10m_land", raw_dir), bbox)
    land_shapes += _read_shapes(_download("physical", "ne_10m_minor_islands", raw_dir), bbox)
    france_shapes = _read_shapes(
        _download("cultural", "ne_10m_admin_0_countries", raw_dir),
        bbox,
        where=lambda r: r["ADM0_A3"] == "FRA",
    )
    geo = Path(seed_dir) / "geo"
    land = clip_to_bbox(geometry_from_shapes(land_shapes), bbox)
    france = clip_to_bbox(geometry_from_shapes(france_shapes), bbox)
    _write_geojson(land, geo / "land_wmed.geojson", "land")
    _write_geojson(france, geo / "france_wmed.geojson", "france")


def assemble_relation(rel: dict) -> BaseGeometry | None:
    """Polygon (union of the closed rings) of an Overpass `out geom` relation, or None."""
    lines = [
        LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
        for m in rel.get("members", [])
        if m.get("type") == "way" and len(m.get("geometry") or []) >= 2
    ]
    if not lines:
        return None
    pieces = list(polygonize(unary_union(lines)))
    return unary_union(pieces) if pieces else None


def non_state_reason(tags: dict) -> str | None:
    """Why an OSM protected area is not a state MPA (`key ~ pattern`), or None if it is one."""
    for key, pattern in NON_STATE_RULES:
        if pattern.search(str(tags.get(key, ""))):
            return f"{key} ~ {pattern.pattern}"
    return None


def _overpass(raw_dir: Path) -> dict:
    """One POST of OVERPASS_QUERY; waits 60 s and retries at most twice on 429/504."""
    import urllib.parse

    body = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode()
    req = urllib.request.Request(
        OVERPASS_URL, data=body, headers={"User-Agent": "cruise-kg-or/0.1"}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                raw = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 504) or attempt == 2:
                raise
            time.sleep(60)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / MPA_CACHE).write_bytes(raw)
    return json.loads(raw)


def build_mpa(
    seed_dir: Path = SEED_DIR, raw_dir: Path = RAW_DIR, from_cache: bool = False
) -> tuple[int, list[str], list[str]]:
    """Write seed/geo/it_mpa_osm.geojson.

    Relations that are not state MPAs (`non_state_reason`) are left out.

    Returns:
        (relations returned, kept feature names, excluded "name (reason)" entries).
    """
    cache = raw_dir / MPA_CACHE
    data = json.loads(cache.read_text(encoding="utf-8")) if from_cache else _overpass(raw_dir)
    land = load_land(seed_dir)
    elements = [e for e in data["elements"] if e.get("type") == "relation"]
    feats, excluded = [], []
    for rel in sorted(elements, key=lambda e: e["id"]):
        tags = rel.get("tags", {})
        reason = non_state_reason(tags)
        if reason is not None:
            excluded.append(f"{tags.get('name', rel['id'])} ({reason})")
            continue
        poly = assemble_relation(rel)
        if poly is None or not poly.is_valid:
            poly = shapely.make_valid(poly) if poly is not None else None
        if poly is None or poly.difference(land).area <= 0:
            continue
        feats.append((str(tags.get("name", f"relation {rel['id']}")), rel["id"], tags, poly))

    def write(tol: float) -> str:
        features = []
        for name, osm_id, tags, poly in feats:
            g = poly.simplify(tol, preserve_topology=True) if tol else poly
            g = shapely.set_precision(g, 1e-6)
            features.append(
                {
                    "type": "Feature",
                    "properties": {"name": name, "osm_id": int(osm_id), "tags": tags},
                    "geometry": mapping(g),
                }
            )
        return json.dumps(
            {"type": "FeatureCollection", "features": features}, separators=(",", ":")
        )

    text = write(0.0)
    if len(text.encode()) > MPA_MAX_BYTES:
        text = write(MPA_SIMPLIFY_DEG)
        print(f"it_mpa_osm.geojson > 3 MB: simplified with tolerance {MPA_SIMPLIFY_DEG} deg")
    out = Path(seed_dir) / "geo" / "it_mpa_osm.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + chr(10), encoding="utf-8")
    return len(elements), [f[0] for f in feats], excluded


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mpa", action="store_true", help="Italian MPAs from Overpass (OSM)")
    ap.add_argument("--from-cache", action="store_true", help="with --mpa: reuse the cached answer")
    args = ap.parse_args()
    if args.mpa:
        n, names, excluded = build_mpa(from_cache=args.from_cache)
        print(f"{n} relations returned, {len(names)} kept, {len(excluded)} not state MPAs:")
        print(chr(10).join(sorted(names)))
        print("excluded:", *sorted(excluded), sep=chr(10) + "  ")
    else:
        build()
