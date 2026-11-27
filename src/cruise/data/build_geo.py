"""Build the committed land masks from Natural Earth (run once: python -m cruise.data.build_geo).

Downloads ne_10m_land, ne_10m_minor_islands and ne_10m_admin_0_countries (v5.1.1, public
domain) into data/cache/raw/, clips them to the sea_graph bbox grown by MARGIN_DEG and writes
seed/geo/land_wmed.geojson (land + minor islands) and seed/geo/france_wmed.geojson.
"""

import io
import json
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path

import shapely
from shapely.geometry import box, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from cruise.config import load_config
from cruise.data.seed_files import SEED_DIR

BASE_URL = "https://naciscdn.org/naturalearth/10m"
RAW_DIR = Path("data/cache/raw")
SIMPLIFY_DEG = 0.0  # raise (<= 0.001) only if a GeoJSON exceeds 3 MB
MARGIN_DEG = 1.0  # land past the bbox edge, so edge grid points fall inside land, not on its border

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


if __name__ == "__main__":
    build()
