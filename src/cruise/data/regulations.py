"""Regulation registry and EU ETS coverage factors (spec §2.1)."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from cruise.data.seed_files import SEED_DIR, SeedError, require_known_sources

REGULATION_FILE = "regulations.yaml"


@dataclass(frozen=True)
class Regulation:
    """One rule; coverage_* and phase_in are set only for carbon schemes (EU ETS, FuelEU)."""

    id: str
    instrument: str
    kind: str
    binding: bool
    applies_to: list[str]
    source_id: str
    min_gt: int | None = None
    in_force_from: str | None = None
    coverage_intra: float | None = None
    coverage_extra: float | None = None
    coverage_berth_eu: float | None = None
    coverage_berth_non_eu: float | None = None
    phase_in: dict[int, float] = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    other_source_ids: list[str] = field(default_factory=list)


def load_regulations(seed_dir: Path = SEED_DIR) -> list[Regulation]:
    """Load seed/regulations.yaml, checking ids are unique and every source exists."""
    path = Path(seed_dir) / REGULATION_FILE
    if not path.exists():
        raise SeedError(f"missing seed file: {path}")
    with path.open(encoding="utf-8") as fh:
        regs = [Regulation(**raw) for raw in yaml.safe_load(fh)]
    ids = [r.id for r in regs]
    if len(set(ids)) != len(ids):
        raise SeedError(f"{REGULATION_FILE}: duplicate ids")
    refs = [s for r in regs for s in (r.source_id, *r.other_source_ids)]
    require_known_sources(refs, seed_dir, REGULATION_FILE)
    return regs


def _phase(year: int, reg: Regulation) -> float:
    """Phase-in share for `year`: 0 before the first year, last known value afterwards."""
    if not reg.phase_in:
        return 1.0
    known = [y for y in sorted(reg.phase_in) if y <= year]
    return reg.phase_in[known[-1]] if known else 0.0


def _coverage(value: float | None, reg: Regulation) -> float:
    if value is None:
        raise ValueError(f"regulation {reg.id} has no ETS coverage")
    return value


def ets_leg_factor(dep_eu: bool, arr_eu: bool, year: int, reg: Regulation) -> float:
    """Share of a voyage's emissions covered: 100 % intra-EU, 50 % EU <-> non-EU, x phase-in."""
    if dep_eu and arr_eu:
        cov = _coverage(reg.coverage_intra, reg)
    elif dep_eu or arr_eu:
        cov = _coverage(reg.coverage_extra, reg)
    else:
        cov = 0.0
    return cov * _phase(year, reg)


def ets_berth_factor(port_eu: bool, year: int, reg: Regulation) -> float:
    """Share of at-berth emissions covered: 100 % in an EU port, 0 % outside, x phase-in."""
    cov = reg.coverage_berth_eu if port_eu else reg.coverage_berth_non_eu
    return _coverage(cov, reg) * _phase(year, reg)
