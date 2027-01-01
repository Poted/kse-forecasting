"""Porównanie: douczanie miesięczne / codzienne / korekta z ostatnich błędów (poprawka 2).

Warianty (ustalone przed wynikami, `context/zadania/P2-poprawka-2.md`):
- `mies`     — walidacja P2.5: LightGBM douczany co miesiąc,
- `dzien`    — douczany codziennie (jak prognoza operacyjna); punkt odniesienia dla korekty,
- `korekta7` — `dzien` + korekta poziomu z błędów dób T−8…T−2 (rozstrzyga o przyjęciu),
- `korekta3` — `dzien` + korekta z dób T−4…T−2 (informacyjnie).

Warunek przyjęcia korekty (część P2; czwarty punkt — AP modelu cen ujemnych — liczy inż):
- MAE całości nie gorszy niż `dzien`,
- 15.11–31.12: MAE mniejszy w co najmniej 2 z 3 lat,
- średnia z |bias| okresów 15.11–31.12 liczona po latach — mniejsza.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from p2 import backtest, correction, features
from p2.compare import PSE, _fmt, _mae_bias, in_season

BASE = "dzien"
PRIMARY = "korekta7"
CORRECTIONS = {"korekta7": 7, "korekta3": 3}
VARIANTS = ["mies", BASE, *CORRECTIONS]
SEASON = "15.11–31.12"


@dataclass
class Comparison:
    forecasts: pd.DataFrame  # target_date, forecast_date, hour_utc, hour_local, y, PSE, warianty
    table: pd.DataFrame  # okres × (MAE, bias) wariantów i PSE
    checks: pd.DataFrame  # wariant, warunek, dzien, wynik, spełniony

    def accepted_variant(self, variant: str) -> bool:
        return bool(self.checks.loc[self.checks["wariant"] == variant, "spełniony"].all())

    @property
    def accepted(self) -> bool:
        return self.accepted_variant(PRIMARY)


def variants_frame(
    actual: pd.DataFrame,
    weather: pd.DataFrame,
    pse: pd.DataFrame,
    first_test: date = backtest.FIRST_TEST_TARGET,
    last_test: date | None = None,
) -> pd.DataFrame:
    """Prognozy wszystkich wariantów dla dób [first_test, last_test] (bez odrzucania braków)."""
    last_test = last_test or backtest.last_complete_day(actual)
    data = features.build_dataset(actual, weather, backtest.FIRST_TRAIN_TARGET, last_test)
    runs = {
        name: backtest.run_backtest(
            actual, weather, pse, first_test, last_test, data=data, retrain=retrain
        ).forecasts
        for name, retrain in (("mies", "monthly"), (BASE, "daily"))
    }
    fc = runs[BASE][["target_date", "forecast_date", "hour_utc", "hour_local", "y", PSE]].copy()
    for name, frame in runs.items():
        fc[name] = frame["lightgbm"].to_numpy()
    for name, window in CORRECTIONS.items():
        fc[name] = correction.corrected(fc, BASE, window)
    return fc


def season_years(fc: pd.DataFrame) -> dict[int, pd.DataFrame]:
    td = pd.to_datetime(fc["target_date"])
    season = in_season(fc["target_date"])
    return {int(y): fc[season & (td.dt.year == y)] for y in sorted(td[season].dt.year.unique())}


def periods(fc: pd.DataFrame) -> dict[str, pd.DataFrame]:
    td = pd.to_datetime(fc["target_date"])
    out = {"całość": fc}
    for year in sorted(td.dt.year.unique()):
        out[str(year)] = fc[td.dt.year == year]
    for year, part in season_years(fc).items():
        out[f"{SEASON}.{year}"] = part
    return {k: v for k, v in out.items() if not v.empty}


def metrics_table(fc: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for name, part in periods(fc).items():
        row = {"godzin": len(part)}
        for col in [*VARIANTS, PSE]:
            label = "PSE" if col == PSE else col
            row[f"MAE {label}"], row[f"bias {label}"] = _mae_bias(part, col)
        rows[name] = row
    return pd.DataFrame(rows).T


def acceptance(table: pd.DataFrame) -> pd.DataFrame:
    seasons = [i for i in table.index if i.startswith(SEASON)]
    out = []
    for variant in CORRECTIONS:
        base_mae, var_mae = (
            table.loc["całość", f"MAE {BASE}"],
            table.loc["całość", f"MAE {variant}"],
        )
        better = int(
            (table.loc[seasons, f"MAE {variant}"] < table.loc[seasons, f"MAE {BASE}"]).sum()
        )
        need = min(2, len(seasons))
        base_bias = float(table.loc[seasons, f"bias {BASE}"].abs().mean())
        var_bias = float(table.loc[seasons, f"bias {variant}"].abs().mean())
        rows = [
            ("MAE całość: wariant ≤ dzien", base_mae, var_mae, var_mae <= base_mae),
            (
                f"MAE {SEASON}: mniejszy w ≥ {need} z {len(seasons)} lat",
                need,
                better,
                better >= need,
            ),
            (
                f"średnia |bias| {SEASON} po latach: mniejsza",
                base_bias,
                var_bias,
                var_bias < base_bias,
            ),
        ]
        out += [
            {"wariant": variant, "warunek": w, BASE: a, "wynik": b, "spełniony": bool(ok)}
            for w, a, b, ok in rows
        ]
    return pd.DataFrame(out)


def evaluate(fc: pd.DataFrame) -> Comparison:
    fc = fc.dropna(subset=["y", PSE, *VARIANTS])
    table = metrics_table(fc)
    return Comparison(fc, table, acceptance(table))


def run(
    actual: pd.DataFrame,
    weather: pd.DataFrame,
    pse: pd.DataFrame,
    first_test: date = backtest.FIRST_TEST_TARGET,
    last_test: date | None = None,
) -> Comparison:
    return evaluate(variants_frame(actual, weather, pse, first_test, last_test))


def daily_table(fc: pd.DataFrame, days: int = 60) -> pd.DataFrame:
    """Bias dzienny wariantów i PSE dla ostatnich `days` dób."""
    last = fc["target_date"].max()
    part = fc[fc["target_date"] > last - pd.Timedelta(days=days)]
    out = pd.DataFrame(
        {f"bias {'PSE' if c == PSE else c}": part[c] - part["y"] for c in [*VARIANTS, PSE]}
    )
    return out.groupby(part["target_date"]).mean()


def markdown(cmp: Comparison) -> str:
    cols = list(cmp.table.columns)
    lines = [
        "# Poprawka 2 P2 — douczanie codzienne i korekta z ostatnich błędów",
        "",
        "Wygenerowano: `uv run kse-p2 compare --experiment korekta`. Walidacja krocząca, cechy v1.",
        "`mies` — douczanie co miesiąc (P2.5); `dzien` — codziennie (jak prognoza operacyjna);",
        "`korekta7` / `korekta3` — `dzien` minus średni błąd dobowy dób T−8…T−2 / T−4…T−2.",
        "Wartości w MW; bias = prognoza − wykonanie.",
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
        "## Warunek przyjęcia korekty — część P2 (decyzja 01.01.2027)",
        "",
        f"Rozstrzyga `{PRIMARY}`; punkt odniesienia `{BASE}`. Czwarty warunek (AP modelu cen",
        "ujemnych inż) liczony osobno na gałęzi `main`.",
        "",
        f"| wariant | warunek | {BASE} | wariant | spełniony |",
        "|---|---|---|---|---|",
    ]
    for _, r in cmp.checks.iterrows():
        cells = [r["wariant"], r["warunek"], _fmt(r[BASE]), _fmt(r["wynik"]), _fmt(r["spełniony"])]
        lines.append("| " + " | ".join(cells) + " |")
    for variant in CORRECTIONS:
        ok = "spełnia" if cmp.accepted_variant(variant) else "nie spełnia"
        lines.append("")
        lines.append(f"`{variant}`: {ok} części P2 warunku.")
    daily = daily_table(cmp.forecasts)
    lines += [
        "",
        "## Bias dzienny — ostatnie 60 dób",
        "",
        "| doba | " + " | ".join(daily.columns) + " |",
    ]
    lines.append("|---" * (len(daily.columns) + 1) + "|")
    for day, row in daily.iterrows():
        lines.append(f"| {day} | " + " | ".join(_fmt(v) for v in row) + " |")
    return "\n".join(lines) + "\n"
