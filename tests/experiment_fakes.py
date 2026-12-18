"""Test double of `cruise.experiments.common.Env`."""

from cruise.models.m2 import CruisePlan, M2Context


class FakeEnv:
    """`Env` over prepared contexts and plans keyed by (scenario, h); stored errors are raised."""

    def __init__(self, cfg: dict, contexts: dict, plans: dict, driver=None, h_safe: float = 5.0):
        self.cfg = cfg
        self.driver = driver
        self._contexts = contexts
        self._plans = plans
        self._h_safe = h_safe

    def context(self, scenario: str, h_max_m: float | None = None) -> M2Context:
        return self._contexts[(scenario, self._h_safe if h_max_m is None else h_max_m)]

    def plan(self, scenario: str, h_max_m: float | None = None) -> CruisePlan:
        out = self._plans[(scenario, self._h_safe if h_max_m is None else h_max_m)]
        if isinstance(out, Exception):
            raise out
        return out
