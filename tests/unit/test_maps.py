import numpy as np
import pytest

from cruise.data.fleet import load_ports
from cruise.viz.maps import hs_map, routes_map
from cruise.weather.snapshot import SnapshotError, index_at


@pytest.mark.unit
def test_map_traces(scen, legs):
    fig = hs_map(scen["mistral_2025_03"], 6, legs)
    names = [t.name for t in fig.data]
    assert names[0] == "Hs (m)" and sum(n.startswith("Leg ") for n in names) == 6
    assert names[1:] == [f"Leg {n}" for n in range(1, 7)]


@pytest.mark.unit
def test_map_outside_window_raises(scen, legs):
    with pytest.raises(SnapshotError):
        hs_map(scen["calm"], 10_000, legs)


@pytest.mark.unit
def test_map_marker_values_and_nan_dropped(scen, legs):
    snap = scen["mistral_2025_03"]
    hs = snap.fields["wave_height"][index_at(snap, 6)]
    fig = hs_map(snap, 6, legs)
    marker = fig.data[0]
    assert len(marker.marker.color) == int(np.isfinite(hs).sum())
    assert np.all(np.isfinite(marker.marker.color))
    assert (marker.marker.cmin, marker.marker.cmax) == (0, 7)
    assert fig.layout.geo.projection.type == "mercator"


@pytest.mark.unit
def test_map_zones_are_optional_extra_traces(scen, legs, zones):
    snap = scen["mistral_2025_03"]
    fig = hs_map(snap, 6, legs, zones)
    assert [t.name for t in fig.data][7:] == list(zones)
    assert len(hs_map(snap, 6, legs).data) == 7


CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0) — vagues Météo-France MFWAM, vent ECMWF IFS"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("sid", "day"), [("mistral_2025_03", "29/03/2025"), ("jul_2025", "20/07/2025")]
)
def test_replay_map_is_labelled_a_replay_and_credits_open_meteo(scen, legs, sid, day):
    fig = hs_map(scen[sid], 6, legs)
    assert fig.layout.title.subtitle.text == (
        f"Rejeu des champs du {day} (UTC) — pas la météo observée de la croisière"
    )
    assert [a.text for a in fig.layout.annotations] == [CREDIT]
    note = fig.layout.annotations[0]
    assert (note.xref, note.yref, note.y) == ("paper", "paper", 0)


@pytest.mark.unit
def test_calm_map_is_labelled_synthetic_without_credit(scen, legs):
    fig = hs_map(scen["calm"], 6, legs)
    assert fig.layout.title.subtitle.text == "Scénario synthétique"
    assert not fig.layout.annotations


@pytest.mark.unit
def test_hs_map_draws_m1_routes_after_the_legs(scen, legs):
    fig = hs_map(scen["calm"], 0, legs, routes=legs[:2])
    assert [t.name for t in fig.data] == [
        "Hs (m)",
        *[f"Leg {k}" for k in range(1, 7)],
        "M1 leg 1",
        "M1 leg 2",
    ]
    assert fig.data[-1].line.dash == "dash"


@pytest.mark.unit
def test_land_is_drawn_from_the_seed_polygon(scen, legs, land):
    fig = hs_map(scen["calm"], 9, legs, land=land)
    assert fig.data[0].name == "Terre" and fig.data[0].fill == "toself"
    assert None in list(fig.data[0].lon)
    geo = fig.layout.geo
    assert not any(
        [
            geo.showland,
            geo.showocean,
            geo.showcoastlines,
            geo.showcountries,
            geo.showlakes,
            geo.showrivers,
        ]
    )
    assert geo.bgcolor == "rgb(225, 238, 248)"


@pytest.mark.unit
def test_without_land_the_cli_map_keeps_its_layers(scen, legs):
    fig = hs_map(scen["calm"], 9, legs)
    assert fig.data[0].name == "Hs (m)" and fig.layout.geo.showland is True


@pytest.mark.unit
def test_colourbar_sits_left_of_the_map(scen, legs):
    assert hs_map(scen["calm"], 9, legs).data[0].marker.colorbar.x < 0


@pytest.mark.unit
def test_routes_map_one_trace_per_series(legs, land):
    ports = load_ports()
    fig = routes_map({"Publié": legs, "Optimisé": legs}, ports, land)
    assert [t.name for t in fig.data] == ["Terre", "Publié", "Optimisé", "Ports"]
    assert list(fig.data[-1].text) == ports["id"].tolist()
    assert fig.layout.geo.showland is False


@pytest.mark.unit
def test_routes_map_title_and_zones(legs, land, zones):
    zone = zones["IT_MPA"]
    fig = routes_map({"Publié": legs}, load_ports(), land, title="T", zones=[zone])
    assert fig.layout.title.text == "T"
    assert [t.name for t in fig.data] == ["Terre", "Zone interdite : IT_MPA", "Publié", "Ports"]
    assert fig.data[1].fill == "toself" and fig.data[1].fillcolor == "rgba(214,39,40,0.25)"
    assert fig.data[1].line.color == "rgb(214,39,40)"
    assert routes_map({"Publié": legs}, load_ports(), land).layout.title.text is None
