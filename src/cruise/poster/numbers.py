"""Every number the poster prints from the experiments, read from `outputs/experiments/*.csv`."""

import math
import re
from pathlib import Path

import pandas as pd

from cruise.app.texts import fr_num as _fr_num

DASH = "—"
EUA_LOW = 0.0  # EUA prices (€/t) of the two E4 totals on the poster
EUA_HIGH = 150.0
GAIN_KEYS: dict[str, str] = {
    "e1_gain_calm": "calm",
    "e1_gain_jul_2025": "jul_2025",
    "e1_gain_mistral_2025_03": "mistral_2025_03",
}
VERTEX_TOL_H = 1e-6
HALF_PHI = 0.5  # ETS share of the legs to and from Tunisia (E4 hypothesis: they speed up)
FASTER_TOL_KN = 0.005  # a speed change below this does not show at 2 decimals
# E5 `Détail` of the uniform-φ row: « regret : 10.74 € » (sign, digits, spaces, one decimal mark)
REGRET_RE = re.compile(r"regret\s*:\s*([-\u2212]?\d[\d\s\u202f\u00a0]*(?:[.,]\d+)?)")


class PosterInputError(Exception):
    """A poster input is missing; the message is one French line naming it."""


def fr_num(x: float, digits: int) -> str:
    """French number: U+202F thousands, decimal comma, U+2212 minus, NaN as « — »."""
    return _fr_num(float(x), digits).replace("-", "\u2212")


def read_input(exp_dir: Path, name: str) -> pd.DataFrame:
    """Read one experiment CSV.

    Raises:
        PosterInputError: if the file does not exist.
    """
    path = Path(exp_dir) / name
    if not path.exists():
        raise PosterInputError(f"fichier manquant : {path} — lancez make experiments")
    return pd.read_csv(path, encoding="utf-8")


def _float(v: object) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return math.nan


def _cell(df: pd.DataFrame, col: str, mask: pd.Series | None = None) -> float:
    """First value of `col` (in the rows of `mask`) as a float; NaN when absent or empty."""
    if col not in df.columns:
        return math.nan
    values = df.loc[mask, col] if mask is not None else df[col]
    return _float(values.iloc[0]) if len(values) else math.nan


def _row(df: pd.DataFrame, col: str, value: str) -> pd.Series:
    if col not in df.columns:
        return pd.Series(False, index=df.index)
    return df[col].astype(str) == value


def _true(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower() == "true"


def _num(x: float, digits: int, unit: str = "") -> str:
    if math.isnan(x):
        return DASH
    return fr_num(x, digits) + (f" {unit}" if unit else "")


def _ratio(df: pd.DataFrame, col: str) -> str:
    if col not in df.columns or df.empty:
        return DASH
    return f"{int(_true(df[col]).sum())} / {len(df)}"


def _extreme(df: pd.DataFrame, col: str, how: str) -> float:
    if col not in df.columns:
        return math.nan
    values = pd.to_numeric(df[col], errors="coerce").dropna()
    if values.empty:
        return math.nan
    return float(values.max() if how == "max" else values.min())


def _text(df: pd.DataFrame, col: str) -> str:
    if col not in df.columns or df.empty:
        return DASH
    v = df[col].iloc[0]
    return DASH if pd.isna(v) or not str(v).strip() else str(v).strip()


def _regret(summary: pd.DataFrame, phi: pd.Series) -> str:
    """Decision regret of the uniform-φ ablation, from its `Détail` (« regret : 10.74 € »)."""
    if "Détail" not in summary.columns or not phi.any():
        return DASH
    m = REGRET_RE.search(str(summary.loc[phi, "Détail"].iloc[0]))
    if not m:
        return DASH
    s = re.sub(r"[\s\u202f\u00a0]", "", m[1]).replace("\u2212", "-").replace(",", ".")
    return _num(_float(s), 2, "€")


def _status_at(sweep: pd.DataFrame, h_max: float | None) -> str:
    """« faisable » / « infaisable » for the E3 sweep row at `h_max`; « — » when absent."""
    col, status = "Hs max autorisée (m)", "Statut"
    if h_max is None or col not in sweep.columns or status not in sweep.columns:
        return DASH
    rows = sweep[(pd.to_numeric(sweep[col], errors="coerce") - h_max).abs() < 1e-9]
    if rows.empty or pd.isna(rows[status].iloc[0]):
        return DASH
    return "faisable" if str(rows[status].iloc[0]).strip() == "faisable" else "infaisable"


def _half_legs_faster(speeds: pd.DataFrame) -> str:
    """« k / n »: of the n legs with φ = 0.5, k sail faster at EUA_HIGH than at EUA_LOW."""
    cols = ["EUA (€/t)", "Leg", "φ ETS", "Vitesse (kn)"]
    if any(c not in speeds.columns for c in cols):
        return DASH
    df = speeds.assign(
        eua=pd.to_numeric(speeds[cols[0]], errors="coerce"),
        phi=pd.to_numeric(speeds[cols[2]], errors="coerce"),
        v=pd.to_numeric(speeds[cols[3]], errors="coerce"),
    )
    half = df[(df["phi"] - HALF_PHI).abs() < 1e-9]
    lo = half[(half["eua"] - EUA_LOW).abs() < 1e-9].set_index("Leg")["v"]
    hi = half[(half["eua"] - EUA_HIGH).abs() < 1e-9].set_index("Leg")["v"]
    legs = lo.index.intersection(hi.index)
    if legs.empty:
        return DASH
    faster = int(((hi[legs] - lo[legs]) > FASTER_TOL_KN).sum())
    return f"{faster} / {len(legs)}"


def _half_legs_still(speeds: pd.DataFrame) -> str:
    """Legs with φ = 0.5 whose speed is the same at EUA_LOW and EUA_HIGH, or "" when none."""
    cols = ["EUA (€/t)", "Leg", "φ ETS", "Vitesse (kn)"]
    if any(c not in speeds.columns for c in cols):
        return ""
    half = speeds[(pd.to_numeric(speeds[cols[2]], errors="coerce") - HALF_PHI).abs() < 1e-9]
    still = [
        str(leg)
        for leg, g in half.groupby("Leg", sort=False)
        if g[cols[3]].max() - g[cols[3]].min() <= FASTER_TOL_KN
    ]
    return ", ".join(still)


def _shore_change(shore: pd.DataFrame) -> tuple[str, str, str]:
    """E6 shore values (€/h): the last with the first row's M3 choice, the first with another
    choice and that choice; « — » for the last two when the choice never changes."""
    w, choice = "Valeur d'une heure à terre (€/h)", "Option choisie (M3)"
    if w not in shore.columns or choice not in shore.columns:
        return DASH, DASH, DASH
    df = shore.dropna(subset=[choice]).sort_values(w)
    if df.empty:
        return DASH, DASH, DASH
    changed = df[df[choice] != df[choice].iloc[0]]
    if changed.empty:
        return _num(_float(df[w].iloc[-1]), 0, "€"), DASH, DASH
    first = changed.iloc[0]
    same = df[df[w] < first[w]]
    return _num(_float(same[w].iloc[-1]), 0, "€"), _num(_float(first[w]), 0, "€"), first[choice]


def _lp2d(df: pd.DataFrame) -> tuple[str, str]:
    """Vertex count of the Ch2 slice and whether the M2 optimum is one of the vertices."""
    cols = ["Point", "t entrant (h)", "t sortant (h)"]
    if any(c not in df.columns for c in cols):
        return DASH, DASH
    vertices = df[df["Point"].astype(str).str.startswith("Sommet")]
    opt = df[df["Point"].astype(str) == "Optimum M2"]
    if vertices.empty:
        return DASH, DASH
    if opt.empty:
        return str(len(vertices)), DASH
    t_in, t_out = _float(opt[cols[1]].iloc[0]), _float(opt[cols[2]].iloc[0])
    at_vertex = (
        ((vertices[cols[1]] - t_in).abs() < VERTEX_TOL_H)
        & ((vertices[cols[2]] - t_out).abs() < VERTEX_TOL_H)
    ).any()
    return str(len(vertices)), "oui" if at_vertex else "non"


def poster_numbers(exp_dir: Path, h_safe_m: float | None = None) -> dict[str, str]:
    """Formatted poster values keyed by name; « — » for a missing row or value.

    `h_safe_m` (seed H_safe) selects the E3 sweep row that says whether the published
    itinerary stays feasible without a recovery measure (`e3_published_at_h_safe`).

    Raises:
        PosterInputError: if one of the experiment CSVs is missing.
    """
    t = {
        stem: read_input(exp_dir, f"{stem}.csv")
        for stem in (
            "e0_legs",
            "e1_totals",
            "e1_arrival_calm",
            "e1_published_safety",
            "e2_bracket",
            "e2_lp2d",
            "e3_choice",
            "e3_options",
            "e3_h_max_sweep",
            "e4_totals_calm",
            "e4_speeds_calm",
            "e5_summary",
            "e5_ports",
            "e6_sensitivity",
            "e6_shore_value",
        )
    }
    n: dict[str, str] = {"e0_legs_ok": _ratio(t["e0_legs"], "Dans ±8 %")}

    totals = t["e1_totals"]
    for key, scenario in GAIN_KEYS.items():
        mask = (
            _row(totals, "Scénario", scenario)
            & _row(totals, "Plan", "M2")
            & _row(totals, "Statut", "ok")
        )
        n[key] = _num(_cell(totals, "Écart total (%)", mask), 2, "%")

    calm = _row(totals, "Scénario", "calm")
    fuel_pub, fuel_m2 = (
        _cell(totals, "Carburant (t)", calm & _row(totals, "Plan", p)) for p in ("Publié", "M2")
    )
    n["e1_fuel_calm"] = _num(100.0 * (fuel_m2 - fuel_pub) / fuel_pub, 2, "%")
    arrival = t["e1_arrival_calm"]
    n["e1_t_end"] = _num(_cell(arrival, "Arrivée finale (h)"), 1, "h")
    for key, how in (("e1_arrival_small", "max"), ("e1_arrival_large", "min")):
        n[key] = _num(_extreme(arrival, "Écart total (%)", how), 2, "%")

    safety = t["e1_published_safety"]
    n["e1_pub_hs_max"] = _num(_extreme(safety, "Hs max (m)", "max"), 2, "m")
    n["e1_pub_in_limits"] = _ratio(safety, "Dans les limites")

    bracket = t["e2_bracket"]
    if "Encadrement vérifié" in bracket.columns and not bracket.empty:
        ok = _true(bracket["Encadrement vérifié"]).all()
        n["e2_bracket_ok"] = "vérifié" if ok else "non vérifié"
        n["e2_rows"] = str(len(bracket))
    else:
        n["e2_bracket_ok"] = n["e2_rows"] = DASH
    n["e2_lp2d_vertices"], n["e2_lp2d_opt_vertex"] = _lp2d(t["e2_lp2d"])

    choice = t["e3_choice"]
    n["e3_measure"] = _text(choice, "Mesure choisie")
    n["e3_hs_max"] = _num(_cell(choice, "Hs max (m)"), 2)
    n["e3_delay_max"] = _num(_cell(choice, "Retard max (h)"), 2)
    exposure = _cell(choice, "Exposition (h)")
    n["e3_exposure"] = _num(exposure, 1)
    most = _extreme(t["e3_options"], "Exposition (h)", "max")
    n["e3_most_exposed"] = "oui" if exposure >= most - 1e-6 else "non"
    n["e3_published_at_h_safe"] = _status_at(t["e3_h_max_sweep"], h_safe_m)

    eua = t["e4_totals_calm"]
    prices = pd.to_numeric(
        eua.get("EUA (€/t)", pd.Series(math.nan, index=eua.index)), errors="coerce"
    )
    for key, price in (("e4_total_eua_0", EUA_LOW), ("e4_total_eua_150", EUA_HIGH)):
        n[key] = _num(_cell(eua, "Coût total (€)", (prices - price).abs() < 1e-9), 0, "€")
    n["e4_half_legs_faster"] = _half_legs_faster(t["e4_speeds_calm"])

    n["e4_half_legs_still"] = _half_legs_still(t["e4_speeds_calm"])

    summary = t["e5_summary"]
    zones = _row(summary, "Ablation", "Zones")
    n["e5_violations"] = _num(_cell(summary, "Violations", zones), 0)
    n["e5_net_alerts"] = _num(_cell(summary, "Alertes manquées nettes", zones), 0)
    phi = _row(summary, "Ablation", "φ ETS uniforme")
    n["e5_ets_error"] = _num(_cell(summary, "Erreur de coût (€)", phi), 0, "€")
    n["e5_ets_regret"] = _regret(summary, phi)
    n["e5_incompatible"] = _ratio(t["e5_ports"], "Choix incompatible")

    sens = t["e6_sensitivity"]
    n["e6_tau_min"] = _num(_extreme(sens, "τ de Kendall", "min"), 2)
    n["e6_w_same"], n["e6_w_change"], n["e6_w_measure"] = _shore_change(t["e6_shore_value"])
    n["e6_rows"] = str(len(sens)) if not sens.empty else DASH
    return n
