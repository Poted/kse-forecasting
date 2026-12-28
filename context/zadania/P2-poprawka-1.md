# Zadanie P2 · Poprawka 1 · Cechy LightGBM: odchylenie temperatury, święta w opóźnieniach

Status: zrobione (28.12.2026; wynik: warunek niespełniony, model w wersji 1)
Akceptacja planu: tak (decyzja użytkownika 28.12.2026)
Materiały: `docs/etapy/P2-poprawka-bias-listopad.md` (diagnoza), `p2/features.py`, `p2/backtest.py`, `docs/P2/04_wyniki.md`

## Zakres
1. Cechy w `p2/features.py`:
   - `temp_day_mean` — średnia prognozowana temperatura doby T (pogoda dostępna o 12:00 dnia D);
   - `temp_anom7` — `temp_day_mean` minus średnia prognozowana temperatura z dób T−8…T−2 (to samo okno co `net_mean7`);
   - doby świąteczne (`PL_HOLIDAYS`) pomijane w `net_mean7`; `net_lag7` / `net_lag14` dla doby świątecznej zastępowane dobą o tydzień wcześniejszą.
2. Test braku przecieku i testy nowych cech.
3. Walidacja krocząca: porównanie wersji przed i po zmianie (całość, lata, 15.11–31.12 każdego roku, doby po świętach).
4. Decyzja wg warunku przyjęcia (`00_fundament.md` sekcja 5, 28.12). Przy przyjęciu: zapis przebiegu walidacji w bazie, aktualizacja `docs/P2/04_wyniki.md`; przy odrzuceniu: opis ograniczenia.
5. Wpływ na inż: prognozy P2 są cechą modeli inż (`p2_net_demand_hat`) — opis w raporcie, przebudowa zbioru inż na `main` po przyjęciu.

## Gotowe, gdy
- Testy przechodzą, w tym test braku przecieku z nowymi cechami.
- Tabela porównawcza (przed / po) w `docs/etapy/P2-poprawka-1.md` i decyzja wg warunku przyjęcia.
- Wpis w `docs/STAN.md`; zmiany na `p2` i scalone do `main`.
- Tag `p2-v1.1` — tylko po akceptacji użytkownika.

## Decyzje, z których korzysta
- 13.11 (pogoda `_previous_day2`), 08.11 (walidacja krocząca), 16.11 (gałęzie), 28.12 (ta poprawka).
