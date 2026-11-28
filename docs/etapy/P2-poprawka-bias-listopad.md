# Poprawka P2 · Zaniżanie prognozy LightGBM od 18.11.2026 — diagnoza

Data: 2026-11-28. Zgłoszenie użytkownika: od 18.11 LightGBM systematycznie zaniża prognozę (bias ok. −600 MW).
Status: **przyczyna ustalona na danych PSE; zmiana modelu czeka na decyzję użytkownika** (`docs/STAN.md`, „Decyzje potrzebne”).

## Objaw (dashboard, zakładka „Historia prognoz”)
| doba | 18.11 | 19.11 | 20.11 | 21.11 | 22.11 | 23.11 | 24.11 | 25.11 | 26.11 | 27.11 |
|---|---|---|---|---|---|---|---|---|---|---|
| bias LightGBM [MW] | −702 | −665 | −127 | −695 | −46 | −388 | −861 | −637 | −365 | −739 |

Średnio −522 MW; w walidacji kroczącej 16.08–14.11.2026 bias wynosił +88 MW. Prognoza na 28.11 jest niższa od planu PSE głównie w nocy i rano (00–09), wieczorem obie są zbliżone.

## Co wykluczono
| Hipoteza | Sprawdzenie | Wynik |
|---|---|---|
| Braki w danych wejściowych | logi workflow „Prognoza na jutro” (GitHub Actions, 17.11 i 18.11) | pobrano pełne dane: PSE 11 dób × 96 kwadransów, pogoda 13 dób × 24 h × 8 punktów; brak ostrzeżeń `check_inputs` (żadna cecha nie jest pusta) |
| Korekty wsteczne PSE (pułapka 4) | `publication_ts_utc` w `his-wlk-cal`, 25.10–27.11 | każda doba ma jedną publikację (ok. 01:52 UTC dnia następnego); wartości nie są później zmieniane |
| Niepełna doba D w danych | `his-wlk-cal` dla bieżącej doby | kwadranse, które jeszcze nie minęły, mają puste wartości; widok `v_wykonanie_h` (`n_quarters = 4`) je pomija, a cechy i tak używają tylko dób ≤ D−1 |
| Zmiana kodu P2 | workflow pobiera kod z gałęzi `p2`; ostatnia zmiana kodu P2: 16.11 (45c9be7); wszystkie przebiegi od 17.11 mają tę samą wersję kodu | brak zmian, które mogłyby to wyjaśnić |
| Późne uruchamianie workflow | przebiegi „schedule” startują 17:30–22:00 UTC zamiast 10:17 UTC | nie zmienia cech: `build_day` odcina wykonanie i pogodę do stanu z 12:00 dnia D niezależnie od godziny uruchomienia |

## Przyczyna
**1. Sezonowy wzrost zapotrzebowania, za którym model nie nadąża (główna).**
Średnie netto w dni robocze (bez 11.11), tydzień kończący się w podanym dniu:

| rok | ~15.11 | ~22.11 | ~29.11 | zmiana w ostatnim tygodniu |
|---|---|---|---|---|
| 2026 | 20 104 | 20 094 | 21 975 | **+1 881 MW** |
| 2025 | 18 325 | 20 281 | 21 600 | +1 956 i +1 319 MW |
| 2024 | 20 412 (17.11) | 20 397 (24.11) | 20 065 (01.12) | bez wzrostu |

Najważniejsze cechy LightGBM to `net_mean7` (46% gain) i `net_lag7` (13%), a temperatura ma 1,2% (`docs/fig/p2_5_metryki.md`). Model prognozuje więc głównie „poziom ostatniego tygodnia” i gdy zapotrzebowanie rośnie o ok. 2 GW tydzień do tygodnia, prognoza jest za niska. Zaniżenie dotyczy całej doby, także nocy, kiedy PV jest równe zero — to wskazuje na cechy opóźnione, a nie na cechy PV.

Eksperyment (LightGBM, te same parametry i cechy co w produkcji **bez cech pogodowych**, douczany codziennie jak prognoza operacyjna; pogody nie dało się pobrać w tej sesji, patrz „Ograniczenia”):

| okres (doby docelowe) | bias | MAE |
|---|---|---|
| 16.08–14.11.2026 (co 4. doba) | +174 | 940 |
| **18–27.11.2026** | **−404** | 675 |
| 18–27.11.2025 | **−1 066** | 1 229 |
| 18–27.11.2024 (bez wzrostu) | +221 | 718 |

Ten sam model zaniża w obu latach z gwałtownym wzrostem zapotrzebowania pod koniec listopada (2025, 2026), a nie w 2024. Objaw jest więc sezonowy i powtarzalny, a nie skutkiem błędu w danych z ostatnich dni. Prognoza na cel `y − net_mean7` (reszta względem średniej tygodniowej) nie usuwa biasu (−390 MW w 2026).

**2. Święto 11.11 w cechach opóźnionych (drugorzędna, 12–19.11 i 25.11).**
`net_lag7` dla 18.11 to doba 11.11 (święto, netto ok. 2 GW niżej), a `net_mean7` dla dób 13–19.11 obejmuje 11.11. Cecha `is_holiday` opisuje tylko dobę docelową. W eksperymencie pominięcie świąt w cechach opóźnionych zmienia bias 18.11 z −335 na +25 MW, ale dla 20–27.11 efekt jest niewielki, a bias okresu 12–27.11.2026 zmienia się z −50 na +13 MW.

## Propozycja zmiany (do decyzji użytkownika)
1. **Cecha odchylenia temperatury**: `temperature_2m` doby T minus średnia temperatura z tych samych dób co `net_mean7` (T−8…T−2), z pogody dostępnej o 12:00 dnia D. Daje modelowi informację „jutro jest zimniej niż w ostatnim tygodniu”, czyli przesunięcie względem `net_mean7`. Ewentualnie też średnia temperatura doby T.
2. **Opóźnienia bez świąt**: doby świąteczne pomijane w `net_mean7`, a `net_lag7` / `net_lag14` zastępowane wartością z poprzedniego tygodnia.
3. Walidacja: powtórzenie `kse-p2 backtest` z porównaniem MAE i biasu dla 2024–2026 oraz osobno dla 15.11–31.12 każdego roku. Zmiana modelu → nowa wersja kodu w historii prognoz; tag `p2-v1.1` tylko po akceptacji.

Zmiana dotyczy cech modelu P2 (`p2/features.py`), czyli wyników opisanych w `docs/P2/04_wyniki.md`, dlatego nie jest wprowadzona bez decyzji.

## Ograniczenia
- Pogoda Open-Meteo nie była dostępna w tej sesji (HTTP 429 „Daily API request limit exceeded” na wspólnym adresie sieciowym; IMGW zablokowane przez proxy). Nie sprawdzono więc bezpośrednio temperatury w dniach 18–27.11 ani biasu pełnego modelu (z pogodą) w listopadzie 2025. Można to zrobić w dashboardzie (punkt 2 poniżej).
- Bias pełnego modelu (−522 MW) jest większy niż modelu bez pogody (−404 MW). Możliwe, że cechy pogodowe w obecnej postaci nie pomagają w tym okresie — do sprawdzenia przy walidacji propozycji.

## Jak sprawdzić samodzielnie
Po `uv sync` i `docker compose up -d` z załadowaną bazą:

1. Dashboard → „Jakość prognoz” → okres **18.11.2025–27.11.2025** → wiersz LightGBM, kolumna „bias”. Oczekiwany wynik: wyraźnie ujemny (ten sam objaw w walidacji kroczącej rok wcześniej). Dla porównania okres 18.11.2024–27.11.2024: bias bliski zera lub dodatni.
2. Dashboard → „Analiza” albo „Jakość prognoz” → tydzień kończący się 27.11.2026: wykonanie rośnie z dnia na dzień od 23.11, prognoza LightGBM zostaje poniżej.
3. `docker compose exec db psql -U kse -d kse -c "SELECT business_date, round(avg(net_demand)) FROM v_wykonanie_h WHERE business_date BETWEEN '2026-11-16' AND '2026-11-27' GROUP BY 1 ORDER BY 1"` → średnie netto rosną z ok. 19 800–20 400 MW (16–20.11) do ok. 22 000 MW (24–27.11).
4. `docker compose exec db psql -U kse -d kse -c "SELECT business_date, count(DISTINCT publication_ts_utc) FROM pse_his_wlk_cal WHERE business_date >= '2026-11-01' GROUP BY 1 ORDER BY 1"` → po jednej publikacji na dobę (brak korekt wstecznych).
