"""Wpływ wariantów prognozy P2 na modele inż (poprawka 2 P2, decyzja 01.01.2027).

Prognoza P2 jest cechą modeli inż (`p2_net_demand_hat`). Moduł liczy — bez zapisu do bazy —
modele LightGBM celu 2 (ujemne ceny RCE) i celu 1 (ograniczenie bilansowe PV) na zbiorze
zbudowanym z różnych serii prognoz P2:

- `baza`      — seria z bazy (walidacja P2 z douczaniem miesięcznym; stan przed poprawką 2),
- `dzien`     — P2 douczane codziennie (jak prognoza operacyjna),
- `korekta7`  — `dzien` z korektą poziomu z błędów dób T−8…T−2,
- `dzien+blad7` — `dzien` oraz dodatkowa cecha inż `p2_err7`: średni błąd dobowy P2 z dób
  T−8…T−2 (ta sama wielkość, którą odejmuje korekta; znana o 12:00 dnia D).

Warunek przyjęcia korekty P2 (część inż): AP celu 2 (LightGBM, schemat stały, test 2026)
dla `korekta7` nie niższe niż dla `dzien`. Cecha `p2_err7` zostaje w inż tylko, jeśli
poprawia metryki na okresie testowym (`dzien+blad7` względem `dzien`).
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy.engine import Engine

from inz import c2, dataset, experiment, models
from p2 import backtest as p2_backtest
from p2 import compare_correction, correction
from p2 import features as p2f

ERR_FEATURE = "p2_err7"
P2_COLUMN = {"dzien": "dzien", "korekta7": "korekta7", "dzien+blad7": "dzien"}
VARIANTS = ["baza", *P2_COLUMN]
METRICS = ["AUC", "AP", "F1", "MAE"]


class LightGBMC2Err(c2.LightGBMC2):
    features = [*c2.FEATURES, ERR_FEATURE]


class LightGBMC1Err(models.LightGBMModel):
    features = [*models.FEATURES, ERR_FEATURE]


def p2_frame(fc: pd.DataFrame, column: str) -> pd.DataFrame:
    """Seria prognoz P2 w układzie wejścia `inz.dataset.build_dataset` (`p2_forecast`)."""
    moments = {d: p2f.forecast_moment_utc(d) for d in fc["forecast_date"].unique()}
    return pd.DataFrame(
        {
            "hour_utc": fc["hour_utc"].to_numpy(),
            "target_date": fc["target_date"].to_numpy(),
            "forecast_moment_utc": fc["forecast_date"].map(moments).to_numpy(),
            "net_demand_hat": fc[column].to_numpy(),
        }
    ).dropna(subset=["net_demand_hat"])


def error_feature(fc: pd.DataFrame, column: str = "dzien") -> pd.Series:
    """Średni błąd dobowy P2 z dób T−8…T−2 dla każdej doby docelowej T (indeks: doba)."""
    errors = correction.daily_error(fc, column)
    return correction.day_corrections(errors, list(fc["target_date"].unique()))


def _rows(res: experiment.Result, variant: str, goal: str) -> list[dict]:
    out = []
    for (model, scheme), row in res.metrics.iterrows():
        if model != "lightgbm":
            continue
        rec = {"cel": goal, "wariant": variant, "schemat": scheme}
        rec.update({m: float(row[m]) for m in METRICS if m in row.index and pd.notna(row[m])})
        out.append(rec)
    return out


def evaluate(
    inputs: dict[str, pd.DataFrame], rce: pd.DataFrame, fc: pd.DataFrame, test_end: date
) -> pd.DataFrame:
    """Metryki LightGBM celu 2 i celu 1 (bilansowe) dla każdego wariantu serii P2."""
    err = error_feature(fc)
    rows = []
    for variant in VARIANTS:
        frames = dict(inputs)
        if variant != "baza":
            frames["p2_forecast"] = p2_frame(fc, P2_COLUMN[variant])
        data = dataset.build_dataset(**frames)
        with_err = variant.endswith("blad7")
        if with_err:
            data[ERR_FEATURE] = data["business_date"].map(err).astype(float)
        c2_cls = LightGBMC2Err if with_err else c2.LightGBMC2
        c1_cls = LightGBMC1Err if with_err else models.LightGBMModel
        res2 = experiment.run(
            c2.add_features(data, rce), c2.TARGET, test_end=test_end, model_classes=(c2_cls,)
        )
        rows += _rows(res2, variant, "c2: cena ujemna")
        res1 = experiment.run(
            data, models.TARGETS["balance"], test_end=test_end, model_classes=(c1_cls,)
        )
        rows += _rows(res1, variant, "c1: ograniczenie bilansowe")
    return pd.DataFrame(rows)


def checks(table: pd.DataFrame) -> pd.DataFrame:
    """Warunek inż dla korekty P2 i ocena cechy `p2_err7` (cel 2, schemat stały)."""
    ap = table[(table["cel"].str.startswith("c2")) & (table["schemat"] == "staly")].set_index(
        "wariant"
    )["AP"]
    rows = [
        ("AP c2: korekta7 ≥ dzien (warunek przyjęcia korekty P2)", "korekta7", lambda a, b: b >= a),
        ("AP c2: dzien+blad7 > dzien (cecha p2_err7 w inż)", "dzien+blad7", lambda a, b: b > a),
    ]
    return pd.DataFrame(
        [
            {
                "warunek": w,
                "dzien": ap["dzien"],
                "wynik": ap[v],
                "spełniony": bool(ok(ap["dzien"], ap[v])),
            }
            for w, v, ok in rows
        ]
    )


def run(engine: Engine) -> tuple[pd.DataFrame, pd.DataFrame]:
    fc = compare_correction.variants_frame(*p2_backtest.load_inputs(engine))
    inputs = dataset.load_inputs(engine)
    table = evaluate(inputs, c2.load_rce(engine), fc, test_end=fc["target_date"].max())
    return table, checks(table)


def markdown(table: pd.DataFrame, check: pd.DataFrame) -> str:
    cols = [c for c in ["cel", "wariant", "schemat", *METRICS] if c in table.columns]
    lines = [
        "# Wpływ wariantów prognozy P2 na modele inż (LightGBM)",
        "",
        "Wygenerowano: `uv run kse-inz p2-variants` (tylko odczyt z bazy). Trening ≤ 2025, test od",
        "01.01.2026; schemat `staly` — jeden model, `kroczacy` — douczanie co miesiąc.",
        "",
        "| " + " | ".join(cols) + " |",
        "|---" * len(cols) + "|",
    ]
    for _, r in table.iterrows():
        cells = [str(r[c]) if c in ("cel", "wariant", "schemat") else _num(r.get(c)) for c in cols]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Warunki", "", "| warunek | dzien | wynik | spełniony |", "|---|---|---|---|"]
    for _, r in check.iterrows():
        ok = "tak" if r["spełniony"] else "nie"
        lines.append(f"| {r['warunek']} | {_num(r['dzien'])} | {_num(r['wynik'])} | {ok} |")
    return "\n".join(lines) + "\n"


def _num(v) -> str:
    if v is None or pd.isna(v):
        return "—"
    return f"{v:.4f}" if abs(v) < 10 else f"{v:.1f}"
