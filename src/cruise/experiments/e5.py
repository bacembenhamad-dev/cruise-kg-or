"""E5 — ablation of the KG context: no port filter, a uniform ETS factor, no zones."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace

import numpy as np
import pandas as pd

from cruise.data.fleet import load_ports
from cruise.data.zones import Zone, load_land
from cruise.experiments.common import (
    Env,
    ExperimentResult,
    safe,
    true_cost,
    uniform_ets,
)
from cruise.experiments.e3 import LAND_TOLERANCE
from cruise.kg import queries
from cruise.models import m2
from cruise.models.m2 import CruisePlan, M2Context
from cruise.models.recover import RecoveryRun, recover_run
from cruise.models.recovery import conflict_situations, substitute_candidates
from cruise.models.routing import LegRoute, LegRouter, RoutingContext
from cruise.viz.maps import routes_map

PORT_COLUMNS = [
    "Port fermé",
    "Candidats (Q1)",
    "Candidats (sans filtre)",
    "Candidats incompatibles",
    "Option choisie (sans filtre)",
    "Choix incompatible",
]
SUMMARY_COLUMNS = [
    "Ablation",
    "Contexte retiré",
    "Violations",
    "Erreur de coût (€)",
    "Alertes manquées",
    "Alertes manquées nettes",
    "Détail",
]
NONE = "—"


def all_compatible(compat: pd.DataFrame) -> pd.DataFrame:
    """The Q1 frame with the port filter removed: every port compatible, no source conflict."""
    return compat.assign(
        ok_conservative=True, ok_optimistic=True, conflict=False, reason="ablation"
    )


def _call_index(c: M2Context, port: str) -> int | None:
    """Index of the intermediate call at `port`, None when the itinerary does not stop there."""
    return next((k for k in range(1, len(c.calls) - 1) if c.calls[k].port_id == port), None)


def chosen_substitute(run: RecoveryRun, published_ports: Iterable[str]) -> str | None:
    """The port the chosen option calls at that the published itinerary does not.

    None when no situation was solved, no option is feasible or the choice substitutes nothing.
    """
    published = set(published_ports)
    for s in run.solved:
        if s.chosen is not None:
            return next(
                (x.port_id for x in s.chosen.option.calls if x.port_id not in published), None
            )
    return None


def port_rows(
    c: M2Context,
    compat_true: pd.DataFrame,
    chosen_by_port: Mapping[str, str | None],
    n: int,
) -> pd.DataFrame:
    """One row per closed port: the substitute candidates with and without the Q1 filter, how
    many unfiltered ones are incompatible, and whether the choice made without the filter is.

    A port is incompatible when `compat_true` does not mark it `ok_conservative`.
    """
    ok = dict(zip(compat_true["port_id"], compat_true["ok_conservative"], strict=True))
    ablated = all_compatible(compat_true)
    rows = []
    for port, chosen in chosen_by_port.items():
        k = _call_index(c, port)
        with_q1: list[str] = []
        without: list[str] = []
        if k is not None:
            with_q1 = substitute_candidates(compat_true, c.calls, k, c.dm, closed=[port], n=n)
            without = substitute_candidates(ablated, c.calls, k, c.dm, closed=[port], n=n)
        rows.append(
            [
                port,
                ", ".join(with_q1) or NONE,
                ", ".join(without) or NONE,
                sum(not ok.get(p, True) for p in without),
                NONE if chosen is None else chosen,
                chosen is not None and not ok.get(chosen, True),
            ]
        )
    return pd.DataFrame(rows, columns=PORT_COLUMNS)


def crossings(routes: Sequence[LegRoute], zones: Iterable[Zone]) -> list[tuple[int, str]]:
    """`(leg number, zone id)` for every route line that intersects a zone; legs are numbered
    from 1 by position."""
    zs = list(zones)
    return [
        (k, z.id)
        for k, r in enumerate(routes, start=1)
        for z in zs
        if r.line.intersects(z.geometry)
    ]


def _regulatory_alerts(c: M2Context) -> list[Zone]:
    """The regulatory zones whose crossing is an alert: all but the ECA, which covers the whole
    sea (weather zones are Hs alerts, handled by E3)."""
    return [z for z in c.zones.values() if z.kind == "RegulatoryZone" and z.type != "ECA"]


def zone_counts(pairs: Iterable[tuple[int, str]]) -> str:
    """`(leg, zone id)` crossings as "ZONE × n" per zone, sorted by zone id; "—" when none."""
    counts = Counter(zid for _, zid in pairs)
    return ", ".join(f"{zid} × {n}" for zid, n in sorted(counts.items())) or NONE


def summary_table(
    c: M2Context,
    plan: CruisePlan,
    ports: pd.DataFrame,
    alerts: tuple[int, int],
    phi: CruisePlan | str,
    zones: CruisePlan | str,
) -> pd.DataFrame:
    """One row per ablation. `ports` is `port_rows`, `alerts` the draft-conflict situations
    detected with the true and with the ablated Q1 frame, `phi` and `zones` the ablated plans
    (or the message of the model failure that prevented them).

    The zones row's `Détail` names the legs in a no-go zone, counts the (leg, zone) crossings of
    the non-ECA regulatory zones per zone for the ablated plan and for `plan`, and gives how many
    (leg, zone) pairs the two plans share."""
    rows: list[list] = []

    violating = ports.loc[ports["Choix incompatible"], "Port fermé"]
    detail = ", ".join(
        f"{p} → {s}"
        for p, s in zip(violating, ports.loc[violating.index, "Option choisie (sans filtre)"])
    )
    rows.append(
        [
            "Filtre portuaire",
            "Compatibilité port ↔ navire (Q1)",
            len(violating),
            np.nan,
            alerts[0] - alerts[1],
            alerts[0] - alerts[1],
            f"substituts incompatibles : {detail}"
            if detail
            else "aucun substitut incompatible choisi",
        ]
    )

    if isinstance(phi, str):
        rows.append(["φ ETS uniforme", "Facteur ETS par leg (φ = 1)", 0, np.nan, 0, 0, phi])
    else:
        real = true_cost(phi, c)
        rows.append(
            [
                "φ ETS uniforme",
                "Facteur ETS par leg (φ = 1)",
                0,
                phi.optimised.ets_eur - real.ets_eur,
                0,
                0,
                f"regret : {real.total_eur - plan.optimised.total_eur:.2f} €",
            ]
        )

    if isinstance(zones, str):
        rows.append(
            ["Zones", "Zones d'exclusion et rejet ouvert", pd.NA, np.nan, pd.NA, pd.NA, zones]
        )
    else:
        bans = crossings(zones.routes, c.ctx.no_go)
        legs = sorted({k for k, _ in bans})
        names = ", ".join(f"{k} ({zones.routes[k - 1].a} → {zones.routes[k - 1].b})" for k in legs)
        cut = crossings(zones.routes, _regulatory_alerts(c))
        full = crossings(plan.routes, _regulatory_alerts(c))
        detail = [
            f"legs en zone interdite : {names}" if legs else "aucun leg en zone interdite",
            f"passages sans zones : {zone_counts(cut)}",
            f"passages du plan complet : {zone_counts(full)}",
            f"communs aux deux : {len(set(cut) & set(full))}",
        ]
        rows.append(
            [
                "Zones",
                "Zones d'exclusion et rejet ouvert",
                len(legs),
                zones.optimised.total_eur - plan.optimised.total_eur,
                len(cut),
                len(set(cut) - set(full)),
                " ; ".join(detail),
            ]
        )
    df = pd.DataFrame(rows, columns=SUMMARY_COLUMNS)
    return df.astype(
        {"Violations": "Int64", "Alertes manquées": "Int64", "Alertes manquées nettes": "Int64"}
    )


def run(env: Env) -> ExperimentResult:
    """E5 on `calm`: remove the port filter, the per-leg ETS factor and the zones, one at a time."""
    cfg = env.cfg
    title = "Ablation du contexte (KG)"
    notes = [
        "Hypothèse : choix de substitution incompatible, coût ETS mal estimé, alertes manquées",
        "Conclusion légitime : valeur du contexte (pas du SGBD)",
        "L'ablation mesure la valeur du contexte structuré, pas celle de la base de données : "
        "les mêmes règles pourraient venir de tables (spec §5.3).",
    ]
    c = env.context("calm")
    plan, err = safe(lambda: env.plan("calm"))
    if plan is None:
        notes.append(f"Scénario calm sans plan : {err}")
        empty = {
            "summary": pd.DataFrame(columns=SUMMARY_COLUMNS),
            "ports": pd.DataFrame(columns=PORT_COLUMNS),
        }
        return ExperimentResult("E5", title, empty, {}, tuple(notes))

    q1 = queries.compatible_ports(env.driver, cfg["ship"]["imo"], cfg["ukc"]["min_m"])
    ablated_q1 = all_compatible(q1)
    published = [x.port_id for x in c.calls]
    chosen: dict[str, str | None] = {}
    for port in cfg["experiments"]["closures"]:
        rec, err = safe(
            lambda p=port: recover_run(
                c, env.driver, closed=[p], situations=["PORT_CLOSED"], compat=ablated_q1
            )
        )
        chosen[port] = None if rec is None else chosen_substitute(rec, published)
        if rec is None:
            notes.append(f"Fermeture de {port} sans reprise : {err}")
    ports = port_rows(c, q1, chosen, cfg["recovery"]["substitutes"])
    alerts = (len(conflict_situations(q1, c.calls)), len(conflict_situations(ablated_q1, c.calls)))

    phi_plan, phi_err = safe(lambda: m2.plan_with(uniform_ets(c), c.h_max_m))
    no_zones = replace(c, router=LegRouter(c.router.graph, RoutingContext()))
    zones_plan, zones_err = safe(lambda: m2.plan_with(no_zones, c.h_max_m))
    summary = summary_table(
        c,
        plan,
        ports,
        alerts,
        phi_err if phi_plan is None else phi_plan,
        zones_err if zones_plan is None else zones_plan,
    )

    series = {"Contexte complet": [r.line for r in plan.routes]}
    if zones_plan is not None:
        series["Sans zones"] = [r.line for r in zones_plan.routes]
    all_ports = load_ports()
    stops = all_ports[all_ports["id"].isin(published)]
    land = load_land().simplify(LAND_TOLERANCE, preserve_topology=True)
    figures = {
        "routes_zones": routes_map(
            series,
            stops,
            land,
            title="E5 — Routes avec et sans les zones du KG",
            zones=c.ctx.no_go,
        )
    }

    notes += [
        "Sans filtre portuaire : Q1 est remplacé par une table où tout port est compatible ; "
        "« Alertes manquées » compte les conflits de sources (DRAFT_CONFLICT) non détectés.",
        "φ uniforme : φ = 1 sur chaque leg et chaque escale ; l'erreur de coût est l'ETS du "
        "plan ablaté moins son ETS réévalué avec les vrais φ, le regret son coût réel moins "
        "celui du plan complet.",
        "Sans zones : le routage perd les zones d'exclusion (no_go) et de rejet ouvert ; "
        "« Alertes manquées » compte les passages (leg, zone) du plan sans zones dans les zones "
        "réglementaires autres que l'ECA (qui couvre toute la mer), alertes que le système "
        "ablaté ne peut pas lever ; les alertes météo relèvent d'E3. « Détail » les compte par "
        "zone, à côté de ceux du plan complet (qui les signale) et du nombre de passages communs "
        "aux deux plans ; la zone d'exclusion figure aussi dans « Violations ».",
    ]
    notes.append(
        "« Alertes manquées nettes » ne compte que les passages que le plan complet ne fait pas."
    )
    for label, e in (("φ uniforme", phi_err), ("Sans zones", zones_err)):
        if e:
            notes.append(f"Ablation « {label} » sans plan : {e}")
    return ExperimentResult(
        "E5", title, {"summary": summary, "ports": ports}, figures, tuple(notes)
    )
