"""Porównanie wersji cech v1/v2 (poprawka 1): okresy, warunek przyjęcia, dane syntetyczne."""

from datetime import date

import pandas as pd
import pytest

from p2 import backtest, compare, features
from tests.test_p2_features import synthetic_actual, synthetic_weather


def test_in_season():
    days = pd.Series([date(2025, 11, 14), date(2025, 11, 15), date(2025, 12, 31), date(2026, 1, 1)])
    assert compare.in_season(days).tolist() == [False, True, True, False]


def _table(v1_all, v2_all, v1_season, v2_season, v1_hol, v2_hol):
    data = {
        "całość": (v1_all, 0, v2_all, 0),
        "15.11–31.12 (razem)": (*v1_season, *v2_season),
        "doby ze świętem w opóźnieniach": (v1_hol[0], v1_hol[1], *v2_hol),
    }
    cols = ["MAE v1", "bias v1", "MAE v2", "bias v2"]
    return pd.DataFrame({k: dict(zip(cols, v, strict=True)) for k, v in data.items()}).T


def test_acceptance_rules():
    ok = compare.acceptance(_table(800, 795, (900, -400), (850, -200), (1000, -300), (900, 100)))
    assert len(ok) == 5 and ok["spełniony"].all()
    worse_total = compare.acceptance(
        _table(800, 805, (900, -400), (850, -200), (1000, -300), (900, 100))
    )
    assert not worse_total["spełniony"].iloc[0]
    bias_sign = compare.acceptance(
        _table(800, 795, (900, -400), (850, 450), (1000, -300), (900, 100))
    )
    assert not bias_sign.set_index("warunek").loc[
        "|bias| 15.11–31.12 (razem): wariant < v1", "spełniony"
    ]
    assert set(ok["wariant"]) == {"v2"}  # warianty bez kolumn w tabeli są pomijane


def test_compare_run_synthetic(monkeypatch):
    monkeypatch.setattr(backtest, "FIRST_TRAIN_TARGET", date(2025, 5, 3))
    actual, weather = synthetic_actual(), synthetic_weather()
    pse = actual[["hour_utc"]].assign(net_demand_pse=actual["net_demand"] + 100)
    cmp = compare.run(actual, weather, pse, date(2025, 6, 20), date(2025, 7, 10))
    sets = list(features.FEATURE_SETS)
    assert set(sets) <= set(cmp.forecasts.columns)
    assert cmp.forecasts[sets].notna().all().all()
    assert set(cmp.checks["wariant"]) == set(sets) - {"v1"}
    assert cmp.accepted == cmp.accepted_variant("v2")
    # 26.06 (T−7 = Boże Ciało) w dobach ze świętem; 10.07 — okna bez świąt
    affected = cmp.forecasts.groupby("target_date")["holiday_affected"].first()
    assert affected[date(2025, 6, 26)] and not affected[date(2025, 7, 10)]
    assert cmp.table.loc["całość", "MAE PSE"] == pytest.approx(100)
    assert "temp_anom7" in cmp.importance.index
    text = compare.markdown(cmp)
    assert "Warunek przyjęcia" in text and "| całość |" in text and "Bias dzienny" in text
    daily = compare.daily_table(cmp.forecasts)
    assert daily["bias PSE"].round(6).eq(100).all()
