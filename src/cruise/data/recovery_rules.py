"""M3 recovery rules: seed/recovery.yaml maps each situation to ranked measures and model edits."""

from dataclasses import dataclass
from pathlib import Path

import yaml

from cruise.data.seed_files import SEED_DIR, SeedError

MODEL_EDITS = ("keep", "shift_call", "shorten_stay", "skip_call", "substitute_call", "swap_calls")
SITUATION_IDS = ("STORM_LEG", "PORT_CLOSED", "DRAFT_CONFLICT")
RECOVERY_FILE = "recovery.yaml"


@dataclass(frozen=True)
class MeasureRule:
    """A recovery action and the edit it applies to the schedule model."""

    id: str
    action: str
    model_edit: str


@dataclass(frozen=True)
class SituationRule:
    """A disruption, with its recommended measures in preference order."""

    id: str
    name: str
    trigger: str
    measures: tuple[str, ...]


def _unique(ids: list[str], what: str) -> None:
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise SeedError(f"{RECOVERY_FILE}: duplicate {what} ids {dup}")


def load_recovery_rules(
    seed_dir: Path = SEED_DIR,
) -> tuple[tuple[SituationRule, ...], tuple[MeasureRule, ...]]:
    """Load and validate seed/recovery.yaml.

    Returns:
        (situations, measures) in file order.

    Raises:
        SeedError: on a missing file or key, a duplicate id, a model edit outside MODEL_EDITS,
            a situation set different from SITUATION_IDS, or a measure no measure rule defines.
    """
    path = Path(seed_dir) / RECOVERY_FILE
    if not path.exists():
        raise SeedError(f"missing seed file: {path}")
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    try:
        measures = tuple(MeasureRule(**m) for m in raw["measures"])
        situations = tuple(
            SituationRule(**{**s, "measures": tuple(s["measures"])}) for s in raw["situations"]
        )
    except (KeyError, TypeError) as e:
        raise SeedError(f"{RECOVERY_FILE}: malformed ({e!r})") from e
    _unique([m.id for m in measures], "measure")
    _unique([s.id for s in situations], "situation")
    bad = sorted({m.model_edit for m in measures} - set(MODEL_EDITS))
    if bad:
        raise SeedError(f"{RECOVERY_FILE}: unknown model_edit {bad}, expected from {MODEL_EDITS}")
    if {s.id for s in situations} != set(SITUATION_IDS):
        raise SeedError(f"{RECOVERY_FILE}: situations must be exactly {SITUATION_IDS}")
    known = {m.id for m in measures}
    for s in situations:
        if not s.measures:
            raise SeedError(f"{RECOVERY_FILE}: situation {s.id} has no measures")
        dangling = sorted(set(s.measures) - known)
        if dangling:
            raise SeedError(f"{RECOVERY_FILE}: situation {s.id} cites unknown measures {dangling}")
    return situations, measures
