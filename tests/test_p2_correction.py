"""Korekta z ostatnich błędów i douczanie codzienne (poprawka 2) — dane syntetyczne."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from p2 import backtest, compare_correction, correction
from tests.test_p2_features import synthetic_actual, synthetic_weather


def _fc(errors: dict[date, float], hours: int = 24) -> pd.DataFrame:
    """Prognozy `raw` o stałym błędzie dobowym; wykonanie y = 1000."""
    rows = [
        {"target_date": d, "hour": h, "y": 1000.0, "raw": 1000.0 + e}
        for d, e in errors.items()
        for h in range(hours)
    ]
    return pd.DataFrame(rows)


def _days(start: date, n: int) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


def test_correction_uses_days_t8_to_t2():
    days = _days(date(2025, 6, 1), 12)
    fc = _fc({d: float(i) * 10 for i, d in enumerate(days)})  # błąd doby i = 10·i
    corr = correction.level_correction(fc, "raw").groupby(fc["target_date"]).first()
    # T = doba 10: okno doby 2..8 → średnia 50; doby 9 (D) i 10 (T) nieużywane
    assert corr[days[10]] == pytest.approx(50.0)
    assert corr[days[11]] == pytest.approx(60.0)
    short = correction.level_correction(fc, "raw", window=3).groupby(fc["target_date"]).first()
    assert short[days[10]] == pytest.approx(70.0)  # doby 6..8


def test_correction_needs_min_days():
    days = _days(date(2025, 6, 1), 6)
    fc = _fc({d: 100.0 for d in days})
    corr = correction.level_correction(fc, "raw").groupby(fc["target_date"]).first()
    assert corr[days[0]] == 0 and corr[days[3]] == 0  # w oknie 0 i 2 doby
    assert corr[days[4]] == pytest.approx(100.0)  # 3 doby: 0, 1, 2
    assert (correction.corrected(fc, "raw")[fc["target_date"] == days[5]] == 1000.0).all()


def test_correction_no_leakage():
    """Wykonanie i prognozy z dób ≥ D = T−1 nie wpływają na korektę doby T."""
    days = _days(date(2025, 6, 1), 14)
    fc = _fc({d: float(i) * 7 for i, d in enumerate(days)})
    t = days[10]
    base = correction.level_correction(fc, "raw")[fc["target_date"] == t]
    late = fc["target_date"] >= t - timedelta(days=1)
    changed = fc.copy()
    changed.loc[late, "y"] *= 10
    changed.loc[late, "raw"] -= 5000
    after = correction.level_correction(changed, "raw")[changed["target_date"] == t]
    pd.testing.assert_series_equal(base, after)
    early = fc.copy()
    early.loc[fc["target_date"] == t - timedelta(days=2), "y"] += 70  # doba D−1 jest używana
    moved = correction.level_correction(early, "raw")[early["target_date"] == t]
    assert (moved - base).round(6).eq(-10.0).all()


def test_incomplete_day_skipped():
    days = _days(date(2025, 6, 1), 8)
    fc = _fc({d: 100.0 for d in days})
    fc.loc[(fc["target_date"] == days[3]) & (fc["hour"] == 5), "y"] = np.nan
    err = correction.daily_error(fc, "raw")
    assert np.isnan(err[days[3]]) and err[days[2]] == pytest.approx(100.0)


def test_daily_blocks_and_cutoff(monkeypatch):
    assert backtest.daily_blocks(date(2025, 6, 29), date(2025, 7, 1)) == [
        (date(2025, 6, 29), date(2025, 6, 29)),
        (date(2025, 6, 30), date(2025, 6, 30)),
        (date(2025, 7, 1), date(2025, 7, 1)),
    ]
    monkeypatch.setattr(backtest, "FIRST_TRAIN_TARGET", date(2025, 5, 3))
    actual, weather = synthetic_actual(), synthetic_weather()
    pse = actual[["hour_utc"]].assign(net_demand_pse=actual["net_demand"] + 100)
    res = backtest.run_backtest(
        actual, weather, pse, date(2025, 7, 1), date(2025, 7, 5), retrain="daily"
    )
    assert len(res.train_info) == 5
    for block in res.train_info:  # doba T: trening na dobach ≤ T−2 (jak prognoza operacyjna)
        assert block["test_from"] == block["test_to"]
        t = date.fromisoformat(block["test_from"])
        assert date.fromisoformat(block["train_to"]) == t - timedelta(days=2)


def test_compare_correction_synthetic(monkeypatch):
    monkeypatch.setattr(backtest, "FIRST_TRAIN_TARGET", date(2025, 5, 3))
    actual, weather = synthetic_actual(), synthetic_weather()
    pse = actual[["hour_utc"]].assign(net_demand_pse=actual["net_demand"] + 100)
    cmp = compare_correction.run(actual, weather, pse, date(2025, 6, 25), date(2025, 7, 10))
    fc = cmp.forecasts
    assert fc[compare_correction.VARIANTS].notna().all().all()
    first = fc[fc["target_date"] == date(2025, 6, 25)]
    assert (first["korekta7"] == first["dzien"]).all()  # brak wcześniejszych błędów → bez korekty
    last = fc[fc["target_date"] == date(2025, 7, 10)]
    window = fc[(fc["target_date"] >= date(2025, 7, 2)) & (fc["target_date"] <= date(2025, 7, 8))]
    expected = (window["dzien"] - window["y"]).groupby(window["target_date"]).mean().mean()
    assert (last["dzien"] - last["korekta7"]).to_numpy() == pytest.approx(expected)
    assert set(cmp.checks["wariant"]) == set(compare_correction.CORRECTIONS)
    assert cmp.table.loc["całość", "MAE PSE"] == pytest.approx(100)
    text = compare_correction.markdown(cmp)
    assert "Warunek przyjęcia korekty" in text and "Bias dzienny" in text


def test_acceptance_correction_rules():
    idx = ["całość", "15.11–31.12.2024", "15.11–31.12.2025", "15.11–31.12.2026"]
    cols = {}
    for name, mae, bias in (
        ("dzien", [800, 1000, 600, 600], [0, 300, -200, -100]),
        ("korekta7", [790, 1010, 590, 580], [0, 250, -150, -50]),
        ("korekta3", [810, 990, 610, 610], [0, 350, -150, -50]),
    ):
        cols[f"MAE {name}"], cols[f"bias {name}"] = mae, bias
    checks = compare_correction.acceptance(pd.DataFrame(cols, index=idx))
    ok = checks.groupby("wariant")["spełniony"].all()
    assert ok["korekta7"] and not ok["korekta3"]
    k3 = checks[checks["wariant"] == "korekta3"]["spełniony"].tolist()
    assert k3 == [False, False, True]  # MAE całość gorszy; 1 z 3 lat; |bias| 183 < 200
