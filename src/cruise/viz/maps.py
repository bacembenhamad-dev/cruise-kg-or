"""Significant wave height map (Plotly Scattergeo, no tiles, works offline)."""

import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from cruise.config import load_config
from cruise.data.fleet import PortCall
from cruise.data.sea_graph import SeaGraph, route_geometry
from cruise.data.zones import NOGO_ZONE, Zone
from cruise.weather.snapshot import WeatherSnapshot, index_at, load_scenarios

HS_RANGE_M = (0.0, 7.0)
NOGO_FILL = "rgba(214,39,40,0.25)"
NOGO_LINE = "rgb(214,39,40)"
OUT_DIR = Path("outputs")
CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0)"
OCEAN = "rgb(225, 238, 248)"
LAND = "rgb(235, 235, 225)"
SERIES_COLOURS = ("black", "darkorange", "royalblue", "seagreen")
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


def _land_trace(land: BaseGeometry) -> go.Scattergeo:
    """Land as one filled trace "Terre": exterior rings joined with None."""
    lon: list[float | None] = []
    lat: list[float | None] = []
    for ring in _rings(land):
        lon += [*ring[:, 0], None]
        lat += [*ring[:, 1], None]
    return go.Scattergeo(
        lon=lon,
        lat=lat,
        mode="lines",
        fill="toself",
        name="Terre",
        fillcolor=LAND,
        line={"width": 0.5, "color": "grey"},
        hoverinfo="skip",
    )


def _offline_geos(fig: go.Figure) -> None:
    """Frame the sea_graph bbox with every built-in layer off: the sea is the background."""
    lon_min, lat_min, lon_max, lat_max = load_config()["sea_graph"]["bbox"]
    fig.update_geos(
        projection_type="mercator",
        lonaxis_range=[lon_min, lon_max],
        lataxis_range=[lat_min, lat_max],
        showland=False,
        showocean=False,
        showcoastlines=False,
        showcountries=False,
        showlakes=False,
        showrivers=False,
        bgcolor=OCEAN,
    )


def hs_map(
    snap: WeatherSnapshot,
    hour_from_t0: float,
    legs: list[LineString],
    zones: dict[str, Zone] | None = None,
    routes: list[LineString] | None = None,
    land: BaseGeometry | None = None,
) -> go.Figure:
    """Wave-height map at `hour_from_t0`: Hs markers, the legs, M1 routes, optional zones.

    With `land`, the land is drawn from that geometry (trace "Terre", first) and Plotly's
    built-in layers are off, so the map works offline. Trace order: "Hs (m)", then
    "Leg 1".."Leg n", then the dashed "M1 leg 1".."M1 leg k" of `routes` (when given), then
    one trace per zone id. The subtitle says whether the fields are a dated replay or
    synthetic; replays carry the Open-Meteo credit as a note at the bottom.

    Raises:
        SnapshotError: if the hour is outside the snapshot window.
    """
    hs = np.asarray(snap.fields["wave_height"][index_at(snap, hour_from_t0)], dtype=float)
    ok = np.isfinite(hs)
    fig = go.Figure()
    if land is not None:
        fig.add_trace(_land_trace(land))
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
                "colorbar": {"title": "Hs (m)", "x": -0.02, "xanchor": "right"},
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
    if land is not None:
        _offline_geos(fig)
    else:
        lon_min, lat_min, lon_max, lat_max = load_config()["sea_graph"]["bbox"]
        fig.update_geos(
            projection_type="mercator",
            lonaxis_range=[lon_min, lon_max],
            lataxis_range=[lat_min, lat_max],
            showland=True,
            landcolor=LAND,
            showocean=True,
            oceancolor=OCEAN,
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


def _zone_trace(zone: Zone) -> go.Scattergeo:
    """A no-go zone as one filled red trace "Zone interdite : <id>"."""
    lon: list[float | None] = []
    lat: list[float | None] = []
    for ring in _rings(zone.geometry):
        lon += [*ring[:, 0], None]
        lat += [*ring[:, 1], None]
    return go.Scattergeo(
        lon=lon,
        lat=lat,
        mode="lines",
        fill="toself",
        name=f"Zone interdite : {zone.id}",
        fillcolor=NOGO_FILL,
        line={"width": 1.5, "color": NOGO_LINE},
        hovertext=zone.name,
        hoverinfo="text",
    )


def routes_map(
    series: dict[str, list[LineString]],
    ports: pd.DataFrame,
    land: BaseGeometry,
    *,
    title: str | None = None,
    zones: Sequence[Zone] = (),
) -> go.Figure:
    """Routes over the seed land: "Terre", one filled trace per zone of `zones`, one line trace
    per series, then the "Ports" markers.

    Each series is a list of (lon, lat) legs joined with None in one trace; colours cycle
    through SERIES_COLOURS. `ports` has the columns id, name, lat, lon (`load_ports()`).
    `title`, when given, is the figure title.
    """
    fig = go.Figure(_land_trace(land))
    for zone in zones:
        fig.add_trace(_zone_trace(zone))
    for n, (name, lines) in enumerate(series.items()):
        lon: list[float | None] = []
        lat: list[float | None] = []
        for line in lines:
            x, y = line.xy
            lon += [*x, None]
            lat += [*y, None]
        fig.add_trace(
            go.Scattergeo(
                lon=lon,
                lat=lat,
                mode="lines",
                name=name,
                line={"width": 3, "color": SERIES_COLOURS[n % len(SERIES_COLOURS)]},
            )
        )
    fig.add_trace(
        go.Scattergeo(
            lon=ports["lon"],
            lat=ports["lat"],
            mode="markers+text",
            name="Ports",
            text=ports["id"],
            textposition="top center",
            hovertext=ports["name"],
            hoverinfo="text",
            marker={"size": 7, "color": "crimson"},
        )
    )
    _offline_geos(fig)
    fig.update_layout(margin={"l": 10, "r": 10, "t": 30 if title is None else 60, "b": 10})
    if title is not None:
        fig.update_layout(title={"text": title})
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
