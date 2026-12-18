"""E0 — calibration: sea graph against Pub. 151 distances and the fuel model against spec §2.2."""

import pandas as pd

from cruise.experiments.common import Env, ExperimentResult
from cruise.models.arc_cost import CostModel
from cruise.models.economics import fuel_t_per_h
from cruise.models.m2 import CruisePlan, M2Context
from cruise.validation.sea_distances import sea_vs_pub151
from cruise.viz.figures import distance_ratio_figure

SPEC_FUEL_T_PER_DAY: dict[float, float] = {15.0: 116.0, 21.8: 232.0}  # spec §2.2
RATIO_BAND = (0.92, 1.08)  # spec §9.1: graph distances within ±8 % of Pub. 151

LEG_COLUMNS = [
    "Paire",
    "Pub. 151 (nm)",
    "Graphe (nm)",
    "Ratio graphe",
    "M1 calme (nm)",
    "Ratio M1",
    "Dans ±8 %",
]
PAIR_COLUMNS = ["Paires", "Médiane", "Min", "Max", "Hors ±8 %"]
ALL_PAIR_COLUMNS = ["De", "À", "Pub. 151 (nm)", "Graphe (nm)", "Ratio"]


def _in_band(r: pd.Series) -> pd.Series:
    return (r >= RATIO_BAND[0]) & (r <= RATIO_BAND[1])


def distance_tables(c: M2Context, plan: CruisePlan) -> dict[str, pd.DataFrame]:
    """Graph and M1 distances against Pub. 151: the itinerary legs, a summary, every pair.

    Returns:
        `"legs"` (the itinerary legs in order), `"pairs"` (one summary row over every published
        pair) and `"all_pairs"` (the `sea_vs_pub151` frame with French headers).
    """
    raw = sea_vs_pub151(c.router.graph, c.dm)
    by_pair = {}
    for r in raw.itertuples(index=False):
        by_pair[(r.a, r.b)] = by_pair[(r.b, r.a)] = (r.pub151_nm, r.sea_nm)
    rows = []
    for leg, route in zip(plan.legs, plan.routes, strict=True):
        pub, sea = by_pair[(leg.a, leg.b)]
        rows.append((f"{leg.a} → {leg.b}", pub, sea, sea / pub, route.nm, route.nm / pub))
    legs = pd.DataFrame(rows, columns=LEG_COLUMNS[:-1])
    legs["Dans ±8 %"] = _in_band(legs["Ratio graphe"]) & _in_band(legs["Ratio M1"])
    all_pairs = raw.set_axis(ALL_PAIR_COLUMNS, axis=1)
    ratio = all_pairs["Ratio"]
    pairs = pd.DataFrame(
        [(len(all_pairs), ratio.median(), ratio.min(), ratio.max(), int((~_in_band(ratio)).sum()))],
        columns=PAIR_COLUMNS,
    )
    return {"legs": legs, "pairs": pairs, "all_pairs": all_pairs}


def fuel_table(cm: CostModel, p_hotel_mw: float) -> pd.DataFrame:
    """Calm fuel burn per day at the spec §2.2 speeds against the published figures."""
    rows = []
    for v, spec in SPEC_FUEL_T_PER_DAY.items():
        model = 24.0 * fuel_t_per_h(cm, p_hotel_mw, v)
        rows.append(
            (v, p_hotel_mw + cm.k_prop * v**cm.n_exp, model, spec, 100.0 * (model - spec) / spec)
        )
    return pd.DataFrame(
        rows,
        columns=["Vitesse (kn)", "Puissance (MW)", "Modèle (t/j)", "Spec §2.2 (t/j)", "Écart (%)"],
    )


def run(env: Env) -> ExperimentResult:
    """E0 on the calm scenario: distance tables, fuel table and the ratio figure."""
    c = env.context("calm")
    plan = env.plan("calm")
    dist = distance_tables(c, plan)
    fuel = fuel_table(c.cm, c.settings.p_hotel_mw)
    notes = (
        "Hypothèse : distances graphe ≈ Pub. 151 (±8 %) ; consommation dans l'ordre de "
        "grandeur §2.2",
        "Conclusion légitime : le modèle est plausible, pas validé contre la réalité du navire",
    )
    return ExperimentResult(
        "E0",
        "Calibration",
        {"legs": dist["legs"], "pairs": dist["pairs"], "fuel": fuel},
        {"ratios": distance_ratio_figure(dist["all_pairs"], dist["legs"])},
        notes,
    )
