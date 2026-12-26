"""A0 poster as one offline HTML file: title and illustration, side cards, models, results.

Numbers come from `poster_numbers` (experiment CSVs) and the seed loaders; wording from
`text.py`; layout from `poster.css`; drawings from `art/`. The figures are the experiments'
Plotly JSON, recoloured for the poster.
"""

import base64
import re
from html import escape
from pathlib import Path
from typing import NamedTuple

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio
from plotly.offline import get_plotlyjs

from cruise.app.texts import LEADS, LIMITS, SCENARIO_LABELS
from cruise.data.fleet import load_itinerary, load_ports, load_ship
from cruise.data.seed_files import SEED_DIR, Param, load_parameters
from cruise.poster import text
from cruise.poster.numbers import (
    DASH,
    EUA_HIGH,
    EUA_LOW,
    PosterInputError,
    fr_num,
    poster_numbers,
)

HERE = Path(__file__).parent
PX_PER_MM = 96 / 25.4
FIG_FONT_PX = 22
FIG_FONT = 'Bahnschrift, "Segoe UI", "Helvetica Neue", Arial, sans-serif'

# Poster palette (same values as poster.css)
RED, BRICK, OCHRE = "#7a1713", "#a5261e", "#d9803a"
INK, GREY, LAND, SEA, GRID = "#2a1714", "#8c7b70", "#e3d5c7", "#fbf8f5", "#e3d8cf"
COST_SCALE = ["#fbeee4", "#efc9ae", "#d99470", "#b4533b", "#7a1713"]


class FigureSlot(NamedTuple):
    """Fixed size of a figure on the poster and whether it is a map."""

    width_mm: float
    height_mm: float
    geo: bool = False


FIGURES: dict[str, FigureSlot] = {
    "e3_routes": FigureSlot(182, 112, geo=True),
    "e1_pareto_calm": FigureSlot(200, 92),
    "e2_bracket_calm": FigureSlot(182, 112),
    "e5_routes_zones": FigureSlot(182, 112, geo=True),
    "e2_lp2d": FigureSlot(200, 90),
}

# Model boxes per column, in reading order.
# "<box>:fig" prints that model box's figure in its own continuation box.
MODEL_COLUMNS: tuple[tuple[str, ...], ...] = (("m1", "m2"), ("m2:fig", "eps"), ("dag", "m3"))
RESULT_FIGURES = ("e2_bracket_calm", "e3_routes", "e5_routes_zones")

# Restyling by trace name. The base route is wide and the compared one narrow on top of it, so
# both show where they coincide.
_BASE_ROUTE = {"line": {"color": INK, "width": 9}}
_OTHER_ROUTE = {"line": {"color": OCHRE, "width": 4}}
TRACE_STYLE: dict[str, dict] = {
    "Terre": {"fillcolor": LAND, "line": {"color": GREY, "width": 1}},
    "Publié": _BASE_ROUTE,
    "Contexte complet": _BASE_ROUTE,
    "Option choisie": _OTHER_ROUTE,
    "Sans zones": _OTHER_ROUTE,
    "Zone interdite : IT_MPA": {
        "fillcolor": "rgba(165,38,30,0.35)",
        "line": {"color": BRICK, "width": 2},
    },
    "Ports": {"marker": {"color": RED, "size": 15, "line": {"color": "#fff", "width": 2}}},
    "Front de Pareto": {"line": {"color": RED, "width": 5}, "marker": {"size": 12}},
    "PL tangentes": {"line": {"color": RED, "width": 5}, "marker": {"size": 13}},
    "DAG": {"line": {"color": OCHRE, "width": 5}, "marker": {"size": 13, "symbol": "square"}},
    "Région admissible": {"line": {"color": RED, "width": 4}, "fillcolor": "rgba(122,23,19,0.08)"},
    "Sommets": {"marker": {"color": RED, "size": 15}},
    "Optimum M2": {"marker": {"color": "#fff", "size": 34, "line": {"color": INK, "width": 3}}},
}
# Port labels on the free side of the routes.
PORT_LABEL_SIDE = {
    "MRS": "top center",
    "BCN": "middle left",
    "LGO": "bottom center",
    "PMO": "bottom center",
    "NAP": "middle right",
    "LIV": "top right",
}


def _px(mm: float) -> int:
    return round(mm * PX_PER_MM)


def _short(v: float, min_decimals: int = 0) -> str:
    """French number with as many decimals as the value needs (up to 6, at least `min_decimals`)."""
    decimals = len(f"{v:.6f}".rstrip("0").split(".")[1])
    return fr_num(v, max(decimals, min_decimals))


def _missing(path: Path) -> PosterInputError:
    return PosterInputError(f"fichier manquant : {path} — lancez make experiments")


def _array(v: object) -> np.ndarray:
    """Trace data as floats, also when the JSON holds Plotly's typed-array form (bdata)."""
    if isinstance(v, dict) and "bdata" in v:
        return np.frombuffer(base64.b64decode(v["bdata"]), dtype=v["dtype"]).astype(float)
    return np.asarray([] if v is None else v, dtype=float)


def _fr_label(label: str) -> str:
    """'3180.4 €/h' -> '3 180,4 €/h': French digits in a point label, the rest unchanged."""
    m = re.match(r"(-?\d+)(?:\.(\d+))?(.*)", label, flags=re.DOTALL)
    if not m:
        return label
    return fr_num(float(f"{m[1]}.{m[2] or 0}"), len(m[2] or "")) + m[3]


def _spread_labels(fig: go.Figure) -> None:
    """Alternate point labels below-right / above-left of a rising curve and pad the axes.

    At 26 px the labels of neighbouring points overlap; on a convex rising front (the Pareto
    figure) the two sides of the curve are free, so alternate sides keep them apart.
    """
    for tr in fig.data:
        if tr.type != "scatter" or "text" not in (tr.mode or "") or tr.text is None:
            continue
        labels = [str(t) for t in tr.text]
        tr.text = [_fr_label(t).removesuffix(" €/h") for t in labels]  # unit in the caption
        tr.textposition = ["bottom right" if i % 2 == 0 else "top left" for i in range(len(labels))]
        x, y = _array(tr.x), _array(tr.y)
        if x.size > 1 and y.size == x.size:
            dx, dy = np.ptp(x) or 1.0, np.ptp(y) or 1.0
            fig.update_xaxes(range=[x.min() - 0.25 * dx, x.max() + 0.3 * dx])
            fig.update_yaxes(range=[y.min() - 0.12 * dy, y.max() + 0.06 * dy])


def _label_gaps(fig: go.Figure) -> None:
    """Print each value of the E2 bracket: the DAG gaps are too small to read on the axis."""
    for name, side in (("PL tangentes", "bottom right"), ("DAG", "top center")):
        for tr in fig.select_traces({"name": name}):
            y = _array(tr.y)
            tr.text = [f"{'+' if v > 0 else ''}{fr_num(v, 0 if abs(v) >= 1 else 1)}" for v in y]
            tr.update(mode="lines+markers+text", textposition=side, cliponaxis=False)
            if y.size and y.min() < 0:
                fig.update_yaxes(range=[1.16 * y.min(), -0.1 * y.min()])


def _recolour(fig: go.Figure) -> None:
    """Apply the poster palette to the known traces and the axes; other traces are unchanged."""
    for tr in fig.data:
        tr.update(TRACE_STYLE.get(tr.name or "", {}))
        if tr.type == "contour":
            tr.update(colorscale=COST_SCALE, opacity=1, line={"color": "#fff", "width": 1.5})
        if tr.type == "scattergeo" and tr.name == "Ports" and tr.text is not None:
            tr.textposition = [PORT_LABEL_SIDE.get(t, "top center") for t in tr.text]
            tr.textfont = {"color": INK, "size": FIG_FONT_PX + 2}
    axis = {"gridcolor": GRID, "linecolor": GREY, "zerolinecolor": GREY}
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig.update_layout(font_color=INK)


def _fr_categories(fig: go.Figure) -> None:
    """'Δ = 7.5 min' -> 'Δ = 7,5 min' in categorical x values and the axis category order."""

    def fr(values: object) -> list[str] | None:
        if isinstance(values, tuple | list) and values and isinstance(values[0], str):
            return [re.sub(r"(\d)\.(\d)", r"\1,\2", v) for v in values]
        return None

    for tr in fig.data:
        if (x := fr(tr.x)) is not None:
            tr.x = x
    if (order := fr(fig.layout.xaxis.categoryarray)) is not None:
        fig.layout.xaxis.categoryarray = order


def figure_div(exp_dir: Path, key: str) -> str:
    """One experiment figure restyled for its poster slot, as a static Plotly div.

    Raises:
        PosterInputError: if `exp_dir/<key>.json` does not exist.
    """
    path = Path(exp_dir) / f"{key}.json"
    if not path.exists():
        raise _missing(path)
    slot = FIGURES[key]
    fig = pio.read_json(path)
    fig.update_layout(
        font={"size": FIG_FONT_PX, "family": FIG_FONT},
        width=_px(slot.width_mm),
        height=_px(slot.height_mm),
        title={"text": ""},  # the poster prints the caption above the figure
        separators=", ",
    )
    _recolour(fig)
    if slot.geo:
        fig.update_geos(bgcolor=SEA)
        fig.update_traces(showlegend=False, selector={"name": "Terre"})
        fig.update_layout(
            margin={"l": 0, "r": 0, "t": 0, "b": 0},
            legend={
                "x": 0.01,
                "y": 0.01,
                "xanchor": "left",
                "yanchor": "bottom",
                "bgcolor": "rgba(255,255,255,0.85)",
            },
        )
    else:
        fig.update_layout(
            margin={"l": 10, "r": 10, "t": 10, "b": 10},
            legend={"orientation": "h", "x": 0, "y": 1.02, "xanchor": "left", "yanchor": "bottom"},
            showlegend=len(fig.data) > 1,  # one series: the caption names it
        )
        fig.update_xaxes(separatethousands=True)
        fig.update_yaxes(separatethousands=True)
        # the colour bar gives the levels; inline labels are cut by the feasible-region edge
        fig.update_traces(contours_showlabels=False, selector={"type": "contour"})
        _fr_categories(fig)
        _spread_labels(fig)
        _label_gaps(fig)
    return fig.to_html(
        full_html=False,
        include_plotlyjs=False,
        config={"staticPlot": True},
        div_id=f"fig-{key}",
    )


def _count(value: str) -> int | None:
    """A whole count printed by `fr_num` (« 1 234 »), or None for « — » or anything else."""
    digits = value.replace("\u202f", "")
    return int(digits) if digits.isdigit() else None


def _values(nums: dict[str, str]) -> dict[str, str]:
    """Poster numbers as HTML spans, plus the derived strings the templates use."""
    vals = {k: f'<span class="n">{escape(v)}</span>' for k, v in nums.items()}
    vals["e3_measure"] = f"«\u00a0{escape(nums['e3_measure'])}\u00a0»"
    for key, unit in (("e3_hs_max", "m"), ("e3_delay_max", "h"), ("e3_exposure", "h")):
        v = nums[key]
        vals[f"{key}_u"] = f'<span class="n">{escape(v if v == DASH else f"{v} {unit}")}</span>'
    v, net = (_count(nums[k]) for k in ("e5_violations", "e5_net_alerts"))
    if v is None or net is None or net < v:  # missing, or the crossings are not all in net
        zones = text.E5_ZONES_DASH
    else:
        zones = text.E5_ZONES_SAME if v == net else text.E5_ZONES_MORE
    vals["e5_zones"] = zones.format(v=vals["e5_violations"], net=vals["e5_net_alerts"])
    vals["e3_exposure_rank"] = text.E3_MOST_EXPOSED if nums["e3_most_exposed"] == "oui" else ""
    still = escape(nums["e4_half_legs_still"])
    vals["e4_blocked"] = text.E4_BLOCKED.format(legs=still) if still else ""
    shore = text.E6_SHORE_SAME if nums["e6_w_change"] == DASH else text.E6_SHORE_CHANGE
    vals["e6_shore"] = shore.format(
        w_same=vals["e6_w_same"],
        w_change=vals["e6_w_change"],
        measure=f"«\u00a0{escape(nums['e6_w_measure'])}\u00a0»",
    )
    vals["eua_low"] = fr_num(EUA_LOW, 0)
    vals["eua_high"] = fr_num(EUA_HIGH, 0)
    n_vertices = nums["e2_lp2d_vertices"]
    if n_vertices == "3":
        vals["shape"] = text.SHAPE_TRIANGLE
    elif n_vertices.isdigit():
        vals["shape"] = text.SHAPE_POLYGON.format(n=n_vertices)
    else:
        vals["shape"] = text.SHAPE_UNKNOWN
    vals["vertex"] = text.VERTEX_YES if nums["e2_lp2d_opt_vertex"] == "oui" else ""
    return vals


def _param(params: dict[str, Param], name: str, label: str, sep: str) -> str:
    p = params[name]
    unit = text.UNITS.get(p.unit, p.unit)
    value = _short(p.value) + (f" {unit}" if unit else "")
    tag = text.STATUS_TAGS.get(p.status, "")
    span = f'<span class="tag {tag.strip("[]")}">{tag}</span>'
    return f'{label}{sep}<span class="n">{value}</span> {span}'


def _figure(exp_dir: Path, key: str, vals: dict[str, str]) -> str:
    caption = text.CAPTIONS[key].format_map(vals)
    return f"<figure><figcaption>{caption}</figcaption>{figure_div(exp_dir, key)}</figure>"


def _art(name: str) -> str:
    """Inline SVG drawing of the poster."""
    return (HERE / "art" / f"{name}.svg").read_text(encoding="utf-8")


def _header(cfg: dict) -> str:
    byline = " · ".join(
        escape(str(cfg[k])) for k in ("author", "affiliation", "date") if cfg.get(k)
    )
    if cfg.get("supervisor"):
        byline += " · " + escape(text.SUPERVISOR.format(supervisor=cfg["supervisor"]))
    return (
        '<header class="title">'
        f"<h1>{escape(cfg['title'])}</h1>"
        f'<p class="subtitle">{escape(cfg["subtitle"])}</p>'
        f'<p class="byline">{byline}</p>'
        f"<h2>{text.HEADINGS['question']}</h2>"
        f'<p class="question">{text.QUESTION}</p>'
        "</header>"
        f'<div class="hero">{_art("hero")}<p>{text.HERO_CREDIT}</p></div>'
        f'<div class="ornament">{_art("ornament")}</div>'
    )


def _decisions() -> str:
    rows = "".join(
        f"<li>{_art(f'icon_{icon}')}<div><b>{title}</b>{wording}</div></li>"
        for icon, title, wording in text.DECISIONS
    )
    return (
        f'<section class="card"><h3>{text.DECISIONS_TITLE}</h3>'
        f'<ul class="icons">{rows}</ul></section>'
    )


def _nbsp(s: str) -> str:
    """No-break spaces around French punctuation, so that no line starts with « ; » or « » »."""
    return re.sub(r" (?=[;:»])|(?<=«) ", "\u00a0", s)


def _legend() -> str:
    items = "".join(f'<li><i class="{tag}">{tag}</i>{label}</li>' for tag, label in text.LEGEND)
    return (
        f'<section class="card"><h3>{text.LEGEND_TITLE}</h3>'
        f'<ul class="swatches">{items}</ul></section>'
    )


def _footer() -> str:
    return f"<footer><p>{text.MOTTO}</p><b>{text.FOOTER_TAG}</b>{_art('compass')}</footer>"


def _data(seed_dir: Path, params: dict[str, Param], scenarios: dict, t_end: str) -> str:
    """Data section; `scenarios` is `weather.scenarios` of the config (kind: synthetic/replay)."""
    ship = load_ship(seed_dir)
    ship_line = text.SHIP.format(
        name=escape(ship.name),
        imo=ship.imo,
        loa=_short(ship.loa_m),
        gt=fr_num(ship.gt, 0),
        pax_double=fr_num(ship.pax_double, 0),
        pax_max=fr_num(ship.pax_max, 0),
    )
    names = load_ports(seed_dir).set_index("id")["name"]
    ports = " → ".join(
        escape(text.PORT_NAMES.get(c.port_id, names.get(c.port_id, c.port_id)))
        for c in load_itinerary(seed_dir)
    )
    kinds = {k: v.get("kind") for k, v in scenarios.items()}

    def labels(synthetic: bool) -> str:
        names = [
            escape(label)
            for key, label in SCENARIO_LABELS.items()
            if key in kinds and (kinds[key] == "synthetic") == synthetic
        ]
        return " ; ".join(names) or DASH

    sources = text.SOURCES.format(synthetic=labels(True), replays=labels(False))
    energy = text.ENERGY.format(
        params=" · ".join(_param(params, name, label, " = ") for name, label in text.ENERGY_PARAMS)
    )
    return (
        f'<section class="card"><h2>{text.HEADINGS["data"]}</h2>'
        f"<p>{ship_line}</p><p>{text.ITINERARY.format(ports=ports, t_end=t_end)}</p>"
        f'<figure class="kg"><figcaption>{text.KG_CAPTION}</figcaption>{_art("kg_schema")}</figure>'
        f"<p>{_nbsp(text.KG_FEEDS)}</p><p>{_nbsp(energy)}</p>"
        f'<p class="small">{_nbsp(sources)}</p></section>'
    )


def _box_head(title: str, chapter: str) -> str:
    return f'<h3><span>{title}</span><span class="chap">{chapter}</span></h3>'


def _box(
    m: text.ModelBox,
    exp_dir: Path,
    vals: dict[str, str],
    params: dict[str, Param],
    with_figure: bool = True,
) -> str:
    eqs = "".join(f'<div class="eq">{e}</div>' for e in m.equations)
    notes = "".join(f'<p class="note">{n}</p>' for n in m.notes)
    pars = ""
    if m.params:
        pars = '<p class="params">' + " · ".join(_param(params, *p) for p in m.params) + "</p>"
    fig = _figure(exp_dir, m.figure, vals) if m.figure and with_figure else ""
    return f'<div class="box">{_box_head(m.title, m.chapter)}{eqs}{notes}{pars}{fig}</div>'


def _figure_box(m: text.ModelBox, exp_dir: Path, vals: dict[str, str]) -> str:
    """A model box's figure on its own, continuing the box (other column)."""
    head = _box_head(m.figure_title or m.title, m.figure_chapter or m.chapter)
    return f'<div class="box cont">{head}{_figure(exp_dir, m.figure, vals)}</div>'


def _table(vals: dict[str, str]) -> str:
    head = "".join(f"<th>{c}</th>" for c in text.RESULTS_COLUMNS)
    rows = "".join(
        f'<tr><td class="exp">{r.exp}<span>{r.name}</span></td>'
        f"<td>{r.measured.format_map(vals)}</td>"
        f'<td class="concl">« {r.conclusion} »</td></tr>'
        for r in text.RESULTS
    )
    return (
        f'<p class="small">{text.RESULTS_INTRO}</p>'
        f'<table class="results"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'
    )


def _answer(vals: dict[str, str]) -> str:
    """The answer to the research question, one column per comparison."""
    cols = "".join(
        f'<div class="col"><h3>{title}</h3><p>{wording.format_map(vals)}</p></div>'
        for title, wording in text.ANSWER
    )
    return (
        f'<section class="answer"><h2>{text.HEADINGS["answer"]}</h2>'
        f'<div class="cols">{cols}</div></section>'
    )


def _limits() -> str:
    limits = "".join(f"<li>{escape(x)}</li>" for x in LIMITS)
    leads = "".join(f"<li>{escape(x)}</li>" for x in LEADS)
    return (
        f'<section class="limits"><h2>{text.HEADINGS["limits"]}</h2><div class="cols">'
        f'<div class="col"><h3>{text.LIMITS_TITLE}</h3><ul>{limits}</ul></div>'
        f'<div class="col"><h3>{text.LEADS_TITLE}</h3><ul>{leads}</ul></div></div></section>'
    )


def _references() -> str:
    refs = "".join(
        f"<li>{escape(r.authors)} ({r.year}) — {escape(r.note)}. "
        f'<span class="doi">doi:{escape(r.doi)}</span></li>'
        for r in text.REFERENCES
    )
    return (
        f'<section class="card"><h2>{text.HEADINGS["references"]}</h2>'
        f'<ol class="refs">{refs}</ol>'
        f'<p class="small">{text.ATTRIBUTIONS}</p></section>'
    )


def build_poster(exp_dir: Path, out_dir: Path, cfg: dict, seed_dir: Path = SEED_DIR) -> Path:
    """Write the A0 poster to `out_dir/poster.html` and return its path.

    `cfg` is the whole conf/config.yaml: its `poster:` section (title, subtitle, author,
    affiliation, date, supervisor), `experiments.storm_h_max_m` (E3/E6 storm threshold) and
    `weather.scenarios` (which scenarios are Open-Meteo replays). A bare `poster:` section is
    accepted too; the values it lacks print as « — ».

    Raises:
        PosterInputError: if an experiment CSV or one of the five figure JSON files is missing.
    """
    exp_dir, out_dir = Path(exp_dir), Path(out_dir)
    full = cfg if "poster" in cfg else {"poster": cfg}
    cfg = full["poster"]
    params = load_parameters(seed_dir)
    nums = poster_numbers(exp_dir, h_safe_m=params["h_safe_m"].value)
    for key in FIGURES:
        if not (exp_dir / f"{key}.json").exists():
            raise _missing(exp_dir / f"{key}.json")
    vals = _values(nums)
    storm = full.get("experiments", {}).get("storm_h_max_m")
    vals["storm_h_max"] = text.STORM_H_MAX.format(
        value=DASH if storm is None else f"{_short(float(storm), min_decimals=1)} m"
    )
    vals["h_safe"] = _param(params, "h_safe_m", "H<sup>safe</sup>", "\u00a0=\u00a0")
    vals["e3_safe_status"] = text.SAFE_STATUS.get(nums["e3_published_at_h_safe"], DASH)
    scenarios = full.get("weather", {}).get("scenarios", {})
    boxes = {m.key: m for m in text.MODELS}
    placed = {b for col in MODEL_COLUMNS for b in col}

    def model(block: str) -> str:
        key, _, part = block.partition(":")
        if part:
            return _figure_box(boxes[key], exp_dir, vals)
        return _box(boxes[key], exp_dir, vals, params, f"{key}:fig" not in placed)

    def columns(cols: list[str]) -> str:
        inner = "".join(f'<div class="col">{c}</div>' for c in cols)
        return f'<div class="cols">{inner}</div>'

    models = columns(["".join(model(b) for b in col) for col in MODEL_COLUMNS])
    figures = columns([_figure(exp_dir, key, vals) for key in RESULT_FIGURES])
    data = _data(seed_dir, params, scenarios, vals["e1_t_end"])
    body = (
        f"{_header(cfg)}"
        f'<div class="side">{_decisions()}{data}</div>'
        f'<main><section class="models"><h2>{text.HEADINGS["models"]}</h2>{models}</section>'
        f'<section class="results"><h2>{text.HEADINGS["results"]}</h2>'
        f"{figures}{_table(vals)}</section>"
        f"{_answer(vals)}{_limits()}</main>"
        f'<div class="side end">{_legend()}{_references()}</div>'
        f"{_footer()}"
    )
    css = (HERE / "poster.css").read_text(encoding="utf-8")
    page = (
        '<!DOCTYPE html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(cfg['title'])}</title>\n<style>\n{css}</style>\n"
        f'<script type="text/javascript">{get_plotlyjs()}</script>\n</head>\n<body>\n'
        f'<div class="poster">{body}</div>\n'
        "</body>\n</html>\n"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "poster.html"
    path.write_text(page, encoding="utf-8")
    return path
