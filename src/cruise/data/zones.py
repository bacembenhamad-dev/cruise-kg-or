"""Regulatory and weather zones as shapely geometries, from sourced seed definitions."""

import json
from dataclasses import dataclass
from pathlib import Path

from shapely.geometry import LineString, Polygon, box, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from cruise.data.geo import buffer_nm, line_nm
from cruise.data.seed_files import (
    SEED_DIR,
    STATUSES,
    SeedError,
    read_seed_csv,
    require_known_sources,
)

IT_MPA_BUFFER_NM = 2.0  # IT_DM_20120302: ships over 500 GT banned within 2 nm of an MPA
FR_BAN_NM = 3.0  # FR_D213: open-loop discharge banned within 3 nm of land in French waters
NOGO_ZONE = "IT_MPA"  # published legs are routed around it (ships > 500 GT banned inside)
ALL_SEA_ZONE = "MED"  # contains every node, so no IN_ZONE edge is stored for it
MIN_CROSSING_NM = 0.05  # shorter overlaps are rounding noise, no CROSSES edge

BBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class Zone:
    """A named sea area. `kind` is RegulatoryZone or WeatherZone."""

    id: str
    kind: str
    type: str
    name: str
    geometry: BaseGeometry
    source_ids: tuple[str, ...]


def dms_to_deg(d: float, m: float, s: float) -> float:
    """Degrees, minutes, seconds to decimal degrees."""
    return d + m / 60 + s / 3600


def _read_geojson(path: Path) -> BaseGeometry:
    if not path.exists():
        raise SeedError(f"missing seed file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    feats = data["features"] if data.get("type") == "FeatureCollection" else [data]
    geoms = [shape(f["geometry"] if f.get("type") == "Feature" else f) for f in feats]
    return unary_union(geoms)


def load_land(seed_dir: Path = SEED_DIR) -> BaseGeometry:
    """Western-Mediterranean land (land and minor islands) from seed/geo/land_wmed.geojson."""
    return _read_geojson(Path(seed_dir) / "geo" / "land_wmed.geojson")


def _pssa_ring(seed_dir: Path, bbox: BBox) -> Polygon:
    df = read_seed_csv(Path(seed_dir) / "geo" / "pssa_nwmed_mepc380.csv")
    require_known_sources(df["source_id"], seed_dir, "pssa_nwmed_mepc380.csv")
    bad = df.loc[~df["status"].isin(STATUSES), "pt"].tolist()
    if bad:
        raise SeedError(f"pssa_nwmed_mepc380.csv: invalid status for points {bad}")
    pts = {
        r.pt: (
            dms_to_deg(float(r.lon_deg), float(r.lon_min), float(r.lon_sec)),
            dms_to_deg(float(r.lat_deg), float(r.lat_min), float(r.lat_sec)),
        )
        for r in df.itertuples(index=False)
    }
    ring = [pts[k] for k in "ABCDEFGHIJ"]
    lon_min, _, _, lat_max = bbox
    ring += [(ring[-1][0], lat_max), (lon_min, lat_max), (lon_min, ring[0][1])]
    return Polygon(ring)


def regulatory_zones(seed_dir: Path, land: BaseGeometry, bbox: BBox) -> dict[str, Zone]:
    """The regulatory zones, all clipped to sea: MED (ECA), NWMED_PSSA, FR_3NM, IT_MPA.

    IT_MPA appears only once seed/geo/it_mpa_osm.geojson exists (raw MPA polygons from OSM,
    buffered here by 2 nm). Every zone cites its legal source first and NATURAL_EARTH, whose
    land is subtracted from it.
    """
    seed_dir = Path(seed_dir)
    zones = {
        "MED": Zone(
            "MED",
            "RegulatoryZone",
            "ECA",
            "Mediterranean Sea SOx ECA",
            box(*bbox).difference(land),
            ("IMO_MEPC361", "NATURAL_EARTH"),
        ),
        "NWMED_PSSA": Zone(
            "NWMED_PSSA",
            "RegulatoryZone",
            "PSSA",
            "North-Western Mediterranean PSSA",
            _pssa_ring(seed_dir, bbox).difference(land),
            ("IMO_MEPC380", "NATURAL_EARTH"),
        ),
    }
    france = _read_geojson(seed_dir / "geo" / "france_wmed.geojson")
    zones["FR_3NM"] = Zone(
        "FR_3NM",
        "RegulatoryZone",
        "OPENLOOP_BAN",
        "French open-loop ban, 3 nm from land",
        buffer_nm(france, FR_BAN_NM).difference(land),
        ("FR_D213", "NATURAL_EARTH"),
    )
    mpa_path = seed_dir / "geo" / "it_mpa_osm.geojson"
    if mpa_path.exists():
        zones["IT_MPA"] = Zone(
            "IT_MPA",
            "RegulatoryZone",
            "MPA_NOGO",
            "Italian marine protected areas, 2 nm",
            buffer_nm(_read_geojson(mpa_path), IT_MPA_BUFFER_NM).difference(land),
            ("IT_DM_20120302", "OSM_IT_MPA", "NATURAL_EARTH"),
        )
    require_known_sources([s for z in zones.values() for s in z.source_ids], seed_dir, "zones")
    return zones


def weather_zones(seed_dir: Path, land: BaseGeometry) -> dict[str, Zone]:
    """Weather zones from seed/geo/weather_zones.csv (boxes minus land)."""
    df = read_seed_csv(Path(seed_dir) / "geo" / "weather_zones.csv")
    require_known_sources(df["source_id"], seed_dir, "weather_zones.csv")
    return {
        r.id: Zone(
            r.id,
            "WeatherZone",
            "WEATHER",
            r.name,
            box(float(r.lon_min), float(r.lat_min), float(r.lon_max), float(r.lat_max)).difference(
                land
            ),
            (r.source_id,),
        )
        for r in df.itertuples(index=False)
    }


def zone_crossings(line: LineString, zones: dict[str, Zone]) -> list[dict]:
    """nm of `line` inside each zone, for zones crossed over more than MIN_CROSSING_NM.

    Weather zones are disjoint boxes that share edges: a stretch lying on a shared edge is
    counted once, in the weather zone listed first, so a leg's weather-zone lengths never add
    up to more than the leg. Regulatory zones overlap by design and are measured whole.
    """
    out = []
    counted = None  # weather-zone stretches already attributed
    for z in zones.values():
        piece = line.intersection(z.geometry)
        if z.kind == "WeatherZone":
            if counted is not None:
                piece = piece.difference(counted)
            counted = piece if counted is None else counted.union(piece)
        nm = line_nm(piece)
        if nm > MIN_CROSSING_NM:
            out.append({"z": z.id, "nm": round(nm, 1)})
    return out
