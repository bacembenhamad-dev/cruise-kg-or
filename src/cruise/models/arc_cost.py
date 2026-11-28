"""M1 arc cost: fuel + ETS carbon + comfort, vectorised over arcs.

c_u = (p + EF*P_EUA*phi) * SFOC*k*rho_u*d_u*v^(n-1) + lambda_C*(d_u/v)*1[H_u > H_comf],
rho_u = 1 + kappa*H_u^2. Units: nm, kn, h, t, EUR.
"""

from dataclasses import dataclass

import numpy as np

from cruise.data.seed_files import Param

EGCS_MODES = ("hybrid", "open_loop")


@dataclass(frozen=True)
class CostModel:
    """Cost parameters for one scrubber mode.

    ``fuel_eur_per_t`` / ``cf_fuel`` are the base fuel (HSFO); the ``compliant_*`` pair is what is
    burnt inside an open-loop-ban zone (HSFO under hybrid, MGO under open_loop).
    """

    sfoc_t_per_mwh: float
    k_prop: float  # MW/kn^n
    n_exp: float
    kappa_per_m2: float
    lambda_comf_eur_per_h: float
    h_comf_m: float
    eua_eur: float  # EUR/tCO2
    fuel_eur_per_t: float
    cf_fuel: float  # tCO2/t
    compliant_eur_per_t: float
    cf_compliant: float


def cost_model(params: dict[str, Param], egcs_mode: str = "hybrid") -> CostModel:
    """Build the :class:`CostModel` from seed parameters; fuel prices are USD / ``usd_per_eur``."""
    if egcs_mode not in EGCS_MODES:
        raise ValueError(f"unknown scrubber mode {egcs_mode!r}; expected one of {EGCS_MODES}")
    fx = params["usd_per_eur"].value
    base_price = params["price_ifo380_usd"].value / fx
    cf_base = params["cf_hfo"].value
    if egcs_mode == "hybrid":
        comp_price, cf_comp = base_price, cf_base
    else:
        comp_price, cf_comp = params["price_mgo_usd"].value / fx, params["cf_mgo"].value
    return CostModel(
        sfoc_t_per_mwh=params["sfoc_t_per_mwh"].value,
        k_prop=params["k_prop"].value,
        n_exp=params["n_exp"].value,
        kappa_per_m2=params["kappa_wave_per_m2"].value,
        lambda_comf_eur_per_h=params["lambda_comf_eur_per_h"].value,
        h_comf_m=params["h_comf_m"].value,
        eua_eur=params["eua_eur"].value,
        fuel_eur_per_t=base_price,
        cf_fuel=cf_base,
        compliant_eur_per_t=comp_price,
        cf_compliant=cf_comp,
    )


def fuel_t(cm: CostModel, nm: np.ndarray, v_kn: float, hs: np.ndarray) -> np.ndarray:
    """Fuel burnt per arc in tonnes: SFOC*k*rho*nm*v^(n-1); rho = 1 where ``hs`` (m) is NaN."""
    hs = np.asarray(hs, dtype=float)
    rho = 1.0 + cm.kappa_per_m2 * np.where(np.isnan(hs), 0.0, hs) ** 2
    nm = np.asarray(nm, dtype=float)
    return cm.sfoc_t_per_mwh * cm.k_prop * rho * nm * v_kn ** (cm.n_exp - 1.0)


def co2_t(cm: CostModel, fuel: np.ndarray, compliant: np.ndarray) -> np.ndarray:
    """CO2 emitted per arc in tonnes; ``compliant`` arcs use the compliant fuel's factor."""
    return np.asarray(fuel, dtype=float) * np.where(compliant, cm.cf_compliant, cm.cf_fuel)


def arc_cost_eur(
    cm: CostModel,
    nm: np.ndarray,
    v_kn: float,
    hs: np.ndarray,
    ets_factor: float,
    compliant: np.ndarray,
) -> np.ndarray:
    """Arc cost in EUR: fuel + EU ETS carbon (``ets_factor`` in [0, 1]) + comfort penalty.

    The comfort term applies where ``hs`` > ``h_comf_m`` (strict; NaN gives none).
    """
    hs = np.asarray(hs, dtype=float)
    nm = np.asarray(nm, dtype=float)
    fuel = fuel_t(cm, nm, v_kn, hs)
    price = np.where(compliant, cm.compliant_eur_per_t, cm.fuel_eur_per_t)
    cf = np.where(compliant, cm.cf_compliant, cm.cf_fuel)
    with np.errstate(invalid="ignore"):
        rough = hs > cm.h_comf_m
    comfort = cm.lambda_comf_eur_per_h * (nm / v_kn) * rough
    return (price + cf * cm.eua_eur * ets_factor) * fuel + comfort
