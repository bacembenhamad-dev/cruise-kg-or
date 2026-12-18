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


def test_speeds_figure_groups_published_and_m2(calm_plan):
    from cruise.experiments.e1 import legs_table
    from cruise.viz.figures import speeds_figure

    df = legs_table({"calm": calm_plan})
    fig = speeds_figure(df[df["Scénario"] == "calm"], "calm")
    assert [t.name for t in fig.data] == ["Publié", "M2"]
    assert fig.layout.yaxis.title.text == "Vitesse (kn)" and len(fig.data[0].x) == 6


def test_pareto_figure_labels_the_dual_slope(calm_ctx, calm_plan):
    from cruise.experiments.e1 import pareto_calm_table
    from cruise.viz.figures import pareto_figure

    table = pareto_calm_table(calm_ctx, calm_plan, points=3)
    fig = pareto_figure(table)
    assert fig.layout.xaxis.title.text == "Heures à terre" and len(fig.data[0].x) == 3
    assert len(fig.data[0].text) == 3 and "€/h" in fig.data[0].text[0]
