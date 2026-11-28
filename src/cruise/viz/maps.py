"""Significant wave height map (Plotly Scattergeo, no tiles, works offline)."""

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from shapely.geometry import LineString, MultiPolygon, Polygon

from cruise.config import load_config
from cruise.data.fleet import PortCall
from cruise.data.sea_graph import SeaGraph, route_geometry
from cruise.data.zones import NOGO_ZONE, Zone
from cruise.weather.snapshot import WeatherSnapshot, index_at, load_scenarios

HS_RANGE_M = (0.0, 7.0)
OUT_DIR = Path("outputs")
CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0)"
MODEL_NAMES = {"meteofrance_wave": "Météo-France MFWAM", "ecmwf_ifs": "ECMWF IFS"}


def scenario_subtitle(snap: WeatherSnapshot) -> str:
    """What the fields are: a replay of past fields (dated) or a synthetic scenario.

    The map subtitle and the M1 CLI header both use it."""
    if snap.kind != "replay":
        return "Scénario synthétique"
    day = datetime.fromisoformat(snap.manifest["window_start"]).strftime("%d/%m/%Y")
    return f"Rejeu des champs du {day} (UTC) — pas la météo observée de la croisière"


def _credit(snap: WeatherSnapshot) -> str | None:
    """Open-Meteo credit with the wave and wind models of a replay; None for synthetic data."""
    if snap.kind != "replay":
        return None
    models = snap.manifest.get("models") or {}
    names = [
        f"{label} {MODEL_NAMES.get(models[key], models[key])}"
        for key, label in (("marine", "vagues"), ("wind", "vent"))
        if key in models
    ]
    return " — ".join([CREDIT, ", ".join(names)]) if names else CREDIT


def _rings(geom) -> list[np.ndarray]:
    """Exterior rings of a Polygon/MultiPolygon as (n, 2) lon/lat arrays."""
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    return [np.asarray(p.exterior.coords) for p in polys if isinstance(p, Polygon)]


def hs_map(
    snap: WeatherSnapshot,
    hour_from_t0: float,
    legs: list[LineString],
    zones: dict[str, Zone] | None = None,
    routes: list[LineString] | None = None,
) -> go.Figure:
    """Wave-height map at `hour_from_t0`: Hs markers, the legs, M1 routes, optional zones.

    Trace order: "Hs (m)", then "Leg 1".."Leg n", then the dashed "M1 leg 1".."M1 leg k" of
    `routes` (when given), then one trace per zone id. The subtitle
    says whether the fields are a dated replay or synthetic; replays carry the Open-Meteo
    credit as a note at the bottom.

    Raises:
        SnapshotError: if the hour is outside the snapshot window.
    """
    hs = np.asarray(snap.fields["wave_height"][index_at(snap, hour_from_t0)], dtype=float)
    ok = np.isfinite(hs)
    fig = go.Figure()
    fig.add_trace(
        go.Scattergeo(
            lon=snap.lon[ok],
            lat=snap.lat[ok],
            mode="markers",
            name="Hs (m)",
            marker={
                "color": hs[ok],
                "cmin": HS_RANGE_M[0],
                "cmax": HS_RANGE_M[1],
                "colorscale": "Viridis",
                "size": 9,
                "colorbar": {"title": "Hs (m)"},
            },
            hovertemplate="Hs = %{marker.color:.2f} m<extra></extra>",
        )
    )
    for n, line in enumerate(legs, start=1):
        lon, lat = (np.asarray(c) for c in line.xy)
        fig.add_trace(
            go.Scattergeo(
                lon=lon, lat=lat, mode="lines", name=f"Leg {n}", line={"width": 3, "color": "black"}
            )
        )
    for n, line in enumerate(routes or [], start=1):
        lon, lat = (np.asarray(c) for c in line.xy)
        fig.add_trace(
            go.Scattergeo(
                lon=lon,
                lat=lat,
                mode="lines",
                name=f"M1 leg {n}",
                line={"width": 3, "color": "darkorange", "dash": "dash"},
            )
        )
    for zid, zone in (zones or {}).items():
        lon, lat = [], []
        for ring in _rings(zone.geometry):
            lon += [*ring[:, 0], None]
            lat += [*ring[:, 1], None]
        fig.add_trace(
            go.Scattergeo(
                lon=lon,
                lat=lat,
                mode="lines",
                name=zid,
                line={"width": 1.5, "dash": "dot", "color": "crimson"},
                hovertext=zone.name,
                hoverinfo="text",
            )
        )
    lon_min, lat_min, lon_max, lat_max = load_config()["sea_graph"]["bbox"]
    fig.update_geos(
        projection_type="mercator",
        lonaxis_range=[lon_min, lon_max],
        lataxis_range=[lat_min, lat_max],
        showland=True,
        landcolor="rgb(235, 235, 225)",
        showocean=True,
        oceancolor="rgb(225, 238, 248)",
        showcountries=True,
        resolution=50,
    )
    fig.update_layout(
        title={
            "text": (
                f"Hauteur significative des vagues — {snap.scenario_id} — T0 + {hour_from_t0:g} h"
            ),
            "subtitle": {"text": scenario_subtitle(snap)},
        },
        margin={"l": 10, "r": 10, "t": 70, "b": 30},
    )
    credit = _credit(snap)
    if credit:
        fig.add_annotation(
            text=credit,
            xref="paper",
            yref="paper",
            x=0,
            y=0,
            xanchor="left",
            yanchor="top",
            yshift=-4,
            showarrow=False,
            font={"size": 10},
        )
    return fig


def published_legs(
    graph: SeaGraph, calls: list[PortCall], zones: dict[str, Zone]
) -> list[LineString]:
    """The published legs as (lon, lat) lines: shortest sea routes around the NOGO_ZONE lanes."""
    avoid = zones.get(NOGO_ZONE)
    return [
        route_geometry(graph, a.port_id, b.port_id, avoid=avoid)[1]
        for a, b in zip(calls, calls[1:], strict=False)
    ]


def main(argv: list[str]) -> None:
    """CLI: `python -m cruise.viz.maps <scenario_id> <hour>` writes outputs/hs_<id>_h<hour>.html."""
    from cruise.data.fleet import load_itinerary
    from cruise.data.sea_graph import load_sea_graph
    from cruise.data.zones import load_land, regulatory_zones

    scenario_id, hour = argv[0], float(argv[1])
    snap = load_scenarios()[scenario_id]
    cfg = load_config()
    zones = regulatory_zones(Path("seed"), load_land(), tuple(cfg["sea_graph"]["bbox"]))
    legs = published_legs(load_sea_graph(), load_itinerary(), zones)
    fig = hs_map(snap, hour, legs, zones)
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"hs_{scenario_id}_h{hour:g}.html"
    fig.write_html(out, include_plotlyjs=True)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
