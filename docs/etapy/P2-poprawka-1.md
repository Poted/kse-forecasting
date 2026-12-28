# Poprawka 1 P2 · Eksperyment z cechami LightGBM (odchylenie temperatury, święta w opóźnieniach)

Data: 2026-12-28. Zadanie: `context/zadania/P2-poprawka-1.md`. Diagnoza: `docs/etapy/P2-poprawka-bias-listopad.md`.
Decyzja użytkownika (28.12, `00_fundament.md` sekcja 5): zmiana jako eksperyment z warunkiem przyjęcia ustalonym przed wynikami.

**Wynik: warunek przyjęcia nie jest spełniony — model zostaje w wersji 1 (`FEATURES = FEATURES_V1`). Prognoza operacyjna bez zmian.**

## Co powstało
| Plik | Rola |
|---|---|
| `p2/features.py` | nowe kolumny w `build_day`: `net_lag7_adj`, `net_lag14_adj`, `net_mean7_adj`, `temp_day_mean`, `temp_anom7`; listy cech `FEATURES_V1`, `FEATURES_V2`, warianty składowe w `FEATURE_SETS`; aktywna lista `FEATURES` = v1 |
| `p2/backtest.py` | `run_backtest` i `train_lgbm` z parametrem listy cech i gotowym zbiorem (porównanie na tych samych danych); lista cech zapisywana w przebiegu |
| `p2/compare.py` | porównanie wariantów cech w walidacji kroczącej: metryki wg okresów, warunek przyjęcia, bias dzienny ostatnich 60 dób |
| `p2/cli.py` | `uv run kse-p2 compare [--out plik.md] [--csv prognozy.csv]` |
| `.github/workflows/walidacja-p2.yml` | ręczne uruchomienie porównania w GitHub Actions na danych z bazy (tylko odczyt); tabela w podsumowaniu przebiegu |
| `tests/test_p2_features.py`, `tests/test_p2_compare.py` | testy nowych cech (w tym test braku przecieku dla wszystkich wariantów), reguł przyjęcia i przebiegu porównania |

## Cechy wersji 2
| Cecha | Definicja | Dostępność o 12:00 dnia D |
|---|---|---|
| `temp_day_mean` | średnia prognozowana temperatura godzin doby T | pogoda `_previous_day2` (jak dotąd) |
| `temp_anom7` | `temp_day_mean` − średnia prognozowana temperatura godzin dób T−8…T−2 (okno `net_mean7`) | j.w. |
| `net_mean7_adj` | `net_mean7` bez dób świątecznych (`holidays.Poland`, od 2025 r. także 24.12) | wykonanie do D−1 |
| `net_lag7_adj`, `net_lag14_adj` | jeśli doba T−7 (T−14) jest świętem — ta sama godzina doby o tydzień wcześniejszej (najwyżej 3 przesunięcia) | j.w. |

Warianty: **v2** = obie zmiany (rozstrzyga o przyjęciu); informacyjnie **v2_swieta** (tylko święta) i **v2_temperatura** (tylko temperatura). Wszystkie warianty zdefiniowane przed uruchomieniem walidacji.

## Warunek przyjęcia (decyzja 28.12)
MAE całości nie gorszy niż v1; w okresach 15.11–31.12 (wszystkie lata razem) oraz w dobach, których cechy obejmują dobę świąteczną — mniejsze MAE i |bias|.

## Wyniki
Walidacja krocząca jak w P2.5 (douczanie co miesiąc, te same parametry), doby 27.09.2024–27.12.2026, 19 729 godzin; dane PSE i pogoda z bazy Neon (workflow „Walidacja P2”, przebieg z 28.12). MAE i bias w MW, bias = prognoza − wykonanie.

| okres | godzin | MAE v1 | bias v1 | MAE v2 | bias v2 | MAE święta | bias święta | MAE temp. | bias temp. | MAE PSE | bias PSE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| całość | 19 729 | 785 | +19 | 776 | +36 | 790 | +23 | 776 | +24 | 530 | −25 |
| 2024 | 2 305 | 1 063 | −88 | 1 037 | +90 | 1 065 | −35 | 1 047 | +12 | 399 | −33 |
| 2025 | 8 760 | 793 | −5 | 785 | −15 | 804 | −15 | 777 | −8 | 530 | −38 |
| 2026 | 8 664 | 703 | +72 | 697 | +73 | 702 | +77 | 701 | +61 | 565 | −11 |
| 15.11–31.12.2024 | 1 128 | 1 096 | +277 | 1 088 | +488 | 1 099 | +392 | 1 094 | +385 | 329 | +50 |
| 15.11–31.12.2025 | 1 128 | 599 | −172 | 612 | −135 | 613 | −151 | 593 | −186 | 455 | +55 |
| 15.11–31.12.2026 | 1 032 | 583 | −64 | 598 | −45 | 600 | −19 | 580 | −135 | 528 | +302 |
| 15.11–31.12 (razem) | 3 288 | 765 | +16 | 771 | +107 | 776 | +77 | 761 | +26 | 435 | +131 |
| doby ze świętem w opóźnieniach | 4 224 | 957 | −165 | 935 | −135 | 937 | −105 | 970 | −212 | 573 | −134 |

| Warunek | v2 | v2_swieta | v2_temperatura |
|---|---|---|---|
| MAE całość ≤ v1 (785) | tak (776) | nie (790) | tak (776) |
| MAE 15.11–31.12 < v1 (765) | nie (771) | nie (776) | tak (761) |
| \|bias\| 15.11–31.12 < v1 (16) | nie (107) | nie (77) | nie (26) |
| MAE doby ze świętem < v1 (957) | tak (935) | tak (937) | nie (970) |
| \|bias\| doby ze świętem < v1 (165) | tak (135) | tak (105) | nie (212) |
| **warunek spełniony** | **nie** | nie | nie |

Obserwacje (fakty z wyników):
- Różnice MAE między wariantami są rzędu 1% (761–790 MW wobec 785 MW) — każdy wariant coś poprawia i coś pogarsza.
- Pomijanie świąt działa tam, gdzie ma działać (doby ze świętem w cechach: MAE −20 MW, |bias| −60 MW), ale pogarsza MAE całości o 5 MW.
- Cechy temperaturowe zmniejszają MAE całości i okresu 15.11–31.12, ale pogarszają doby ze świętem i nie zmniejszają biasu.
- Okres 18.11–02.12.2026, który był powodem zgłoszenia: średni bias dzienny v1 −562 MW, v2 −474 MW (18–29.11) — zmniejszenie częściowe, nie usunięcie.
- Bias v1 w okresach 15.11–31.12 w sumie trzech lat jest bliski zera (+16 MW): zaniżanie z końca listopada 2026 i 2025 równoważy zawyżanie w innych tygodniach (np. grudzień 2026: 17.12 +1 198 MW, 20.12 +1 090 MW).

## Zgodność prognozy operacyjnej z walidacją
Prognozy operacyjne z logów codziennego workflow (ostatni przebieg z dnia D na dobę D+1, 17.11–27.12.2026, 38 dób) porównane z biasem dziennym walidacji v1 tych samych dób: średnia różnica 89 MW, korelacja 0,975. Przykłady: 18.11 −702 (operacyjna) / −818 (walidacja); 24.11 −861 / −894; 17.12 +1 242 / +1 198 MW. **Aplikacja nie ma błędu** — prognoza operacyjna daje to samo co walidacja; różnice wynikają z douczania codziennego zamiast miesięcznego. Bias operacyjny: 17.11–02.12 −421 MW, 03.12–27.12 +187 MW, cały okres −53 MW (MAE 598 MW).

## Decyzje techniczne
| Decyzja | Powód |
|---|---|
| Nowe cechy jako osobne kolumny (`*_adj`), stare bez zmian | model bazowy „naive T−7” i wersja 1 pozostają porównywalne |
| `FEATURES` = v1 do czasu spełnienia warunku | codzienna prognoza pobiera kod z `p2`; zmiana nie mogła wejść do produkcji przed walidacją |
| Porównanie wariantów na wspólnym zbiorze (`data=`) | różnice wynikają tylko z listy cech |
| Walidacja w GitHub Actions na danych z bazy (tylko odczyt) | Open-Meteo w sesji Claude zwracało HTTP 429 (dzienny limit); pogoda jest już w bazie Neon |
| Warianty składowe tylko informacyjnie | warunek ustalony przed wynikami dotyczy v2; wybieranie wariantu po wynikach byłoby dopasowaniem do danych testowych |

## Wpływ na pracę inżynierską
Prognoza P2 (`p2_net_demand_hat`) jest cechą modeli inż: najważniejszą w modelu cen ujemnych (cel 2, 26% gain) i trzecią w regresorze celu 1 (10%). Ponieważ model P2 się nie zmienia, zbiór `inz_dataset` i wyniki I2–I4 pozostają aktualne. Moduł `p2/features.py` dostał tylko nowe elementy; funkcje używane przez inż (`TZ`, `WEATHER_VARS`, `PL_HOLIDAYS`, `day_start_utc`, `forecast_moment_utc`, `available_weather`, `_weather_for_hours`) są bez zmian — testy na `main`: 111 passed.
Wniosek przydatny w inż: przesunięcie prognozy P2 w okresach szybkiej zmiany zapotrzebowania przenosi się na cechę `p2_net_demand_hat`; w opisie ograniczeń inż można się powołać na tę analizę.

## Jak sprawdzić samodzielnie
Po `uv sync` i `docker compose up -d` z załadowaną bazą (z pogodą):

1. `uv run pytest tests/test_p2_features.py tests/test_p2_compare.py -v` → wszystkie testy `PASSED`, w tym `test_no_leakage[...]`, `test_holiday_excluded_from_lags`, `test_temperature_anomaly`, `test_acceptance_rules`.
2. `uv run kse-p2 compare` → po ok. 3 min tabela metryk (MAE v1 ok. 785, v2 ok. 776 przy danych do 27.12.2026), tabela warunków i wiersz `Wersja 2: nieprzyjęta`; plik `docs/fig/p2_poprawka1_porownanie.md`.
3. GitHub → Actions → „Walidacja P2” → Run workflow → po ok. 3 min w podsumowaniu przebiegu (Summary) ta sama tabela, liczona na bazie Neon.
4. `uv run python -c "from p2 import features; print(features.FEATURES == features.FEATURES_V1)"` → `True` (prognoza operacyjna używa wersji 1).
