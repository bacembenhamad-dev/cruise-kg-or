from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import pytest
from plotly.offline import get_plotlyjs

from cruise.data.seed_files import SEED_DIR, load_parameters
from cruise.poster import PosterInputError, build_poster, fr_num, poster_numbers
from cruise.poster.__main__ import main
from cruise.poster.build import FIGURES, TRACE_STYLE, figure_div

pytestmark = pytest.mark.unit

CFG = {
    "title": "Titre du poster de test",
    "subtitle": "Sous-titre de test",
    "author": "Bacem Ben Hamad",
    "affiliation": "ESSAI",
    "date": "Décembre 2026",
    "supervisor": "",
}
HEADINGS = [
    "Question de recherche",
    "Données et graphe de connaissances",
    "Modèles",
    "Résultats",
    "Réponse à la question",
    "Limites et pistes",
    "Références et sources",
]
NAN = float("nan")
SCENARIOS = {
    "calm": {"kind": "synthetic"},
    "jul_2025": {"kind": "replay"},
    "mistral_2025_03": {"kind": "replay"},
}


def _full_cfg(storm_h_max_m: float) -> dict:
    """Whole-config shape, as `python -m cruise.poster` passes it."""
    return {
        "poster": CFG,
        "experiments": {"storm_h_max_m": storm_h_max_m},
        "weather": {"scenarios": SCENARIOS},
    }


def _tables(drop_mistral: bool = False) -> dict[str, pd.DataFrame]:
    """Minimal experiment CSVs; the values differ from the real batch on purpose."""
    totals = pd.DataFrame(
        {
            "Scénario": ["calm", "calm", "jul_2025", "mistral_2025_03", "mistral_2025_03"],
            "Plan": ["Publié", "M2", "M2", "Publié", "M2"],
            "Carburant (t)": [200.0, 195.0, 190.0, 210.0, 205.0],
            "Écart total (%)": [NAN, -1.2345, -0.5, NAN, -0.25],
            "Statut": ["ok", "ok", "ok", "ok", "ok"],
        }
    )
    if drop_mistral:
        totals = totals.iloc[:4]
    return {
        "e0_legs": pd.DataFrame(
            {"Paire": ["A → B", "B → C", "C → A"], "Dans ±8 %": [1, 1, 0]}
        ).astype({"Dans ±8 %": bool}),
        "e1_totals": totals,
        "e1_arrival_calm": pd.DataFrame(
            {"Arrivée finale (h)": [99.96, 90.0, 95.0], "Écart total (%)": [-1.2345, -2.5, -0.75]}
        ),
        "e1_published_safety": pd.DataFrame(
            {
                "Scénario": ["calm", "calm"],
                "Hs max (m)": [1.5, 3.456],
                "Dans les limites": [True, False],
            }
        ),
        "e2_bracket": pd.DataFrame(
            {"Méthode": ["PL", "OPT", "DAG"], "Encadrement vérifié": [True] * 3}
        ),
        "e2_lp2d": pd.DataFrame(
            {
                "Point": ["Sommet 1", "Sommet 2", "Sommet 3", "Optimum M2", "Minimum de la grille"],
                "t entrant (h)": [1.0, 2.0, 1.0, 1.0, 1.0],
                "t sortant (h)": [1.0, 1.0, 2.0, 2.0, 2.0],
                "Coût total (€)": [30.0, 20.0, 10.0, 10.0, 10.0],
            }
        ),
        "e3_choice": pd.DataFrame(
            {
                "Mesure choisie": ["Sauter X"],
                "Hs max (m)": [2.5],
                "Exposition (h)": [7.26],
                "Retard max (h)": [1.75],
            }
        ),
        "e3_options": pd.DataFrame(
            {"Option": ["Conserver", "Sauter X"], "Exposition (h)": [NAN, 7.26]}
        ),
        "e4_totals_calm": pd.DataFrame(
            {"EUA (€/t)": [0.0, 75.0, 150.0], "Coût total (€)": [1000.4, 1500.0, 123456.7]}
        ),
        "e4_speeds_calm": pd.DataFrame(
            {
                "EUA (€/t)": [0.0] * 4 + [150.0] * 4,
                "Leg": ["A → B", "B → C", "C → D", "D → E"] * 2,
                "φ ETS": [1.0, 0.5, 0.5, 0.5] * 2,
                "Vitesse (kn)": [14.0, 13.0, 14.0, 15.0, 13.5, 13.2, 14.0, 15.1],
            }
        ),
        "e5_summary": pd.DataFrame(
            {
                "Ablation": ["Filtre portuaire", "φ ETS uniforme", "Zones"],
                "Violations": [1, 0, 7],
                "Erreur de coût (€)": [NAN, 4321.6, -5.0],
                "Alertes manquées": [1, 0, 11],
                "Alertes manquées nettes": [1, 0, 9],
                "Détail": ["substituts incompatibles : A → Z", "regret : 12.5 €", "legs : 3"],
            }
        ),
        "e3_h_max_sweep": pd.DataFrame(
            {
                "Hs max autorisée (m)": [5.0, 4.5, 3.0],
                "Statut": ["faisable", "faisable", "aucune route M1 : passe 1"],
            }
        ),
        "e5_ports": pd.DataFrame(
            {"Port fermé": ["A", "B", "C", "D"], "Choix incompatible": [True, False, True, False]}
        ),
        "e6_sensitivity": pd.DataFrame(
            {"Perturbation": ["a", "b", "c"], "τ de Kendall": [1.0, 0.8571, 0.9]}
        ),
        "e6_shore_value": pd.DataFrame(
            {
                "Valeur d'une heure à terre (€/h)": [0.0, 1000.0, 2000.0, 3000.0],
                "Option choisie (M3)": ["Sauter X", "Sauter X", "Retarder Y", "Retarder Z"],
            }
        ),
    }


def _write_inputs(d: Path, skip: tuple[str, ...] = (), drop_mistral: bool = False) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    for stem, df in _tables(drop_mistral).items():
        if f"{stem}.csv" not in skip:
            df.to_csv(d / f"{stem}.csv", index=False)
    for key in FIGURES:
        if f"{key}.json" not in skip:
            go.Figure(go.Scatter(x=[0, 1], y=[0, 1], name=key)).write_json(d / f"{key}.json")
    return d


def test_fr_num_formats():
    assert fr_num(-0.9152, 2) == "\u22120,92"
    assert fr_num(607529.43, 0) == "607\u202f529"
    assert fr_num(3.96, 2) == "3,96"
    assert fr_num(-0.001, 2) == "0,00"
    assert fr_num(NAN, 2) == "—"


def test_poster_numbers_from_csv(tmp_path):
    n = poster_numbers(_write_inputs(tmp_path))
    assert n["e0_legs_ok"] == "2 / 3"
    assert n["e1_gain_calm"] == "\u22121,23 %"
    assert n["e1_gain_jul_2025"] == "\u22120,50 %"
    assert n["e1_gain_mistral_2025_03"] == "\u22120,25 %"
    assert n["e1_fuel_calm"] == "\u22122,50 %" and n["e1_t_end"] == "100,0 h"
    assert (n["e1_arrival_small"], n["e1_arrival_large"]) == ("\u22120,75 %", "\u22122,50 %")
    assert (n["e3_exposure"], n["e3_most_exposed"]) == ("7,3", "oui")
    assert n["e4_half_legs_still"] == "C → D"
    assert (n["e6_w_same"], n["e6_w_change"]) == ("1\u202f000 €", "2\u202f000 €")
    assert n["e6_w_measure"] == "Retarder Y"
    assert n["e1_pub_hs_max"] == "3,46 m" and n["e1_pub_in_limits"] == "1 / 2"
    assert n["e2_bracket_ok"] == "vérifié" and n["e2_rows"] == "3"
    assert (n["e3_measure"], n["e3_hs_max"], n["e3_delay_max"]) == ("Sauter X", "2,50", "1,75")
    assert n["e4_total_eua_0"] == "1\u202f000 €" and n["e4_total_eua_150"] == "123\u202f457 €"
    assert n["e4_half_legs_faster"] == "2 / 3"  # B → C and D → E speed up, C → D does not
    assert (n["e5_violations"], n["e5_net_alerts"]) == ("7", "9")
    assert n["e5_ets_error"] == "4\u202f322 €"
    assert n["e5_ets_regret"] == "12,50 €"
    assert n["e5_incompatible"] == "2 / 4"
    assert n["e3_published_at_h_safe"] == "—"  # no H_safe given
    assert n["e6_tau_min"] == "0,86" and n["e6_rows"] == "3"
    assert n["e2_lp2d_vertices"] == "3" and n["e2_lp2d_opt_vertex"] == "oui"


def test_poster_numbers_missing_row_is_dash(tmp_path):
    exp = _write_inputs(tmp_path, drop_mistral=True)
    zones = pd.DataFrame({"Ablation": ["Zones"], "Violations": [NAN]})
    zones.to_csv(exp / "e5_summary.csv", index=False)
    n = poster_numbers(exp)
    assert n["e1_gain_mistral_2025_03"] == "—"
    assert n["e1_gain_calm"] == "\u22121,23 %"
    assert n["e5_violations"] == "—"  # empty cell
    assert n["e5_net_alerts"] == "—"  # column absent (P10-era table)
    assert n["e5_ets_error"] == "—"  # row absent
    assert n["e5_ets_regret"] == "—"


@pytest.mark.parametrize(
    ("detail", "expected"),
    [
        ("regret : 10.74 €", "10,74 €"),
        ("regret : -3 €", "\u22123,00 €"),
        ("regret : 1\u202f234,5 €", "1\u202f234,50 €"),
        ("autre chose", "—"),
        (NAN, "—"),
    ],
)
def test_poster_numbers_ets_regret_parsed_from_detail(tmp_path, detail, expected):
    exp = _write_inputs(tmp_path)
    summary = pd.DataFrame(
        {"Ablation": ["φ ETS uniforme"], "Erreur de coût (€)": [1.0], "Détail": [detail]}
    )
    summary.to_csv(exp / "e5_summary.csv", index=False)
    assert poster_numbers(exp)["e5_ets_regret"] == expected


@pytest.mark.parametrize(
    ("h_safe", "expected"), [(5.0, "faisable"), (3.0, "infaisable"), (7.0, "—")]
)
def test_poster_numbers_published_plan_at_h_safe(tmp_path, h_safe, expected):
    exp = _write_inputs(tmp_path)
    assert poster_numbers(exp, h_safe_m=h_safe)["e3_published_at_h_safe"] == expected


def test_build_poster_missing_file_names_it(tmp_path):
    exp = _write_inputs(tmp_path / "exp", skip=("e2_lp2d.json",))
    with pytest.raises(PosterInputError) as err:
        build_poster(exp, tmp_path / "out", CFG)
    assert "e2_lp2d.json" in str(err.value) and "make experiments" in str(err.value)


@pytest.mark.parametrize("name", ["e5_ports.csv", "e3_h_max_sweep.csv", "e4_speeds_calm.csv"])
def test_poster_numbers_missing_csv_names_it(tmp_path, name):
    exp = _write_inputs(tmp_path, skip=(name,))
    with pytest.raises(PosterInputError, match=f"{name}.*make experiments"):
        poster_numbers(exp)


def test_cli_missing_input_one_line(tmp_path, capsys):
    assert main(["--exp-dir", str(tmp_path / "absent")]) == 1
    out, err = capsys.readouterr()
    assert len(out.strip().splitlines()) == 1 and "make experiments" in out
    assert "Traceback" not in out + err


def test_cli_writes_the_poster(tmp_path, capsys):
    exp = _write_inputs(tmp_path / "exp")
    assert main(["--exp-dir", str(exp), "--out", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "poster.html").exists()
    assert "poster.html" in capsys.readouterr().out


def test_build_poster_sections_and_page(tmp_path):
    path = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG)
    assert path == tmp_path / "out" / "poster.html"
    html = path.read_text(encoding="utf-8")
    assert "size: 841mm 1189mm" in html
    positions = [html.find(f"<h2>{h}</h2>") for h in HEADINGS]
    assert -1 not in positions and positions == sorted(positions)
    assert CFG["title"] in html and CFG["author"] in html
    assert "MSC Meraviglia" in html and "Livourne" in html  # ship and itinerary from seed/


def test_build_poster_supervisor_only_when_set(tmp_path):
    exp = _write_inputs(tmp_path / "exp")
    html = build_poster(exp, tmp_path / "a", CFG).read_text(encoding="utf-8")
    assert "Encadrement :" not in html  # « Encadrement » alone is the E2 caption
    cfg = {**CFG, "supervisor": "Mme Exemple"}
    html = build_poster(exp, tmp_path / "b", cfg).read_text(encoding="utf-8")
    assert "Encadrement : Mme Exemple" in html


def test_build_poster_offline(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    js = get_plotlyjs()
    banner = next(line for line in js.splitlines() if "plotly.js v" in line)
    assert html.count(banner) == 1
    # The inlined library holds link strings in its code (map tiles, logo), not page links.
    page = html.replace(js, "")
    for pattern in ('src="http', "src='http", 'href="http', "href='http", "<script src", "<link"):
        assert pattern not in page
    assert html.count('class="plotly-graph-div"') == 5


def test_build_poster_uses_fixture_numbers_not_real_ones(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    assert "\u22121,23 %" in html
    assert "\u22120,92 %" not in html
    assert "Sauter X" in html and "123\u202f457 €" in html


def test_figure_div_french_labels(tmp_path):
    fig = go.Figure(
        [
            go.Scatter(x=["J = 3", "Δ = 7.5 min"], y=[1.0, 2.0], name="a"),
            go.Scatter(x=[1.0, 2.0], y=[3.0, 4.0], mode="markers+text", text=["3180.4 €/h", "-2"]),
        ]
    )
    fig.update_xaxes(categoryorder="array", categoryarray=["J = 3", "Δ = 7.5 min"])
    fig.write_json(tmp_path / "e2_bracket_calm.json")
    html = figure_div(tmp_path, "e2_bracket_calm")
    assert "7,5 min" in html and "7.5 min" not in html
    assert "180,4" in html and "3180.4" not in html


def _row_html(html: str, exp: str) -> str:
    start = html.index(f'<tr><td class="exp">{exp}<span>')
    return html[start : html.index("</tr>", start)]


def _caption(html: str, prefix: str) -> str:
    start = html.index(f"<figcaption>{prefix}")
    return html[start : html.index("</figcaption>", start)]


def test_figure_div_poster_style_by_trace_name(tmp_path):
    """Known traces take the poster colours; the E2 gaps are printed next to their points."""
    fig = go.Figure(
        [
            go.Scatter(x=["J = 3", "J = 5"], y=[-1234.4, -20.6], name="PL tangentes"),
            go.Scatter(x=["Δ = 60 min", "Δ = 7.5 min"], y=[30.2, 0.143], name="DAG"),
        ]
    )
    fig.write_json(tmp_path / "e2_bracket_calm.json")
    html = figure_div(tmp_path, "e2_bracket_calm")
    for label in ("\\u22121\\u202f234", "\\u221221", "+30", "+0,1"):
        assert f'"{label}"' in html
    assert TRACE_STYLE["DAG"]["line"]["color"] in html


@pytest.mark.parametrize(
    ("h_max", "shown", "absent"), [(3.7, "3,7 m", "4,0 m"), (4.0, "4,0 m", "3,7 m")]
)
def test_build_poster_storm_threshold_from_config(tmp_path, h_max, shown, absent):
    exp = _write_inputs(tmp_path / "exp")
    html = build_poster(exp, tmp_path / "out", _full_cfg(h_max)).read_text(encoding="utf-8")
    threshold = (
        f'H<sub>max</sub>\u00a0=\u00a0<span class="n">{shown}</span> <span class="tag H">[H]</span>'
    )
    for part in (_row_html(html, "E3"), _caption(html, "Carte — E3"), _row_html(html, "E6")):
        assert threshold in part and absent not in part
    e3 = _row_html(html, "E3")
    h_safe = load_parameters(SEED_DIR)["h_safe_m"].value
    assert f'H<sup>safe</sup>\u00a0=\u00a0<span class="n">{fr_num(h_safe, 0)} m</span>' in e3
    assert "itinéraire publié sans mesure : <b>faisable</b>" in e3  # fixture row at 5.0 m


def test_build_poster_storm_threshold_missing_is_dash(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    assert 'H<sub>max</sub>\u00a0=\u00a0<span class="n">—</span>' in _row_html(html, "E3")


def test_build_poster_ets_regret_next_to_error(tmp_path):
    exp = _write_inputs(tmp_path / "exp")
    e5 = _row_html(build_poster(exp, tmp_path / "out", CFG).read_text(encoding="utf-8"), "E5")
    assert "4\u202f322 €" in e5 and "12,50 €" in e5
    assert e5.index("4\u202f322 €") < e5.index("12,50 €")


def test_build_poster_open_meteo_credits_replays_only(tmp_path):
    exp = _write_inputs(tmp_path / "exp")
    html = build_poster(exp, tmp_path / "out", _full_cfg(4.0)).read_text(encoding="utf-8")
    start = html.index("<b>Sources</b>")
    sources = html[start : html.index("</p>", start)]
    open_meteo = sources[sources.index("Open-Meteo") :]
    assert "Juillet 2025 (rejeu)" in open_meteo and "Mistral" in open_meteo
    assert "Calme" not in open_meteo and "Calme (synthétique)" in sources


def test_build_poster_prints_comfort_weight_from_seed(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    lam = load_parameters(SEED_DIR)["lambda_comf_eur_per_h"]
    tag = {"verified": "[F]", "calculated": "[C]", "assumed": "[H]"}[lam.status]
    shown = f"{fr_num(lam.value, 0)} €/h"
    span = f'<span class="tag {tag.strip("[]")}">{tag}</span>'
    assert f'λ<sub>C</sub> = <span class="n">{shown}</span> {span}' in html


def test_poster_numbers_half_legs_dash_without_speeds(tmp_path):
    exp = _write_inputs(tmp_path)
    pd.DataFrame({"EUA (€/t)": [0.0], "Leg": ["A → B"]}).to_csv(
        exp / "e4_speeds_calm.csv", index=False
    )
    assert poster_numbers(exp)["e4_half_legs_faster"] == "—"


def _summary_zones(exp: Path, violations: float, net: float) -> None:
    pd.DataFrame(
        {"Ablation": ["Zones"], "Violations": [violations], "Alertes manquées nettes": [net]}
    ).to_csv(exp / "e5_summary.csv", index=False)


@pytest.mark.parametrize(
    ("violations", "net", "expected", "absent"),
    [
        (3, 3, "3</span> legs en zone interdite (IT_MPA), seules alertes nettes manquées", "dont"),
        (3, 9, "9</span> alertes nettes manquées, dont <span", "seules"),
        (3, NAN, 'alertes nettes manquées : <span class="n">—</span>', "seules"),
        (7, 2, 'zone interdite (IT_MPA) : <span class="n">7</span> ; alertes', "dont"),
    ],
)
def test_build_poster_e5_counts_the_no_go_crossings_once(
    tmp_path, violations, net, expected, absent
):
    exp = _write_inputs(tmp_path / "exp")
    _summary_zones(exp, violations, net)
    e5 = _row_html(build_poster(exp, tmp_path / "out", CFG).read_text(encoding="utf-8"), "E5")
    assert expected in e5 and absent not in e5


def test_build_poster_e4_and_e6_qualifiers(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    e4 = _row_html(html, "E4")
    assert "legs couverts à 50\u00a0% par l'ETS qui accélèrent : " in e4
    assert 'accélèrent : <span class="n">2 / 3</span>' in e4
    assert "paliers lexicographiques" in _row_html(html, "E6")


def test_build_poster_shore_value_without_a_change(tmp_path):
    exp = _write_inputs(tmp_path / "exp")
    pd.DataFrame(
        {"Valeur d'une heure à terre (€/h)": [0.0, 500.0], "Option choisie (M3)": ["A", "A"]}
    ).to_csv(exp / "e6_shore_value.csv", index=False)
    html = build_poster(exp, tmp_path / "out", CFG).read_text(encoding="utf-8")
    e6 = _row_html(html, "E6")
    assert 'ne change pas jusqu\'à <span class="n">500 €</span>' in e6 and "M3 choisit" not in e6


def test_build_poster_least_exposed_measure_has_no_rank(tmp_path):
    exp = _write_inputs(tmp_path / "exp")
    pd.DataFrame({"Exposition (h)": [7.26, 9.0]}).to_csv(exp / "e3_options.csv", index=False)
    html = build_poster(exp, tmp_path / "out", CFG).read_text(encoding="utf-8")
    assert "la plus exposée" not in _row_html(html, "E3")


def test_build_poster_answers_the_question(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    start = html.index('<section class="answer">')
    answer = html[start : html.index("</section>", start)]
    for part in ("\u22121,23 %", "\u22122,50 %", "2 / 4", "12,50 €", "conformité"):
        assert part in answer


def test_build_poster_models_follow_the_chain_of_ideas(tmp_path):
    """The ε-constraint is built on M2, and M3 uses the DAG: each comes after what it needs."""
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    titles = ("M1 — ", "M2 — Horaires", "M2 — Lecture", "Multi-objectif", "M2-DAG — ", "M3 — ")
    positions = [html.index(f"<h3><span>{t}") for t in titles]
    assert positions == sorted(positions)


def test_kg_schema_draws_no_relation_the_graph_lacks(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    assert "GROUNDED_IN" not in html and "RECOMMENDS" in html


def test_build_poster_dag_box_matches_the_code(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    start = html.index("<h3><span>M2-DAG")
    box = html[start : html.index('<div class="box">', start)]
    assert "c<sup>quai</sup>" in box and "taxe" in box  # stay arc: berth cost − w·h + tax
    assert "dès que w<sub>i</sub> &gt; 0" not in box
    assert "jamais si w<sub>i</sub> = 0" in box
    assert "quels que soient les signes" in box


def test_build_poster_provenance_names_the_dashboard_page(tmp_path):
    html = build_poster(_write_inputs(tmp_path / "exp"), tmp_path / "out", CFG).read_text(
        encoding="utf-8"
    )
    assert "Hypothèses &amp; sources" not in html and "Hypothèses & sources" not in html
    assert "«\u00a0Méthode &amp; sources\u00a0», section «\u00a0Provenance (Q7)\u00a0»" in html
