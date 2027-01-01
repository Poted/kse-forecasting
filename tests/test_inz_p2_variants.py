"""Wpływ wariantów prognozy P2 na modele inż (poprawka 2 P2) — dane syntetyczne."""

from datetime import date, timedelta

import pandas as pd
import pytest

from inz import dataset, models, p2_variants
from p2 import features as p2f
from tests.test_inz_c2 import synthetic_rce
from tests.test_inz_models import synthetic_dataset

FIRST, LAST = date(2025, 8, 1), date(2026, 2, 28)


def _fc(first: date, n_days: int) -> pd.DataFrame:
    """Prognozy P2: błąd doby i = 10·i MW (wykonanie 1000); korekta7 = dzien − 5."""
    rows = []
    for i in range(n_days):
        t = first + timedelta(days=i)
        for hour in p2f.target_hours(t)["hour_utc"]:
            rows.append(
                {
                    "target_date": t,
                    "forecast_date": t - timedelta(days=1),
                    "hour_utc": hour,
                    "y": 1000.0,
                    "dzien": 1000.0 + 10 * i,
                }
            )
    fc = pd.DataFrame(rows)
    fc["korekta7"] = fc["dzien"] - 5
    return fc


def test_p2_frame_layout():
    fc = _fc(date(2025, 6, 1), 3)
    frame = p2_variants.p2_frame(fc, "korekta7")
    assert list(frame.columns) == [
        "hour_utc",
        "target_date",
        "forecast_moment_utc",
        "net_demand_hat",
    ]
    first = frame.iloc[0]
    assert first["forecast_moment_utc"] == p2f.forecast_moment_utc(date(2025, 5, 31))
    assert first["net_demand_hat"] == 995.0
    # seria jest dostępna w chwili prognozy doby T (D = T−1, 12:00)
    assert len(dataset.available_p2(frame, date(2025, 5, 31))) == 24


def test_error_feature_uses_known_days_only():
    fc = _fc(date(2025, 6, 1), 12)
    err = p2_variants.error_feature(fc)
    days = sorted(fc["target_date"].unique())
    assert err[days[10]] == pytest.approx(50.0)  # doby 2..8; bez D = doba 9 i T = doba 10
    assert err[days[1]] == 0.0  # za mało dób w oknie


def test_checks():
    table = pd.DataFrame(
        [
            {"cel": "c2: cena ujemna", "wariant": v, "schemat": s, "AP": ap}
            for v, ap in (("baza", 0.7), ("dzien", 0.71), ("korekta7", 0.70), ("dzien+blad7", 0.72))
            for s in ("staly", "kroczacy")
        ]
    )
    out = p2_variants.checks(table)
    assert out["spełniony"].tolist() == [False, True]
    assert out["dzien"].eq(0.71).all()


def test_evaluate_all_variants(monkeypatch):
    for key, value in (("n_estimators", 20), ("learning_rate", 0.2), ("n_jobs", 1)):
        monkeypatch.setitem(models.LGBM_PARAMS, key, value)
    data = synthetic_dataset(FIRST, LAST)
    rce = synthetic_rce(data)
    data = data.merge(rce[["dtime_utc", "rce_pln"]], on="dtime_utc")
    data["y_rce_neg"] = (data["rce_pln"] < 0).astype("Int64")
    seen = []

    def fake_build(**frames):
        seen.append(frames["p2_forecast"])
        return data.copy()

    monkeypatch.setattr(dataset, "build_dataset", fake_build)
    fc = _fc(FIRST, (LAST - FIRST).days + 1)
    inputs = {"p2_forecast": "z bazy"}
    table = p2_variants.evaluate(inputs, rce, fc, test_end=LAST)
    assert seen[0] == "z bazy" and all(isinstance(f, pd.DataFrame) for f in seen[1:])
    assert set(table["wariant"]) == set(p2_variants.VARIANTS)
    assert len(table) == len(p2_variants.VARIANTS) * 2 * 2  # 2 cele × 2 schematy
    assert table["AP"].notna().all()
    assert "MAE" in table and table.loc[table["cel"].str.startswith("c1"), "MAE"].notna().all()
    text = p2_variants.markdown(table, p2_variants.checks(table))
    assert "dzien+blad7" in text and "Warunki" in text
