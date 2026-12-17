"""Epistemic status of parameters and KPIs: vérifié / calculé / hypothèse (decision D7)."""

from collections.abc import Iterable

import pandas as pd

from cruise.data.seed_files import Param
from cruise.models.runs import TOTAL_LABELS

STATUS_ORDER = ("verified", "calculated", "assumed")
STATUS_LABELS = {"verified": "vérifié", "calculated": "calculé", "assumed": "hypothèse"}
STATUS_COLORS = {"verified": "green", "calculated": "blue", "assumed": "orange"}

_FUEL = ("k_prop", "n_exp", "p_hotel_mw", "sfoc_t_per_mwh")
_CO2 = (*_FUEL, "cf_hfo", "cf_lfo", "cf_mgo")
_FUEL_EUR = (*_FUEL, "price_ifo380_usd", "price_vlsfo_usd", "price_mgo_usd", "usd_per_eur")
_ETS_EUR = (*_CO2, "eua_eur")
KPI_PARAMS: dict[str, tuple[str, ...]] = {
    "nm": (),
    "fuel_t": _FUEL,
    "co2_t": _CO2,
    "fuel_eur": _FUEL_EUR,
    "ets_eur": _ETS_EUR,
    "total_eur": tuple(dict.fromkeys((*_FUEL_EUR, *_ETS_EUR, "shore_value_eur_per_h"))),
    "ashore_h": ("window_tol_h", "v_min_kn"),
    "exposure_h": ("h_comf_m",),
    "max_hs_m": ("h_safe_m", "w_safe_kn"),
}

PARAMETER_COLUMNS = [
    "Paramètre",
    "Valeur",
    "Unité",
    "Statut",
    "Incertitude",
    "Source",
    "Date de référence",
]
KPI_PROVENANCE_COLUMNS = [
    "Indicateur",
    "Statut",
    "Paramètre",
    "Valeur",
    "Unité",
    "Statut du paramètre",
    "Source",
]


def weakest(statuses: Iterable[str]) -> str:
    """The least certain status (verified < calculated < assumed).

    Raises:
        ValueError: on a status outside STATUS_ORDER, or no status at all.
    """
    ranks = []
    for s in statuses:
        if s not in STATUS_ORDER:
            raise ValueError(f"unknown status {s!r}, expected one of {STATUS_ORDER}")
        ranks.append(STATUS_ORDER.index(s))
    if not ranks:
        raise ValueError("no status given")
    return STATUS_ORDER[max(ranks)]


def kpi_status(kpi: str, params: dict[str, Param]) -> str:
    """A model KPI is at best calculated, and no surer than the parameters it depends on."""
    return weakest(["calculated", *(params[p].status for p in KPI_PARAMS[kpi])])


def _titles(sources: pd.DataFrame) -> dict[str, str]:
    return dict(zip(sources["id"], sources["title"], strict=True))


def parameter_table(params: dict[str, Param], sources: pd.DataFrame) -> pd.DataFrame:
    """Every model parameter with its French status label and its source's title."""
    title = _titles(sources)
    rows = [
        (
            p.name,
            p.value,
            p.unit,
            STATUS_LABELS[p.status],
            p.uncertainty,
            title[p.source_id],
            p.reference_date,
        )
        for p in params.values()
    ]
    return pd.DataFrame(rows, columns=PARAMETER_COLUMNS)


def kpi_provenance(params: dict[str, Param], sources: pd.DataFrame) -> pd.DataFrame:
    """One row per (KPI, parameter it depends on): the KPI's status and the parameter's."""
    title = _titles(sources)
    rows = [
        (
            TOTAL_LABELS[kpi],
            STATUS_LABELS[kpi_status(kpi, params)],
            p.name,
            p.value,
            p.unit,
            STATUS_LABELS[p.status],
            title[p.source_id],
        )
        for kpi, names in KPI_PARAMS.items()
        for p in (params[n] for n in names)
    ]
    return pd.DataFrame(rows, columns=KPI_PROVENANCE_COLUMNS)
