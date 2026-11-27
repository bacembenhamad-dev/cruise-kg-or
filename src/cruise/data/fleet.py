"""Ship, ports, port constraints and itinerary loaders."""

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml

from cruise.data.seed_files import (
    SEED_DIR,
    STATUSES,
    SeedError,
    read_seed_csv,
    require_known_sources,
)

CONSTRAINT_TYPES = frozenset({"max_loa_m", "max_draft_m", "depth_m", "max_pax", "ships_per_day"})
ITINERARY_FILE = "itinerary_meraviglia_2026-07-20.csv"


@dataclass(frozen=True)
class Ship:
    """Reference vessel particulars."""

    imo: int
    name: str
    loa_m: float
    beam_m: float
    draft_m: float
    gt: int
    pax_double: int
    pax_max: int
    v_service_kn: float
    v_max_kn: float
    egcs: bool
    shore_power: bool
    source_id: str
    other_source_ids: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class PortCall:
    """One call of the itinerary; hours are counted from the first departure (T0)."""

    seq: int
    port_id: str
    arr_h: float | None
    dep_h: float | None


def _bool_column(df: pd.DataFrame, col: str, context: str) -> pd.Series:
    values = df[col].str.strip().str.lower()
    bad = sorted(set(values) - {"true", "false"})
    if bad:
        raise SeedError(f"{context}: column {col} must be true/false, got {bad}")
    return values == "true"


def load_ship(seed_dir: Path = SEED_DIR) -> Ship:
    """Load seed/ship.yaml."""
    with (Path(seed_dir) / "ship.yaml").open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    raw["other_source_ids"] = tuple(raw.get("other_source_ids") or ())
    require_known_sources([raw["source_id"], *raw["other_source_ids"]], seed_dir, "ship.yaml")
    return Ship(**raw)


def load_ports(seed_dir: Path = SEED_DIR) -> pd.DataFrame:
    """Load seed/ports.csv with typed columns (eu, tender_only as bool; lat, lon as float)."""
    df = read_seed_csv(Path(seed_dir) / "ports.csv")
    refs = [*df["source_id"], *[s for s in df["tender_source_id"] if s]]
    require_known_sources(refs, seed_dir, "ports.csv")
    if not df["id"].is_unique:
        raise SeedError(f"ports.csv: duplicate ids {sorted(df.loc[df['id'].duplicated(), 'id'])}")
    df["eu"] = _bool_column(df, "eu", "ports.csv")
    df["tender_only"] = _bool_column(df, "tender_only", "ports.csv")
    df[["lat", "lon"]] = df[["lat", "lon"]].astype(float)
    return df


def load_port_constraints(seed_dir: Path = SEED_DIR) -> pd.DataFrame:
    """Load seed/port_constraints.csv: several rows per (port, type), at most one per source."""
    df = read_seed_csv(Path(seed_dir) / "port_constraints.csv")
    require_known_sources(df["source_id"], seed_dir, "port_constraints.csv")
    unknown_ports = sorted(set(df["port_id"]) - set(load_ports(seed_dir)["id"]))
    bad_types = sorted(set(df["type"]) - CONSTRAINT_TYPES)
    bad_status = sorted(set(df["status"]) - STATUSES)
    for what, bad in (("port_id", unknown_ports), ("type", bad_types), ("status", bad_status)):
        if bad:
            raise SeedError(f"port_constraints.csv: unknown {what} {bad}")
    key = ["port_id", "type", "source_id"]
    dupes = df.loc[df.duplicated(key, keep=False), key].drop_duplicates().values.tolist()
    if dupes:
        raise SeedError(f"port_constraints.csv: one source gives two values for {dupes}")
    df["value"] = df["value"].astype(float)
    return df


def _hours(day: str, hhmm: str, utc_offset_h: float) -> float | None:
    """Local day/HH:MM to UTC hours since day 1, 00:00 UTC."""
    if not hhmm:
        return None
    hh, mm = hhmm.split(":")
    return (int(day) - 1) * 24 + int(hh) + int(mm) / 60 - utc_offset_h


def load_itinerary(seed_dir: Path = SEED_DIR, name: str = ITINERARY_FILE) -> list[PortCall]:
    """Load an itinerary CSV as UTC hours from T0.

    Columns: seq, port_id, day, arr, dep, source_id, and optionally dep_day (blank = day, for
    calls that end after midnight) and utc_offset_h (local time of the published schedule;
    missing = 0). T0 is the departure of the first call.

    Raises:
        SeedError: if times do not strictly increase.
    """
    df = read_seed_csv(Path(seed_dir) / name)
    require_known_sources(df["source_id"], seed_dir, name)
    for col, default in (("dep_day", ""), ("utc_offset_h", "0")):
        if col not in df.columns:
            df[col] = default
    df["dep_day"] = df["dep_day"].where(df["dep_day"] != "", df["day"])
    rows = df.sort_values("seq", key=lambda s: s.astype(int)).itertuples(index=False)
    raw = [
        (
            int(r.seq),
            r.port_id,
            _hours(r.day, r.arr, float(r.utc_offset_h)),
            _hours(r.dep_day, r.dep, float(r.utc_offset_h)),
        )
        for r in rows
    ]
    t0 = raw[0][3]
    if t0 is None:
        raise SeedError(f"{name}: the first call needs a departure time")
    calls = [
        PortCall(seq, pid, None if a is None else a - t0, None if d is None else d - t0)
        for seq, pid, a, d in raw
    ]
    last = None
    for c in calls:
        for t in (c.arr_h, c.dep_h):
            if t is None:
                continue
            if last is not None and t <= last:
                raise SeedError(f"{name}: time at seq {c.seq} ({c.port_id}) does not increase")
            last = t
    return calls
