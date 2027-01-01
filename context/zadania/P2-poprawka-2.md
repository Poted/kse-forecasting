# Zadanie P2 · Poprawka 2 · Korekta z ostatnich błędów, historia z douczaniem codziennym

Status: zrobione w zakresie 1–4 (01.01.2027; korekta nieprzyjęta, douczanie codzienne domyślne); punkt 5 (zapis historii w bazie, aktualizacja tabel `docs/P2/`) — po akceptacji użytkownika
Akceptacja planu: tak (decyzja użytkownika 01.01.2027)
Materiały: `docs/etapy/P2-poprawka-1.md`, `docs/etapy/P2-poprawka-bias-listopad.md`, `p2/backtest.py`, `p2/forecast.py`; inż: `inz/dataset.py`, `inz/c2.py` (gałąź `main`)

## Zakres
1. Walidacja krocząca z douczaniem codziennym (`retrain="daily"`): dla doby T model uczony na dobach docelowych ≤ T−2 — tak jak prognoza operacyjna.
2. Korekta poziomu (`p2/correction.py`): prognoza doby T pomniejszona o średni błąd dobowy (prognoza − wykonanie) prognoz surowych dób T−8…T−2 (wykonanie znane o 12:00 dnia D = T−1); co najmniej 3 doby w oknie, inaczej bez korekty. Warianty ustalone przed wynikami: okno 7 dób (rozstrzyga), okno 3 doby (informacyjnie).
3. Porównanie (`kse-p2 compare --experiment korekta`, workflow „Walidacja P2”): douczanie miesięczne / codzienne / korekta.
4. Kryterium w inż (gałąź `main`, tylko odczyt z bazy): model cen ujemnych (cel 2) z prognozą P2 bez korekty i z korektą; dodatkowo wariant z cechą „średni błąd P2 z ostatnich dób”.
5. Po wyniku: przy przyjęciu korekta w prognozie operacyjnej; zapis historii z douczaniem codziennym w bazie; aktualizacja `docs/P2/`.

## Warunek przyjęcia korekty (ustalony przed wynikami; punkt odniesienia: douczanie codzienne bez korekty)
- MAE całości nie gorszy.
- 15.11–31.12: MAE mniejszy w co najmniej 2 z 3 lat.
- Średnia z |bias| okresów 15.11–31.12 liczona po latach — mniejsza.
- AP modelu cen ujemnych inż (LightGBM, test 2026) nie niższe.

## Gotowe, gdy
- Testy przechodzą (w tym brak przecieku w korekcie: tylko doby ≤ D−1).
- Tabele porównawcze i decyzja w `docs/etapy/P2-poprawka-2.md`.
- Wpis w `docs/STAN.md`; zmiany na `p2` i scalone do `main`.
- Zapis nowej historii w bazie, przebudowa inż i tag `p2-v1.1` — po akceptacji użytkownika.

## Decyzje, z których korzysta
- 01.01.2027 (ta poprawka), 28.12 (poprawka 1), 08.11 (walidacja krocząca), 16.11 (gałęzie).
