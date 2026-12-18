"""M3 schedule recovery: detect situations, generate options from the graph's measures, evaluate
each with M1 + M2-DAG and print the lexicographic choice.

python -m cruise.models.recover <scenario> [--h-max M] [--egcs MODE] [--closed PORT ...]
    [--situation {STORM_LEG,PORT_CLOSED,DRAFT_CONFLICT} ...] [--step-min MIN] [--w EUR_PER_H]
"""

from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pandas as pd

from cruise.data.recovery_rules import SITUATION_IDS
from cruise.models.legs import published_times
from cruise.models.recovery import (
    FEASIBLE,
    OptionResult,
    PortCall,
    Situation,
    base_calls,
    choose,
    closure_situations,
    conflict_situations,
    generate_options,
    substitute_candidates,
)
from cruise.models.recovery_eval import EvalEnv, evaluate_option, storm_situations
from cruise.weather.snapshot import SnapshotError

if TYPE_CHECKING:
    from neo4j import Driver

    from cruise.models.m2 import M2Context

OUT_DIR = Path("outputs")
NOTHING_WITH_STORMS = (
    "Aucune situation à traiter : le plan publié reste faisable sous ces hypothèses."
)
NOTHING_REQUESTED = "Aucune des situations demandées n'est détectée."
OPTION_COLUMNS = [
    "Option",
    "Mesure",
    "Statut",
    "Motif",
    "Alertes conformité",
    "Escales perdues",
    "Escales changées",
    "Coût (€)",
    "dont taxe (€)",
    "Carburant (t)",
    "CO₂ (t)",
    "Distance (nm)",
    "Heures à terre",
    "Hs max (m)",
    "Exposition (h)",
    "Retard max (h)",
    "Arcs élagués",
    "Choix",
]
SCHEDULE_COLUMNS = ["Escale", "Port", "Arrivée (h)", "Départ (h)", "Vitesse leg (kn)"]
SITUATION_COLUMNS = ["Situation", "Escale", "Détail", "Traitée"]


def _positive(text: str) -> float:
    value = float(text)
    if not value > 0.0:
        raise argparse.ArgumentTypeError(f"doit être > 0 : {text}")
    return value


def _add_args(parser: argparse.ArgumentParser) -> None:
    """The recovery CLI's own arguments, added to the M2 parser."""
    parser.add_argument(
        "--closed",
        nargs="+",
        action="extend",
        default=[],
        metavar="PORT",
        help="ports fermés (hypothèse de scénario) ; le port de départ ne peut pas l'être",
    )
    parser.add_argument(
        "--situation",
        nargs="+",
        choices=SITUATION_IDS,
        default=["STORM_LEG", "PORT_CLOSED"],
        help="situations à traiter (défaut : STORM_LEG PORT_CLOSED)",
    )
    parser.add_argument(
        "--step-min",
        type=_positive,
        default=None,
        help="pas Δ du graphe temporel en minutes (défaut : dag.step_min de la config)",
    )
    parser.add_argument(
        "--w",
        type=float,
        default=None,
        help="valeur d'une heure à terre en €/h (défaut : paramètre shore_value_eur_per_h)",
    )


class SolvedSituation(NamedTuple):
    """One requested situation with the evaluated options and the lexicographic choice."""

    situation: Situation
    port: str
    others_closed: list[str]
    results: list[OptionResult]
    chosen: OptionResult | None


class RecoveryRun(NamedTuple):
    """Detected situations (indexing `calls`) and the solved requested ones."""

    calls: list[PortCall]
    found: list[Situation]
    solved: list[SolvedSituation]


def recover_run(
    c: M2Context,
    driver: Driver,
    *,
    closed: Sequence[str],
    situations: Sequence[str],
    step_min: float | None = None,
    w_eur_per_h: float | None = None,
    compat: pd.DataFrame | None = None,
) -> RecoveryRun:
    """Detect situations on the published plan, then generate and evaluate the options of each
    requested one. Storm detection runs only when STORM_LEG is requested and may raise
    SnapshotError. Never closes `driver`.

    `compat` is a Q1 frame (`compatible_ports`) used for conflict detection, substitute
    candidates and option compliance; None reads Q1 from the graph. Q1 is not called when a
    frame is given (E5 passes an ablated one)."""
    from cruise.kg.queries import compatible_ports, itinerary_rules, situation_measures

    step_min = c.cfg["dag"]["step_min"] if step_min is None else step_min
    w = c.params["shore_value_eur_per_h"].value if w_eur_per_h is None else w_eur_per_h
    rec = c.cfg["recovery"]
    _, pub_arr = published_times(c.legs, c.dm)
    calls = base_calls(c.calls, float(pub_arr[-1]))
    env = EvalEnv(
        c.router,
        c.gw,
        c.cm,
        c.dm,
        c.settings,
        c.h_max_m,
        c.w_max_kn,
        c.cfg["routing"]["max_passes"],
        step_min / 60.0,
        float(w),
        float(c.params["pax_on_board"].value),
        pub_arr,
    )
    imo, itin = c.cfg["ship"]["imo"], c.cfg["itinerary"]
    closed = list(closed)
    measures = situation_measures(driver)
    if compat is None:
        compat = compatible_ports(driver, imo, c.cfg["ukc"]["min_m"])

    found: list[Situation] = []
    if "STORM_LEG" in situations:
        found += storm_situations(env, c.legs, c.ets)
    found += closure_situations(calls, closed)
    found += conflict_situations(compat, calls)

    inner = {x.port_id for x in c.calls[1:-1]}
    solved = []
    for sit in (s for s in found if s.rule_id in situations):
        port = calls[sit.call].port_id
        rows = measures[measures["situation_id"] == sit.rule_id].sort_values("rank")
        options = generate_options(
            sit,
            rows,
            calls,
            c.dm,
            delays_h=rec["delays_h"],
            shorten_h=rec["shorten_h"],
            substitutes=substitute_candidates(
                compat, calls, sit.call, c.dm, closed=closed, n=rec["substitutes"]
            ),
        )
        results = []
        for opt in options:
            rules = itinerary_rules(driver, imo, [x.port_id for x in opt.calls], itin["year"])
            results.append(evaluate_option(opt, env, rules, compat, closed))
        others = [p for p in closed if p != port and p in inner]
        solved.append(SolvedSituation(sit, port, others, results, choose(results)))
    return RecoveryRun(calls, found, solved)


def situation_table(run: RecoveryRun, requested: Sequence[str]) -> pd.DataFrame:
    """The detected situations, with "Traitée" = oui when the situation was requested."""
    return pd.DataFrame(
        [
            [
                s.rule_id,
                run.calls[s.call].port_id,
                s.detail,
                "oui" if s.rule_id in requested else "non",
            ]
            for s in run.found
        ],
        columns=SITUATION_COLUMNS,
    )


def option_table(results, chosen) -> pd.DataFrame:
    """One row per evaluated option; the chosen one is ticked in "Choix"."""
    rows = []
    for r in results:
        o = r.option
        rows.append(
            [
                o.id,
                o.label,
                r.status,
                r.reason or "",
                " ; ".join(r.flags),
                o.calls_lost,
                o.calls_changed,
                r.total_eur,
                r.tax_eur,
                r.fuel_t,
                r.co2_t,
                r.nm,
                r.ashore_h,
                r.max_hs_m,
                r.exposure_h,
                r.lateness_h,
                r.unsafe_arcs,
                "✓" if r is chosen else "",
            ]
        )
    return pd.DataFrame(rows, columns=OPTION_COLUMNS)


def schedule_table(result) -> pd.DataFrame:
    """One row per call of the chosen option: arrival, departure and the speed of the leg
    that ends there."""
    calls, dag = result.option.calls, result.dag
    rows = []
    for i, call in enumerate(calls):
        arr = float(dag.arr_h[i - 1]) if i > 0 else math.nan
        dep = float(dag.dep_h[i]) if i < len(calls) - 1 else math.nan
        speed = math.nan
        if i > 0:
            speed = result.routes[i - 1].nm / (float(dag.arr_h[i - 1]) - float(dag.dep_h[i - 1]))
        rows.append([i, call.port_id, arr, dep, speed])
    return pd.DataFrame(rows, columns=SCHEDULE_COLUMNS)


def main(argv: list[str] | None = None) -> None:
    """Detect the requested situations on the published plan, generate the options of each from
    the graph's measures, evaluate them (M1 + M2 fixed point, then M2-DAG) and print the table
    and the lexicographic choice. Writes outputs/<stem>_<SITUATION>_<PORT>_options.csv and, when
    an option is chosen, ..._schedule.csv.

    Exits with status 1 when the weather window does not cover the published plan and with
    status 2 on an unknown or home port in --closed.
    """
    from cruise.kg.driver import get_driver
    from cruise.models.m1 import _printable, output_stem, run_header
    from cruise.models.m2 import m2_context

    c = m2_context(
        argv,
        "python -m cruise.models.recover",
        "M3 : reprise de planning, options évaluées par M1 + M2-DAG.",
        _add_args,
    )
    args = c.args
    closed = list(dict.fromkeys(args.closed))
    for port in closed:
        if port not in c.dm.ids:
            print(f"Port inconnu : {port}")
            sys.exit(2)
    for home in (c.calls[0].port_id, c.calls[-1].port_id):
        if home in closed:
            print(f"Le port de départ et d'arrivée ({home}) ne peut pas être fermé dans ce modèle")
            sys.exit(2)

    print("\n".join(run_header(c.snap, c.h_max_m, c.w_max_kn, args.egcs, c.ctx)))
    print(
        "M3 : reprise de planning "
        "(situations du graphe → mesures → options évaluées par M1 + M2-DAG)"
    )
    inner = {x.port_id for x in c.calls[1:-1]}
    for port in closed:
        if port not in inner:
            print(
                f"{port} n'est pas une escale intermédiaire du plan : fermeture sans effet sur "
                "l'itinéraire (le port reste exclu des substitutions)."
            )

    driver = get_driver()
    try:
        try:
            run = recover_run(
                c,
                driver,
                closed=closed,
                situations=args.situation,
                step_min=args.step_min,
                w_eur_per_h=args.w,
            )
        except SnapshotError as exc:
            print(f"Météo hors de la fenêtre du scénario : {exc}")
            sys.exit(1)
    finally:
        driver.close()

    if run.found:
        print("Situations détectées")
        print(situation_table(run, args.situation).to_string(index=False))
    if not run.solved:
        print(NOTHING_WITH_STORMS if "STORM_LEG" in args.situation else NOTHING_REQUESTED)
        return

    OUT_DIR.mkdir(exist_ok=True)
    stem = output_stem(args.scenario, args.h_max, args.egcs, c.egcs_default, prefix="recover")
    for s in run.solved:
        print(f"\n{s.situation.rule_id} à {s.port} : {s.situation.detail}")
        if s.others_closed:
            print(
                "Les autres ports fermés restent fermés dans chaque option "
                f"(situations combinées non traitées) : {' '.join(s.others_closed)}"
            )
        df = option_table(s.results, s.chosen)
        print(_printable(df).to_string(index=False))
        if s.chosen is None:
            print("Aucune option faisable pour cette situation.")
        else:
            print(
                "Choix lexicographique (sécurité > conformité > escales > coût) : "
                f"{s.chosen.option.label} — {s.chosen.total_eur:.2f} €"
            )
        base = OUT_DIR / f"{stem}_{s.situation.rule_id}_{s.port}"
        df.to_csv(f"{base}_options.csv", index=False)
        print(f"{base}_options.csv")
        if s.chosen is not None and s.chosen.status == FEASIBLE and s.chosen.dag is not None:
            schedule_table(s.chosen).to_csv(f"{base}_schedule.csv", index=False)
            print(f"{base}_schedule.csv")


if __name__ == "__main__":
    main()
