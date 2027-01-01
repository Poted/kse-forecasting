"""Korekta poziomu prognozy ze średniego błędu ostatnich dób (poprawka 2, decyzja 01.01.2027).

Prognoza na dobę T (wykonywana w dniu D = T−1 o 12:00) jest pomniejszana o średni błąd dobowy
(prognoza − wykonanie) prognoz surowych z dób T−(window+1)…T−2. Najpóźniejsza użyta doba to
T−2 = D−1: jej wykonanie PSE publikuje w nocy przed dniem D, więc jest znane o 12:00 dnia D.
Doba D (niepełna w chwili prognozy) i późniejsze nie są używane.

Korekta korzysta z błędów prognoz surowych (bez korekty) — nie ma sprzężenia zwrotnego.
"""

from __future__ import annotations

from datetime import timedelta

import pandas as pd

WINDOW = 7  # pełny tydzień: błędy dni roboczych i weekendów w stałych proporcjach
MIN_DAYS = 3  # mniej dób z błędem w oknie → bez korekty
FIRST_LAG = 2  # T−2 = D−1, ostatnia doba z pełnym wykonaniem


def daily_error(fc: pd.DataFrame, col: str, y: str = "y") -> pd.Series:
    """Średni błąd dobowy (prognoza − wykonanie); doby z brakami w prognozie lub wykonaniu → NaN."""
    err = fc[col] - fc[y]
    by_day = err.groupby(fc["target_date"])
    return by_day.mean().where(by_day.count() == by_day.size())


def day_corrections(
    errors: pd.Series, targets: list, window: int = WINDOW, min_days: int = MIN_DAYS
) -> pd.Series:
    """Korekta [MW] doby T z `targets`: średnia z `errors` dób T−(window+1)…T−2."""
    out = {}
    for t in targets:
        days = [t - timedelta(days=k) for k in range(FIRST_LAG, FIRST_LAG + window)]
        known = errors.reindex(days).dropna()
        out[t] = float(known.mean()) if len(known) >= min_days else 0.0
    return pd.Series(out, dtype=float)


def level_correction(
    fc: pd.DataFrame, col: str, window: int = WINDOW, min_days: int = MIN_DAYS, y: str = "y"
) -> pd.Series:
    """Korekta [MW] dla każdego wiersza `fc` (kolumny: `target_date`, `y`, prognoza `col`)."""
    per_day = day_corrections(
        daily_error(fc, col, y), list(fc["target_date"].unique()), window, min_days
    )
    return fc["target_date"].map(per_day).astype(float)


def corrected(
    fc: pd.DataFrame, col: str, window: int = WINDOW, min_days: int = MIN_DAYS
) -> pd.Series:
    return fc[col] - level_correction(fc, col, window, min_days)
