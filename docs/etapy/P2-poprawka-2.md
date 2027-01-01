# Poprawka 2 P2 · Douczanie codzienne w walidacji, korekta z ostatnich błędów, wpływ na inż

Data: 2027-01-01. Zadanie: `context/zadania/P2-poprawka-2.md`. Poprzednie: `docs/etapy/P2-poprawka-1.md`, `docs/etapy/P2-poprawka-bias-listopad.md`.
Decyzja użytkownika (01.01.2027, `00_fundament.md` sekcja 5): P2 jako fundament inż — jedna próba korekty z warunkiem ustalonym przed wynikami, historia prognoz liczona jak prognoza operacyjna, potem zamrożenie.

**Wyniki:**
1. **Douczanie codzienne** (historia liczona tak jak prognoza operacyjna): MAE 784 → 723 MW. Przyjęte jako domyślne w `kse-p2 backtest`.
2. **Korekta z ostatnich błędów: nieprzyjęta.** Usuwa bias (62 → 0 MW), ale zwiększa MAE (723 → 789 MW). Prognoza operacyjna bez zmian.
3. **Modele inż są mało wrażliwe na wariant prognozy P2** (AP celu 2: 0,711–0,723). Cecha „średni błąd P2 z ostatnich dób” nie daje spójnej poprawy.

Zapis nowej historii w bazie, przebudowa zbioru inż i tag `p2-v1.1` — po akceptacji użytkownika (`docs/STAN.md`).

## Co powstało
| Plik | Rola |
|---|---|
| `p2/backtest.py` | `run_backtest(retrain=…)`: `daily` (domyślnie; dla doby T trening na dobach ≤ T−2, jak `p2/forecast.py`) albo `monthly` (P2.5); `kse-p2 backtest --retrain` |
| `p2/correction.py` | korekta poziomu: prognoza doby T minus średni błąd dobowy prognoz surowych dób T−8…T−2 (co najmniej 3 doby w oknie) |
| `p2/compare_correction.py` | porównanie wariantów `mies` / `dzien` / `korekta7` / `korekta3`, warunek przyjęcia; `kse-p2 compare --experiment korekta` |
| `.github/workflows/walidacja-p2.yml` | wybór eksperymentu (`korekta` / `cechy`), tylko odczyt z bazy |
| `inz/p2_variants.py` (gałąź `main`) | modele LightGBM inż (cel 2 i cel 1 bilansowe) na zbiorze z różnymi seriami P2, bez zapisu; `kse-inz p2-variants`, workflow „Walidacja inż: warianty P2” |
| `tests/test_p2_correction.py`, `tests/test_inz_p2_variants.py` | testy: okno korekty, brak przecieku (doby ≥ D nie wpływają), odcięcie treningu przy douczaniu codziennym, reguły warunku, przebieg na danych syntetycznych |

## Warianty i warunek (ustalone przed wynikami)
| Wariant | Opis |
|---|---|
| `mies` | LightGBM douczany co miesiąc — walidacja P2.5, dotychczasowa historia w bazie |
| `dzien` | douczany codziennie — identycznie jak prognoza operacyjna; punkt odniesienia |
| `korekta7` | `dzien` minus średni błąd dobowy z dób T−8…T−2 (rozstrzyga) |
| `korekta3` | `dzien` minus średni błąd dobowy z dób T−4…T−2 (informacyjnie) |

Dostępność informacji: najpóźniejsza doba użyta w korekcie to T−2 = D−1; jej wykonanie PSE publikuje ok. 01:52 UTC dnia D, przed momentem prognozy (12:00 dnia D). Korekta liczona z błędów prognoz surowych (bez sprzężenia zwrotnego).

Warunek przyjęcia korekty względem `dzien`: MAE całości nie gorszy; 15.11–31.12 — MAE mniejszy w co najmniej 2 z 3 lat; średnia z |bias| tych okresów po latach mniejsza; AP modelu cen ujemnych inż (LightGBM, test od 2026) nie niższe.

## Wyniki P2
Walidacja krocząca, doby 27.09.2024–30.12.2026, 19 801 godzin, cechy v1; dane z bazy Neon (workflow „Walidacja P2”, przebieg z 01.01.2027, 7,5 min). MAE / bias w MW, bias = prognoza − wykonanie.

| okres | godzin | `mies` | `dzien` | `korekta7` | `korekta3` | PSE |
|---|---|---|---|---|---|---|
| całość | 19 801 | 784 / +18 | **723 / +62** | 789 / 0 | 803 / −1 | 530 / −24 |
| 2024 (od 27.09) | 2 305 | 1 062 / −85 | 899 / +3 | 1 029 / −7 | 1 076 / −23 | 399 / −33 |
| 2025 | 8 760 | 793 / −5 | 719 / +63 | 779 / +1 | 793 / +4 | 530 / −38 |
| 2026 | 8 736 | 702 / +68 | 679 / +76 | 735 / +1 | 741 / −1 | 563 / −8 |
| 15.11–31.12.2024 | 1 128 | 1 096 / +276 | 828 / +184 | 937 / +36 | 979 / −14 | 329 / +50 |
| 15.11–31.12.2025 | 1 128 | 599 / −172 | 605 / −157 | 675 / −25 | 636 / +2 | 455 / +55 |
| 15.11–31.12.2026 | 1 104 | 573 / −82 | 577 / −64 | 574 / −16 | 596 / −34 | 521 / +305 |

| Warunek (część P2) | `dzien` | `korekta7` | spełniony |
|---|---|---|---|
| MAE całość nie gorszy | 723 | 789 | nie |
| MAE 15.11–31.12 mniejszy w ≥ 2 z 3 lat | — | 1 z 3 (2026) | nie |
| średnia \|bias\| 15.11–31.12 po latach mniejsza | 135 | 26 | tak |

Obserwacje (fakty z wyników):
- **Douczanie codzienne zmniejsza MAE o 8% (784 → 723 MW)**, najbardziej w 2024 r. (1 062 → 899), gdy historia ucząca była krótka i każdy miesiąc danych dużo wnosił. W okresach 15.11–31.12.2025 i 2026 różnica jest znikoma (599 / 605, 573 / 577).
- Kolumna `dzien` odtwarza prognozy operacyjne: bias 18.11 −702, 19.11 −665, 20.11 −127 MW — te same wartości co w zakładce „Historia prognoz”.
- **Korekta usuwa bias, ale zwiększa błąd.** Działa w środku długiego epizodu (18–29.11.2026: średni bias dobowy −602 → −437 MW), a po jego końcu przez tydzień przesuwa prognozę w złą stronę (30.11–06.12: −38 → +475 MW; 30.11: +618 → +1 267 MW). Błąd dobowy zmienia znak częściej, niż wynikałoby to z jednego epizodu, więc średnia z ostatnich dób jest słabą prognozą błędu jutra.
- Krótsze okno (`korekta3`) reaguje szybciej, ale jest jeszcze gorsze ogółem (803 MW).

## Wyniki inż
Modele LightGBM inż na zbiorze zbudowanym z czterech serii P2 (workflow „Walidacja inż: warianty P2”, przebieg z 01.01.2027, 21 min; trening ≤ 2025, test 01.01–30.12.2026; bez zapisu do bazy). `baza` = seria z bazy (douczanie miesięczne); `dzien+blad7` = seria `dzien` i dodatkowa cecha `p2_err7` (średni błąd dobowy P2 z dób T−8…T−2).

| cel | schemat | metryka | `baza` | `dzien` | `korekta7` | `dzien+blad7` |
|---|---|---|---|---|---|---|
| c2: cena ujemna | stały | AP | 0,7230 | 0,7110 | 0,7189 | 0,7181 |
| c2: cena ujemna | stały | AUC | 0,9764 | 0,9756 | 0,9769 | 0,9766 |
| c2: cena ujemna | kroczący | AP | 0,7127 | 0,7083 | 0,7131 | 0,7007 |
| c1: ograniczenie bilansowe | stały | AP | 0,8845 | 0,8808 | 0,8775 | 0,8774 |
| c1: ograniczenie bilansowe | stały | MAE [MW] | 126,6 | 127,2 | 132,3 | 123,3 |
| c1: ograniczenie bilansowe | kroczący | AP | 0,8877 | 0,8832 | 0,8782 | 0,8833 |
| c1: ograniczenie bilansowe | kroczący | MAE [MW] | 109,3 | 109,0 | 109,3 | 107,8 |

Obserwacje:
- Różnice między wariantami są małe (AP celu 2: 0,711–0,723; celu 1: 0,877–0,885) i nie mają stałego kierunku między schematami. Rozrzut wyników LightGBM inż między ziarnami nie był mierzony, więc nie da się stwierdzić, że którakolwiek z tych różnic jest istotna.
- Lepsza prognoza P2 (`dzien`, MAE 723 zamiast 784 MW) **nie poprawia** modeli inż; AP celu 2 w schemacie stałym jest o 0,012 niższe niż dla `baza`.
- Warunek inż dla korekty (AP c2 `korekta7` ≥ `dzien`: 0,7189 ≥ 0,7110) jest formalnie spełniony, ale korekta odpada na części P2 warunku.
- Cecha `p2_err7`: AP celu 2 w schemacie stałym +0,007, w kroczącym −0,008; cel 1: AP −0,003 / 0,000, MAE −3,9 / −1,2 MW. Sprawdzenie zapisane w kodzie (AP c2, schemat stały) wypada dodatnio, ale poprawa nie jest spójna — rekomendacja: nie dodawać (decyzja użytkownika).

## Wnioski dla fundamentu inż
- **Historia P2 powinna być liczona z douczaniem codziennym** — nie dlatego, że poprawia metryki inż (nie poprawia), tylko dlatego, że modele inż w działaniu dostają prognozy operacyjne P2 (douczane codziennie). Metryki inż liczone na serii `dzien` są więc właściwą oceną tego, co system robi na bieżąco; na serii `baza` są nieznacznie zawyżone względem warunków działania (AP c2 0,723 wobec 0,711).
- Błąd prognozy P2 w okresach szybkiej zmiany zapotrzebowania pozostaje ograniczeniem modelu (dwa eksperymenty: cechy — poprawka 1, korekta — poprawka 2). Modele inż są na to mało wrażliwe.
- Model P2 (cechy v1, parametry, sposób prognozy operacyjnej) nie zmienia się — zmienia się tylko sposób liczenia prognoz historycznych.

## Decyzje techniczne
| Decyzja | Powód |
|---|---|
| Okno 7 dób rozstrzyga, 3 doby informacyjnie | pełny tydzień zawiera dni robocze i weekend w stałych proporcjach; wybór przed wynikami |
| Korekta z błędów prognoz surowych | brak sprzężenia zwrotnego; w działaniu prognozy surowe dób T−8…T−2 da się odtworzyć tym samym kodem |
| Korekta niewdrożona w `p2/forecast.py` | warunek niespełniony; `p2/correction.py` zostaje jako narzędzie porównania i źródło cechy `p2_err7` |
| Ocena w inż bez zapisu do bazy (zbiór budowany w pamięci z podmienioną serią P2) | wynik eksperymentu nie może zmieniać danych, z których korzysta prognoza dzienna i dashboard |
| Douczanie codzienne domyślne w `kse-p2 backtest` i `kse-init` | spójność historii z prognozą operacyjną; koszt: ok. 5–10 min zamiast ok. 1 min |

## Jak sprawdzić samodzielnie
Po `uv sync` i `docker compose up -d` z załadowaną bazą (z pogodą):

1. `uv run pytest tests/test_p2_correction.py -v` → 7 testów `PASSED`, w tym `test_correction_no_leakage` i `test_daily_blocks_and_cutoff`.
2. `uv run kse-p2 compare --experiment korekta` → po ok. 10 min tabela: MAE `mies` ok. 784, `dzien` ok. 723, `korekta7` ok. 789; wiersz `korekta7: nie spełnia części P2 warunku przyjęcia`; plik `docs/fig/p2_poprawka2_porownanie.md`.
3. GitHub → Actions → „Walidacja P2” → Run workflow (eksperyment: korekta) → po ok. 8 min ta sama tabela w podsumowaniu przebiegu.
4. GitHub → Actions → „Walidacja inż: warianty P2” → Run workflow → po ok. 20 min tabela AP / AUC / MAE dla czterech serii P2 (AP celu 2, schemat stały: ok. 0,71–0,72).
5. `uv run kse-p2 backtest --no-save` → walidacja z douczaniem codziennym: `lightgbm` MAE ok. 723 (`--retrain monthly`: ok. 784).
