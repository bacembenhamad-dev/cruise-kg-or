"""`python -m cruise.experiments [E0 E1 …] [--out DIR]`: run experiments and write their results."""

import argparse
import sys
import time
from pathlib import Path

from neo4j.exceptions import ServiceUnavailable

import cruise.experiments as experiments
import cruise.kg.driver as kg_driver
import cruise.kg.queries as queries
from cruise.config import load_config
from cruise.experiments import common

KG_DOWN = "Neo4j injoignable : lancez `make up`, puis relancez `make experiments`."
KG_EMPTY = "Le graphe est vide : lancez `make seed`, puis relancez `make experiments`."


def main(argv: list[str] | None = None) -> int:
    """Run the named experiments (all when none given); 1 when Neo4j is down or unseeded."""
    parser = argparse.ArgumentParser(
        prog="python -m cruise.experiments", description="Expériences de validation E0–E6."
    )
    parser.add_argument(
        "names",
        nargs="*",
        help=f"expériences à lancer (défaut : toutes) : {', '.join(experiments.EXPERIMENTS)}",
    )
    parser.add_argument("--out", type=Path, default=Path("outputs/experiments"))
    args = parser.parse_args(argv)
    for name in args.names:
        if name not in experiments.EXPERIMENTS:
            parser.error(
                f"expérience inconnue : {name} (choix : {', '.join(experiments.EXPERIMENTS)})"
            )
    names = args.names or list(experiments.EXPERIMENTS)

    cfg = load_config()
    driver = kg_driver.get_driver()
    try:
        try:
            driver.verify_connectivity()
        except (ServiceUnavailable, OSError):
            print(KG_DOWN)
            return 1
        if not queries.is_seeded(driver, cfg["ship"]["imo"]):
            print(KG_EMPTY)
            return 1
        env = common.ExperimentEnv(cfg, driver)
        for name in names:
            t0 = time.perf_counter()
            res = experiments.runner(name)(env)
            elapsed = time.perf_counter() - t0
            common.write_result(res, args.out, elapsed)
            print(f"{name} : {elapsed:.1f} s")
    finally:
        driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
