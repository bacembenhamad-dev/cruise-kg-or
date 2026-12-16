"""Compare two saved runs side by side (French tables): `python -m cruise.models.compare A B`."""

import argparse
import sys

from cruise.models.m1 import _printable


def main(argv: list[str] | None = None) -> None:
    """Print the parameters, totals, legs and value-of-an-hour tables of two runs saved in the
    knowledge graph, or with `--list` the saved runs.

    Exits with status 1 when a run id is not in the graph.
    """
    from cruise.kg.driver import get_driver
    from cruise.kg.runs import list_runs, load_run
    from cruise.models.runs import compare_runs

    parser = argparse.ArgumentParser(
        prog="python -m cruise.models.compare",
        description="Compare deux runs enregistrés dans le graphe.",
    )
    parser.add_argument("run_a", nargs="?", help="identifiant du premier run")
    parser.add_argument("run_b", nargs="?", help="identifiant du second run")
    parser.add_argument("--list", action="store_true", help="lister les runs enregistrés")
    args = parser.parse_args(argv)
    if not args.list and (args.run_a is None or args.run_b is None):
        parser.error("deux identifiants de run sont requis (ou --list)")
    driver = get_driver()
    try:
        if args.list:
            print(_printable(list_runs(driver)).to_string(index=False))
            return
        try:
            a, b = load_run(driver, args.run_a), load_run(driver, args.run_b)
        except KeyError as exc:
            print(f"Run absent du graphe : {exc.args[0]} (make compare ARGS=--list)")
            sys.exit(1)
    finally:
        driver.close()
    tables = compare_runs(a, b)
    print("Paramètres")
    params = tables["params"]
    print("aucune différence" if params.empty else _printable(params).to_string(index=False))
    for title, key in (("Totaux", "totals"), ("Trajets", "legs"), ("Valeur d'une heure", "duals")):
        print(f"\n{title}")
        print(_printable(tables[key]).to_string(index=False))


if __name__ == "__main__":
    main()
