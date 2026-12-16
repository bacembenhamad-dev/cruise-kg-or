"""M1 weather routing CLI: routes the itinerary on a frozen scenario and prints the leg table.

python -m cruise.models.m1 <scenario> [--h-max M] [--egcs MODE] [--map-hour H]
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from cruise.data.distances import DistanceMatrix
from cruise.data.zones import ALL_SEA_ZONE, Zone, zone_crossings
from cruise.models.arc_cost import EGCS_MODES
from cruise.models.dijkstra import NoRoute
from cruise.models.legs import LegSpec
from cruise.models.routing import LegRoute, RoutingContext
from cruise.weather.snapshot import WeatherSnapshot

DESCRIPTION = "Routage météo M1 : routes de l'itinéraire sur un scénario météo gelé."
OUT_DIR = Path("outputs")
NM_COLUMNS = ("nm", "nm publié", "nm M2")  # route lengths, printed to 1 decimal (M1 and M2)
COLUMNS = [
    "Leg",
    "De",
    "À",
    "nm",
    "nm / Pub. 151",
    "Départ (h)",
    "Arrivée M1 (h)",
    "Arrivée publiée (h)",
    "Vitesse (kn)",
    "Vitesse supposée",
    "Hs max (m)",
    "Vent max (kn)",
    "Heures Hs > confort",
    "nm sans météo",
    "Carburant (t)",
    "CO₂ (t)",
    "Coût carburant + ETS (€)",
    "Pénalité confort (€)",
    "Zones traversées",
    "Passes",
    "Convergé",
    "Limites respectées",
]


def m1_table(
    legs: list[LegSpec],
    routes: list[LegRoute],
    dm: DistanceMatrix,
    zones: dict[str, Zone],
) -> pd.DataFrame:
    """One row per leg with the columns of `COLUMNS`, at full precision.

    `nm / Pub. 151` is the routed length over the published distance; `Arrivée publiée (h)` is
    NaN when the leg has no published arrival; `Zones traversées` lists the regulatory zones the
    route crosses, the all-sea zone excepted; `Limites respectées` is `LegRoute.within_limits`.
    The cost column is fuel plus ETS only: the comfort part of `cost_eur` has its own column.
    """
    pos = {pid: k for k, pid in enumerate(dm.ids)}
    rows = []
    for leg, r in zip(legs, routes, strict=True):
        pub = float(dm.nm[pos[leg.a], pos[leg.b]])
        crossed = [c["z"] for c in zone_crossings(r.line, zones) if c["z"] != ALL_SEA_ZONE]
        rows.append(
            [
                leg.seq,
                leg.a,
                leg.b,
                r.nm,
                r.nm / pub,
                r.t_dep_h,
                r.eta_h,
                np.nan if leg.arr_h is None else leg.arr_h,
                r.v_kn,
                leg.speed_assumed,
                r.max_hs_m,
                r.max_wind_kn,
                r.exposure_h,
                r.nm_unknown,
                r.fuel_t,
                r.co2_t,
                r.cost_eur - r.comfort_eur,
                r.comfort_eur,
                ", ".join(crossed),
                r.passes,
                r.converged,
                r.within_limits,
            ]
        )
    return pd.DataFrame(rows, columns=COLUMNS)


def run_header(
    snap: WeatherSnapshot, h_max_m: float, w_max_kn: float, egcs: str, ctx: RoutingContext
) -> list[str]:
    """French lines printed before the M1 table: the scenario and its kind (dated replay or
    synthetic, as the map subtitle), the limits, the scrubber mode and the Q8 zones applied.

    Ends with a warning when Q8 gave no no-go zone: an unseeded graph routes through them.
    """
    from cruise.viz.maps import scenario_subtitle

    no_go = ", ".join(z.id for z in ctx.no_go) or "aucune"
    ban = ", ".join(z.id for z in ctx.open_loop_ban) or "aucune"
    lines = [
        f"Scénario {snap.scenario_id} : {scenario_subtitle(snap)}",
        f"Limites : Hs ≤ {h_max_m:g} m, vent ≤ {w_max_kn:g} kn ; mode du scrubber : {egcs}",
        f"Zones appliquées (Q8) : interdites {no_go} ; boucle ouverte interdite {ban}",
    ]
    if not ctx.no_go:
        lines.append(
            "Attention : Q8 ne renvoie aucune zone interdite, les routes ne les évitent pas "
            "(graphe non chargé ?) ; lancez make seed"
        )
    return lines


def _value(x: float, spec: str, unit: str) -> str:
    return "inconnu (météo manquante)" if np.isnan(x) else f"{x:{spec}} {unit}"


def leg_warnings(
    legs: list[LegSpec], routes: list[LegRoute], h_max_m: float, w_max_kn: float
) -> list[str]:
    """French lines for the legs that did not converge or are not within the limits.

    A leg outside the limits is one whose realised-hour maxima exceed `h_max_m` or `w_max_kn`,
    or are unknown (missing weather never reads as safe).
    """
    lines = []
    for leg, r in zip(legs, routes, strict=True):
        name = f"Trajet {leg.seq} ({r.a} → {r.b})"
        if not r.converged:
            lines.append(
                f"{name} non convergé après {r.passes} passes : "
                "limites vérifiées seulement aux heures estimées"
            )
        if not r.within_limits:
            lines.append(
                f"{name} : limites non respectées aux heures réalisées (Hs max "
                f"{_value(r.max_hs_m, '.2f', 'm')}, limite {h_max_m:g} m ; vent max "
                f"{_value(r.max_wind_kn, '.1f', 'kn')}, limite {w_max_kn:g} kn)"
            )
    return lines


def output_stem(
    scenario: str, h_max: float | None, egcs: str, egcs_default: str, prefix: str = "m1"
) -> str:
    """`<prefix>_<scenario>` (prefix `m1` by default), plus `_hmax<M>` when `--h-max` is given and
    `_<egcs>` when the scrubber mode is not the config default, so variants of one scenario do
    not overwrite each other."""
    stem = f"{prefix}_{scenario}"
    if h_max is not None:
        stem += f"_hmax{h_max:g}"
    if egcs != egcs_default:
        stem += f"_{egcs}"
    return stem


def _printable(df: pd.DataFrame) -> pd.DataFrame:
    """Display copy: route lengths (`NM_COLUMNS`) to 1 decimal, other floats to 2, never -0."""
    out = df.copy()
    for col in out.select_dtypes("float").columns:
        out[col] = out[col].round(1 if col in NM_COLUMNS else 2) + 0.0
    return out


def _parser(
    scenarios: list[str], h_safe_m: float, egcs_default: str, map_hour: bool = True
) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m cruise.models.m1", description=DESCRIPTION)
    p.add_argument("scenario", choices=scenarios, help="scénario météo gelé")
    p.add_argument(
        "--h-max", type=float, default=None, help=f"Hs max d'un arc en m (défaut {h_safe_m:g})"
    )
    p.add_argument("--egcs", choices=EGCS_MODES, default=egcs_default, help="mode du scrubber")
    if map_hour:
        p.add_argument("--map-hour", type=float, default=None, help="heure T0+h de la carte Hs")
    return p


def main(argv: list[str] | None = None) -> None:
    """Route every leg on a scenario, print the run header, the table and the leg warnings, and
    write outputs/<stem>.csv with the stem of `output_stem`.

    With `--map-hour`, also writes outputs/<stem>_h<H>.html, the Hs map with the published legs
    and the M1 routes. Exits with status 1 when M1 finds no route for a leg (not a proof that
    none exists).
    """
    from cruise.config import load_config
    from cruise.data.distances import load_distance_matrix
    from cruise.data.fleet import load_itinerary
    from cruise.data.sea_graph import load_sea_graph
    from cruise.data.seed_files import load_parameters
    from cruise.data.zones import load_land, regulatory_zones
    from cruise.kg.driver import get_driver
    from cruise.kg.queries import leg_ets_factors, routing_rules
    from cruise.models.arc_cost import cost_model
    from cruise.models.legs import ets_by_leg, itinerary_legs
    from cruise.models.routing import LegRouter, route_itinerary, routing_context
    from cruise.viz.maps import hs_map, published_legs
    from cruise.weather.sampling import graph_weather
    from cruise.weather.snapshot import load_scenarios

    cfg = load_config()
    params = load_parameters()
    snaps = load_scenarios()
    egcs_default = cfg["routing"]["egcs_mode"]
    args = _parser(sorted(snaps), params["h_safe_m"].value, egcs_default).parse_args(argv)
    h_max = params["h_safe_m"].value if args.h_max is None else args.h_max
    w_max = params["w_safe_kn"].value

    graph = load_sea_graph()
    calls = load_itinerary()
    dm = load_distance_matrix()
    zones = regulatory_zones(Path("seed"), load_land(), tuple(cfg["sea_graph"]["bbox"]))
    legs = itinerary_legs(calls, dm)
    driver = get_driver()
    try:
        ets_df = leg_ets_factors(driver, cfg["itinerary"]["id"], cfg["itinerary"]["year"])
        rules = routing_rules(driver, cfg["ship"]["imo"])
    finally:
        driver.close()
    ets = ets_by_leg(ets_df, legs)
    ctx = routing_context(rules, zones)
    router = LegRouter(graph, ctx)
    gw = graph_weather(graph, snaps[args.scenario], cfg["routing"]["weather_max_nm"])
    print("\n".join(run_header(snaps[args.scenario], h_max, w_max, args.egcs, ctx)))
    try:
        routes = route_itinerary(
            router,
            gw,
            cost_model(params, args.egcs),
            legs,
            ets,
            h_max_m=h_max,
            w_max_kn=w_max,
            max_passes=cfg["routing"]["max_passes"],
        )
    except NoRoute as exc:
        print(f"Aucune route trouvée par M1 (pas une preuve d'infaisabilité) : {exc}")
        sys.exit(1)

    df = m1_table(legs, routes, dm, zones)
    print(_printable(df).to_string(index=False))
    for line in leg_warnings(legs, routes, h_max, w_max):
        print(line)
    OUT_DIR.mkdir(exist_ok=True)
    stem = output_stem(args.scenario, args.h_max, args.egcs, egcs_default)
    csv = OUT_DIR / f"{stem}.csv"
    df.to_csv(csv, index=False)
    print(csv)
    if args.map_hour is not None:
        fig = hs_map(
            snaps[args.scenario],
            args.map_hour,
            published_legs(graph, calls, zones),
            zones,
            routes=[r.line for r in routes],
        )
        html = OUT_DIR / f"{stem}_h{args.map_hour:g}.html"
        fig.write_html(html, include_plotlyjs=True)
        print(html)


if __name__ == "__main__":
    main()
