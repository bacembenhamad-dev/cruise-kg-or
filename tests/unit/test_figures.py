import pytest

from cruise.experiments.e0 import distance_tables
from cruise.experiments.e2 import bracket_tables
from cruise.viz.figures import bracket_figure, distance_ratio_figure

pytestmark = pytest.mark.unit


def test_distance_ratio_figure_has_band_and_two_series(calm_ctx, calm_plan):
    t = distance_tables(calm_ctx, calm_plan)
    fig = distance_ratio_figure(t["all_pairs"], t["legs"])
    assert len(fig.data) == 2 and fig.layout.yaxis.title.text == "Graphe / Pub. 151"
    assert any(s.y0 == 0.92 and s.y1 == 1.08 for s in fig.layout.shapes)


def test_bracket_figure_traces(calm_plan):
    df = bracket_tables({"calm": calm_plan}, tangents=[3, 9], steps_min=[30, 15])
    fig = bracket_figure(df[df["Scénario"] == "calm"], "calm")
    assert [t.name for t in fig.data] == ["PL tangentes", "DAG"]
