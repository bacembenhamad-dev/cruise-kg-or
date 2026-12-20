"""Shared plumbing of the experiments: result container, cached model environment, writers."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

import pandas as pd
import plotly.graph_objects as go
from neo4j import Driver

from cruise.kg import queries
from cruise.models import m2
from cruise.models.dijkstra import NoRoute
from cruise.models.m2 import CruisePlan, M2Context
from cruise.models.m2_lp import ScheduleCost, ScheduleInfeasible, evaluate_schedule
from cruise.weather.snapshot import SnapshotError

# What a plan may raise: no route, no feasible schedule, weather outside the snapshot window.
MODEL_FAILURES = (NoRoute, ScheduleInfeasible, SnapshotError)


@dataclass(frozen=True)
class ExperimentResult:
    """What one experiment produces: named tables, named figures and free-text notes."""

    name: str
    title: str
    tables: dict[str, pd.DataFrame]
    figures: dict[str, go.Figure] = field(default_factory=dict)
    notes: tuple[str, ...] = ()


class Env(Protocol):
    """What an experiment may use: the config, the driver and cached M1/M2 contexts and plans."""

    cfg: dict
    driver: Driver

    def context(self, scenario: str, h_max_m: float | None = None) -> M2Context:
        """The M2 context of `scenario` at `h_max_m` (None: the safe Hs limit)."""
        ...

    def plan(self, scenario: str, h_max_m: float | None = None) -> CruisePlan:
        """The M1 <-> M2 fixed point of `scenario` at `h_max_m` (None: the safe Hs limit)."""
        ...


class ExperimentEnv:
    """`Env` backed by the real models; contexts and plans are cached by (scenario, h)."""

    def __init__(self, cfg: dict, driver: Driver):
        from cruise.data.seed_files import load_parameters

        self.cfg = cfg
        self.driver = driver
        self._h_safe = float(load_parameters()["h_safe_m"].value)
        self._contexts: dict[tuple[str, float], M2Context] = {}
        self._plans: dict[tuple[str, float], CruisePlan | Exception] = {}

    def _key(self, scenario: str, h_max_m: float | None) -> tuple[str, float]:
        return scenario, self._h_safe if h_max_m is None else float(h_max_m)

    def context(self, scenario: str, h_max_m: float | None = None) -> M2Context:
        """The cached M2 context of `scenario` at `h_max_m` (None: `h_safe_m`)."""
        key = self._key(scenario, h_max_m)
        if key not in self._contexts:
            argv = [scenario, "--h-max", str(key[1])]
            self._contexts[key] = m2.m2_context(argv, "python -m cruise.experiments", "")
        return self._contexts[key]

    def plan(self, scenario: str, h_max_m: float | None = None) -> CruisePlan:
        """The cached plan; a failed plan is cached as its exception and re-raised."""
        key = self._key(scenario, h_max_m)
        if key not in self._plans:
            try:
                self._plans[key] = m2.plan_with(self.context(scenario, key[1]), key[1])
            except MODEL_FAILURES as exc:
                self._plans[key] = exc
        out = self._plans[key]
        if isinstance(out, Exception):
            raise out
        return out


def safe[T](fn: Callable[[], T]) -> tuple[T | None, str]:
    """`(fn(), "")`, or `(None, message)` on a `MODEL_FAILURES` error: no route, no feasible
    schedule, or weather outside the snapshot window."""
    try:
        return fn(), ""
    except MODEL_FAILURES as exc:
        return None, str(exc)


def rebuild_context(
    c: M2Context,
    driver: Driver,
    *,
    overrides: Mapping[str, float] | None = None,
    year: int | None = None,
) -> M2Context:
    """`c` with parameters `overrides` applied and the cost model, settings, ETS factors and
    stays rebuilt for `year` (default: the configured year) as `m2.m2_context` builds them.

    Raises:
        KeyError: when an override names an unknown parameter.
    """
    from cruise.data.fleet import load_ship
    from cruise.models.arc_cost import cost_model
    from cruise.models.economics import call_economics
    from cruise.models.legs import ets_by_leg
    from cruise.models.schedule import m2_settings

    over = dict(overrides or {})
    unknown = sorted(set(over) - set(c.params))
    if unknown:
        raise KeyError(f"unknown parameters: {unknown}")
    params = {k: replace(p, value=over[k]) if k in over else p for k, p in c.params.items()}
    itinerary = c.cfg["itinerary"]
    year = itinerary["year"] if year is None else year
    cm = cost_model(params, c.args.egcs)
    settings = m2_settings(params, c.cfg, load_ship())
    ets_df = queries.leg_ets_factors(driver, itinerary["id"], year)
    berths = queries.berth_rules(driver, itinerary["id"], year)
    return replace(
        c,
        params=params,
        cm=cm,
        settings=settings,
        ets=ets_by_leg(ets_df, c.legs),
        stays=call_economics(cm, berths, c.calls, settings.p_hotel_mw, settings.shore_power_ports),
    )


def check_overrides(names: Iterable[str]) -> None:
    """Raise ValueError naming every parameter in `names` absent from the seed parameters."""
    from cruise.data.seed_files import load_parameters

    unknown = sorted(set(names) - set(load_parameters()))
    if unknown:
        raise ValueError(", ".join(unknown))


def uniform_ets(c: M2Context, factor: float = 1.0) -> M2Context:
    """`c` with every leg's ETS factor and every stay's `ets_factor` set to `factor`."""
    return replace(
        c,
        ets=dict.fromkeys(c.ets, factor),
        stays=[replace(s, ets_factor=factor) for s in c.stays],
    )


def true_cost(plan: CruisePlan, c_true: M2Context) -> ScheduleCost:
    """`plan`'s schedule on its problem, with the ETS factors of `c_true`: each leg's from
    `c_true.ets[leg.seq]`, each stay's from the `c_true.stays` entry of the same `seq`."""
    phi = {s.seq: s.ets_factor for s in c_true.stays}
    prob = replace(
        plan.problem,
        legs=tuple(replace(leg, ets_factor=c_true.ets[leg.seq]) for leg in plan.problem.legs),
        stays=tuple(replace(s, ets_factor=phi[s.seq]) for s in plan.problem.stays),
    )
    return evaluate_schedule(prob, dep_h=plan.schedule.dep_h, arr_h=plan.schedule.arr_h)


def _cell(v: object, digits: int) -> str:
    if isinstance(v, list | tuple):
        return ", ".join(_cell(x, digits) for x in v)
    if v is None or (pd.api.types.is_scalar(v) and pd.isna(v)):
        return "—"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v).replace("|", "\\|")


def md_table(df: pd.DataFrame, digits: int = 2) -> str:
    """GitHub-flavoured Markdown table; floats get `digits` decimals, NaN/None show as `—`."""
    lines = [
        "| " + " | ".join(map(str, df.columns)) + " |",
        "|" + "---|" * len(df.columns),
    ]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(_cell(v, digits) for v in row) + " |")
    return "\n".join(lines)


def write_result(res: ExperimentResult, out_dir: Path, elapsed_s: float) -> list[Path]:
    """Replace this experiment's files in `out_dir`: CSV, HTML and JSON figures, `e<N>.md`."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = res.name.lower()
    for old in [*out_dir.glob(f"{stem}_*"), out_dir / f"{stem}.md"]:
        old.unlink(missing_ok=True)
    paths: list[Path] = []
    for key, df in res.tables.items():
        path = out_dir / f"{stem}_{key}.csv"
        df.to_csv(path, index=False)
        paths.append(path)
    for key, fig in res.figures.items():
        path = out_dir / f"{stem}_{key}.html"
        fig.write_html(path, include_plotlyjs=True, div_id=f"{stem}_{key}")
        paths.append(path)
        path = out_dir / f"{stem}_{key}.json"
        fig.write_json(path)
        paths.append(path)
    lines = [f"# {res.name} — {res.title}", "", f"Durée : {elapsed_s:.1f} s"]
    if res.notes:
        lines += ["", *(f"- {n}" for n in res.notes)]
    for key, df in res.tables.items():
        lines += ["", f"## {key}", "", md_table(df)]
    md = out_dir / f"{stem}.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    paths.append(md)
    return paths
