"""Source registry and parameter table: the provenance layer every seed file points to."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

SEED_DIR = Path("seed")
STATUSES = frozenset({"verified", "calculated", "assumed"})
SOURCE_COLUMNS = ["id", "title", "publisher", "url", "retrieved", "licence"]


class SeedError(ValueError):
    """A seed file is malformed or cites something that does not exist."""


@dataclass(frozen=True)
class Param:
    """One model parameter with its provenance and epistemic status."""

    name: str
    value: float
    unit: str
    source_id: str
    reference_date: str
    status: str
    uncertainty: str


def read_seed_csv(path: Path) -> pd.DataFrame:
    """Read a seed CSV as strings, empty cells kept as ''."""
    if not path.exists():
        raise SeedError(f"missing seed file: {path}")
    return pd.read_csv(path, encoding="utf-8", dtype=str, keep_default_na=False)


def load_sources(seed_dir: Path = SEED_DIR) -> pd.DataFrame:
    """Load seed/sources.csv (columns id, title, publisher, url, retrieved, licence)."""
    df = read_seed_csv(Path(seed_dir) / "sources.csv")
    missing = [c for c in SOURCE_COLUMNS if c not in df.columns]
    if missing:
        raise SeedError(f"sources.csv lacks columns {missing}")
    dupes = sorted(df.loc[df["id"].duplicated(), "id"])
    if dupes:
        raise SeedError(f"duplicate source ids: {dupes}")
    return df[SOURCE_COLUMNS]


def require_known_sources(ids: Iterable[str], seed_dir: Path, context: str) -> None:
    """Raise SeedError naming every id in `ids` that is not in sources.csv."""
    known = set(load_sources(seed_dir)["id"])
    unknown = sorted({i for i in ids if i not in known})
    if unknown:
        raise SeedError(f"{context}: unknown source_id {unknown}")


def load_parameters(seed_dir: Path = SEED_DIR) -> dict[str, Param]:
    """Load seed/parameters.csv as {name: Param}, validating sources and statuses."""
    df = read_seed_csv(Path(seed_dir) / "parameters.csv")
    require_known_sources(df["source_id"], seed_dir, "parameters.csv")
    bad = df.loc[~df["status"].isin(STATUSES), ["name", "status"]]
    if not bad.empty:
        raise SeedError(f"parameters.csv: status not in {sorted(STATUSES)}: {bad.values.tolist()}")
    return {
        r.name: Param(
            name=r.name,
            value=float(r.value),
            unit=r.unit,
            source_id=r.source_id,
            reference_date=r.reference_date,
            status=r.status,
            uncertainty=r.uncertainty,
        )
        for r in df.itertuples(index=False)
    }
