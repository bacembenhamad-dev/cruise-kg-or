"""`python -m cruise.experiments [E0 E1 …] [--out DIR]`: run experiments and write their results."""

import argparse
import sys
import time
from pathlib import Path

import cruise.experiments as experiments
import cruise.kg.driver as kg_driver
import cruise.kg.queries as queries
from cruise.config import load_config
from cruise.experiments import common

KG_EMPTY = "Le graphe est vide : lancez `make seed`, puis relancez `make experiments`."


def main(argv: list[str] | None = None) -> int:
    """Run the named experiments (all when none given).

    Returns 1 without running any experiment when Neo4j is unreachable, refuses the password or
    holds no graph (one French line, no traceback). A model failure (`common.MODEL_FAILURES`)
    escaping an experiment prints `E<N> : échec — <message>`, writes nothing for it and the batch
    goes on; the return code is then 1.
    """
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
    if "E6" in names:
        try:
            common.check_overrides([*cfg["experiments"]["perturbed"], "n_exp", "k_prop"])
        except ValueError as exc:
            print(f"E6 : paramètre inconnu dans experiments.perturbed : {exc}")
            return 2
    try:
        driver = kg_driver.get_driver()  # checks connectivity and credentials
    except RuntimeError as exc:
        print(exc)
        return 1
    failed = 0
    try:
        if not queries.is_seeded(driver, cfg["ship"]["imo"]):
            print(KG_EMPTY)
            return 1
        env = common.ExperimentEnv(cfg, driver)
        for name in names:
            t0 = time.perf_counter()
            try:
                res = experiments.runner(name)(env)
            except common.MODEL_FAILURES as exc:
                print(f"{name} : échec — {exc}")
                failed += 1
                continue
            elapsed = time.perf_counter() - t0
            common.write_result(res, args.out, elapsed)
            print(f"{name} : {elapsed:.1f} s")
    finally:
        driver.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
