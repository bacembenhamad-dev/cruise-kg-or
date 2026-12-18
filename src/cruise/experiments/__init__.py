"""Validation experiments E0–E6 (`make experiments`): modules `e<N>` expose `run(env)`."""

from collections.abc import Callable
from importlib import import_module

from cruise.experiments.common import Env, ExperimentResult

EXPERIMENTS: tuple[str, ...] = ("E0", "E1", "E2", "E3", "E4", "E5", "E6")


def runner(name: str) -> Callable[[Env], ExperimentResult]:
    """The `run` function of experiment `name`, imported lazily from `cruise.experiments.e<N>`."""
    return import_module(f"cruise.experiments.{name.lower()}").run
