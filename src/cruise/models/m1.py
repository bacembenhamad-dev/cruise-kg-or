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
from cruise.models.routing import LegRoute

OUT_DIR = Path("outputs")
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
    "Zones traversées",
    "Passes",
    "Convergé",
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
    route crosses, the all-sea zone excepted.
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
                r.cost_eur,
                ", ".join(crossed),
                r.passes,
                r.converged,
            ]
        )
    return pd.DataFrame(rows, columns=COLUMNS)


def _printable(df: pd.DataFrame) -> pd.DataFrame:
    """Display copy: nm to 1 decimal, other floats to 2."""
    out = df.copy()
    for col in out.select_dtypes("float").columns:
        out[col] = out[col].round(1 if col == "nm" else 2)
    return out


def _parser(scenarios: list[str], h_safe_m: float, egcs_default: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m cruise.models.m1", description=__doc__)
    p.add_argument("scenario", choices=scenarios, help="scénario météo gelé")
    p.add_argument(
        "--h-max", type=float, default=None, help=f"Hs max d'un arc en m (défaut {h_safe_m:g})"
    )
    p.add_argument("--egcs", choices=EGCS_MODES, default=egcs_default, help="mode du scrubber")
    p.add_argument("--map-hour", type=float, default=None, help="heure T0+h de la carte Hs")
    return p


def main(argv: list[str] | None = None) -> None:
    """Route every leg on a scenario, print the table and write outputs/m1_<scenario>[...].csv.

    With `--map-hour`, also writes the Hs map with the published legs and the M1 routes. Exits
    with status 1 when a leg has no route under the limits.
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
    from cruise.models.legs import itinerary_legs
    from cruise.models.routing import LegRouter, route_itinerary, routing_context
    from cruise.viz.maps import hs_map, published_legs
    from cruise.weather.sampling import graph_weather
    from cruise.weather.snapshot import load_scenarios

    cfg = load_config()
    params = load_parameters()
    snaps = load_scenarios()
    args = _parser(sorted(snaps), params["h_safe_m"].value, cfg["routing"]["egcs_mode"]).parse_args(
        argv
    )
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
    ets = dict(zip(ets_df["seq"].astype(int), ets_df["ets_factor"].astype(float), strict=True))
    router = LegRouter(graph, routing_context(rules, zones))
    gw = graph_weather(graph, snaps[args.scenario], cfg["routing"]["weather_max_nm"])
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
        print(f"Aucune route : {exc}")
        sys.exit(1)

    df = m1_table(legs, routes, dm, zones)
    print(_printable(df).to_string(index=False))
    for r, row in zip(routes, df.itertuples(index=False), strict=True):
        if not r.converged:
            print(
                f"Trajet {row.Leg} ({r.a} → {r.b}) non convergé après {r.passes} passes : "
                "limites vérifiées seulement aux heures estimées"
            )
    OUT_DIR.mkdir(exist_ok=True)
    stem = f"m1_{args.scenario}" + ("" if args.h_max is None else f"_hmax{args.h_max:g}")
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
