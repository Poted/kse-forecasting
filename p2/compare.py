"""Porównanie wersji cech LightGBM w walidacji kroczącej (poprawka 1, decyzja 28.12.2026).

Obie wersje liczone na tym samym zbiorze (`features.build_dataset`), tych samych blokach
miesięcznych i parametrach — różnią się tylko listą cech (`features.FEATURE_SETS`).

Warunek przyjęcia wersji 2 (`context/00_fundament.md` sekcja 5, 28.12):
- MAE całości nie gorszy niż w wersji 1,
- w okresach 15.11–31.12 (wszystkie lata razem): MAE i |bias| mniejsze,
- w dobach, których cechy obejmują dobę świąteczną: MAE i |bias| mniejsze.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from p2 import backtest, features

SEASON_START = (11, 15)  # 15.11
SEASON_END = (12, 31)
PSE = "net_demand_pse"


@dataclass
class Comparison:
    forecasts: pd.DataFrame  # target_date, hour_utc, hour_local, y, net_demand_pse, v1, v2
    table: pd.DataFrame  # okres × (MAE, bias) dla v1, v2, PSE
    checks: pd.DataFrame  # wariant, warunek, v1, wynik, spełniony
    importance: pd.Series  # ważność cech v2 (gain, model końcowy)

    def accepted_variant(self, variant: str) -> bool:
        return bool(self.checks.loc[self.checks["wariant"] == variant, "spełniony"].all())

    @property
    def accepted(self) -> bool:
        """Warunek przyjęcia dotyczy wersji 2 (decyzja 28.12); warianty składowe — informacyjnie."""
        return self.accepted_variant("v2")


def in_season(days: pd.Series) -> pd.Series:
    """Doby docelowe z okresu 15.11–31.12 (każdego roku)."""
    td = pd.to_datetime(days)
    md = td.dt.month * 100 + td.dt.day
    return (md >= SEASON_START[0] * 100 + SEASON_START[1]) & (
        md <= SEASON_END[0] * 100 + SEASON_END[1]
    )


def holiday_affected(data: pd.DataFrame) -> pd.Series:
    """Doby docelowe, w których opóźnienia v2 różnią się od v1 (okno obejmuje dobę świąteczną)."""
    pairs = [
        ("net_lag7", "net_lag7_adj"),
        ("net_lag14", "net_lag14_adj"),
        ("net_mean7", "net_mean7_adj"),
    ]
    diff = pd.Series(False, index=data.index)
    for a, b in pairs:
        diff |= ~np.isclose(data[a], data[b], equal_nan=True)
    return diff.groupby(data["target_date"]).transform("any")


def _mae_bias(fc: pd.DataFrame, col: str) -> tuple[float, float]:
    err = fc[col] - fc["y"]
    return float(err.abs().mean()), float(err.mean())


def periods(fc: pd.DataFrame) -> dict[str, pd.DataFrame]:
    td = pd.to_datetime(fc["target_date"])
    out = {"całość": fc}
    for year in sorted(td.dt.year.unique()):
        out[str(year)] = fc[td.dt.year == year]
    season = in_season(fc["target_date"])
    for year in sorted(td[season].dt.year.unique()):
        out[f"15.11–31.12.{year}"] = fc[season & (td.dt.year == year)]
    out["15.11–31.12 (razem)"] = fc[season]
    out["doby ze świętem w opóźnieniach"] = fc[fc["holiday_affected"]]
    return {k: v for k, v in out.items() if not v.empty}


def metrics_table(fc: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for name, part in periods(fc).items():
        row = {"godzin": len(part)}
        for col in [*features.FEATURE_SETS, PSE]:
            label = "PSE" if col == PSE else col
            row[f"MAE {label}"], row[f"bias {label}"] = _mae_bias(part, col)
        rows[name] = row
    return pd.DataFrame(rows).T


def acceptance(table: pd.DataFrame, variants: list[str] | None = None) -> pd.DataFrame:
    """Warunek przyjęcia (decyzja 28.12) dla każdego wariantu względem v1."""
    variants = variants or [v for v in features.FEATURE_SETS if v != "v1"]
    rows = [("MAE całość: wariant ≤ v1", "całość", "MAE", lambda a, b: b <= a)]
    for period in ("15.11–31.12 (razem)", "doby ze świętem w opóźnieniach"):
        rows += [
            (f"MAE {period}: wariant < v1", period, "MAE", lambda a, b: b < a),
            (f"|bias| {period}: wariant < v1", period, "bias", lambda a, b: abs(b) < abs(a)),
        ]
    out = []
    for variant in variants:
        if f"MAE {variant}" not in table.columns:
            continue
        for label, period, metric, ok in rows:
            if period not in table.index:
                continue
            a, b = table.loc[period, f"{metric} v1"], table.loc[period, f"{metric} {variant}"]
            out.append(
                {"wariant": variant, "warunek": label, "v1": a, "wynik": b, "spełniony": ok(a, b)}
            )
    return pd.DataFrame(out)


def run(
    actual: pd.DataFrame,
    weather: pd.DataFrame,
    pse: pd.DataFrame,
    first_test: date = backtest.FIRST_TEST_TARGET,
    last_test: date | None = None,
) -> Comparison:
    last_test = last_test or backtest.last_complete_day(actual)
    data = features.build_dataset(actual, weather, backtest.FIRST_TRAIN_TARGET, last_test)
    results = {
        name: backtest.run_backtest(
            actual, weather, pse, first_test, last_test, feats=feats, data=data, retrain="monthly"
        )
        for name, feats in features.FEATURE_SETS.items()
    }
    fc = results["v1"].forecasts[["target_date", "hour_utc", "hour_local", "y", PSE]].copy()
    for name, res in results.items():
        fc[name] = res.forecasts["lightgbm"].to_numpy()
    affected = holiday_affected(data).groupby(data["target_date"]).first()
    fc["holiday_affected"] = fc["target_date"].map(affected).fillna(False).astype(bool)
    fc = fc.dropna(subset=["y", PSE, *features.FEATURE_SETS])
    table = metrics_table(fc)
    return Comparison(fc, table, acceptance(table), results["v2"].importance)


def daily_table(fc: pd.DataFrame, days: int = 60) -> pd.DataFrame:
    """Bias dzienny v1, v2 i PSE dla ostatnich `days` dób (okres prognoz operacyjnych)."""
    last = fc["target_date"].max()
    part = fc[fc["target_date"] > last - pd.Timedelta(days=days)]
    err = {c: part[c] - part["y"] for c in ("v1", "v2", PSE)}
    out = pd.DataFrame({f"bias {k if k != PSE else 'PSE'}": v for k, v in err.items()})
    return out.groupby(part["target_date"]).mean()


def _fmt(v) -> str:
    if isinstance(v, (bool, np.bool_)):
        return "tak" if v else "nie"
    if pd.isna(v):
        return "—"
    return f"{v:,.0f}".replace(",", " ")


def markdown(cmp: Comparison) -> str:
    cols = list(cmp.table.columns)
    lines = [
        "# Poprawka 1 P2 — porównanie wersji cech LightGBM",
        "",
        "Wygenerowano: `uv run kse-p2 compare`. Walidacja krocząca (bloki miesięczne), te same",
        "dane i parametry; v1 = cechy `p2-v1.0`, v2 = opóźnienia bez dób świątecznych +",
        "odchylenie temperatury (`temp_day_mean`, `temp_anom7`). Wartości w MW;",
        "bias = prognoza − wykonanie.",
        "",
        "## Metryki",
        "",
        "| okres | " + " | ".join(cols) + " |",
        "|---" * (len(cols) + 1) + "|",
    ]
    for idx, row in cmp.table.iterrows():
        lines.append(f"| {idx} | " + " | ".join(_fmt(row[c]) for c in cols) + " |")
    lines += [
        "",
        "## Warunek przyjęcia (decyzja 28.12)",
        "",
        "Rozstrzyga wersja v2; warianty składowe (same święta, sama temperatura) — informacyjnie.",
        "",
        "| wariant | warunek | v1 | wariant | spełniony |",
        "|---|---|---|---|---|",
    ]
    for _, r in cmp.checks.iterrows():
        cells = [r["wariant"], r["warunek"], _fmt(r["v1"]), _fmt(r["wynik"]), _fmt(r["spełniony"])]
        lines.append("| " + " | ".join(cells) + " |")
    verdict = "**przyjęta**" if cmp.accepted else "**nieprzyjęta** (model zostaje w wersji 1)"
    lines += ["", f"Wersja 2: {verdict}."]
    for variant in cmp.checks["wariant"].unique():
        if variant != "v2":
            ok = "spełnia" if cmp.accepted_variant(variant) else "nie spełnia"
            lines.append(f"Wariant {variant}: {ok} warunku.")
    lines.append("")
    daily = daily_table(cmp.forecasts)
    lines += [
        "## Bias dzienny — ostatnie 60 dób",
        "",
        "| doba | " + " | ".join(daily.columns) + " |",
    ]
    lines.append("|---" * (len(daily.columns) + 1) + "|")
    for day, row in daily.iterrows():
        lines.append(f"| {day} | " + " | ".join(_fmt(v) for v in row) + " |")
    lines += ["", "## Ważność cech v2 (gain, model końcowy)", ""]
    lines += ["| cecha | udział |", "|---|---|"]
    share = cmp.importance / cmp.importance.sum()
    lines += [f"| `{k}` | {v:.1%} |" for k, v in share.items()]
    return "\n".join(lines) + "\n"
