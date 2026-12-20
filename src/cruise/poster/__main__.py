"""`python -m cruise.poster [--exp-dir DIR] [--out DIR]`: write the A0 poster HTML."""

import argparse
from pathlib import Path

from cruise.config import load_config
from cruise.poster.build import build_poster
from cruise.poster.numbers import PosterInputError


def main(argv: list[str] | None = None) -> int:
    """Build the poster; on a missing input print one French line and return 1."""
    config = load_config()
    cfg = config["poster"]
    parser = argparse.ArgumentParser(
        prog="python -m cruise.poster", description="Poster A0 à partir des expériences."
    )
    parser.add_argument("--exp-dir", type=Path, default=Path(cfg["experiments_dir"]))
    parser.add_argument("--out", type=Path, default=Path(cfg["out_dir"]))
    args = parser.parse_args(argv)
    try:
        path = build_poster(args.exp_dir, args.out, config)
    except PosterInputError as exc:
        print(exc)
        return 1
    print(f"Poster : {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
