# Zgłoszenie rozszerzeń projektu zaliczeniowego (kamień milowy – zajęcia 12)

## 1. Dane

| Pole | Wartość |
|---|---|
| Imię i nazwisko (oraz osoba w parze) | Stohodiuk Denys (indywidualnie) |
| Temat (numer i nazwa) | 5.10 Sklep internetowy (mini e-commerce) |
| Poziom tematu (ocena bazowa 3 / 4 / 5) | 5 |
| Adres repozytorium / nazwa archiwum | https://github.com/dstohodiuk/sklep-internetowy |

## 2. Stan szkieletu (samoocena)

| Wymaganie | Stan (✔ / częściowo / brak) | Uwagi |
|---|---|---|
| `uv sync` + `uv run …` działa na czystej kopii | ✔ | `uv run sklep-internetowy` |
| `README.md` z instrukcją | ✔ | także diagramy klas, statusów i bazy |
| Model domeny + własny wyjątek | ✔ | `SklepError` i 7 wyjątków pochodnych |
| Główny scenariusz działa (end-to-end) | ✔ | katalog → koszyk → kod rabatowy → zamówienie → płatność → raport |
| Liczba testów teraz / wymagana na koniec | 170 / 25 | |
| Pokrycie logiki (poziom 5, `pytest --cov`) | 97 % | cały pakiet, z pokryciem gałęzi |

## 3. Zgłaszane rozszerzenia

### Rozszerzenie 1

- **Nazwa:** REST API sklepu
- **Z listy w opisie tematu?** nie (temat 5.10 nie ma listy rozszerzeń, więc wymaga akceptacji prowadzącego). API dodaje drugi interfejs do tej samej logiki, z własną walidacją JSON i kodami HTTP.
- **Co dokładnie zostanie zrobione (3–5 zdań):** Osobny blueprint `/api/v1` udostępnia listę i szczegóły produktów, składanie zamówienia oraz odczyt zamówienia. Korzysta z tej samej klasy `SklepSerwis` co strona, więc zasady magazynu i rabatów nie są powtórzone. Wyjątki domeny są zamieniane na odpowiedzi JSON z kodami 400, 404 i 409. Udane zamówienie zwraca 201 i nagłówek `Location`.
- **Nowa technologia / technika z kursu:** REST API we Flasku (blueprint, JSON, centralna obsługa błędów)
- **Jak zostanie przetestowane:** 12 przypadków w `tests/test_api.py` przez klienta testowego Flaska i bazę w pamięci, bez mocków
- **Kryterium „gotowe”:** polecenie z README tworzy zamówienie widoczne w panelu, a zamówienie ponad stan zwraca 409
- **Szacowany nakład pracy:** … h

### Rozszerzenie 2 (opcjonalnie)

- **Nazwa:** Prognoza sprzedaży w NumPy
- **Z listy w opisie tematu?** nie (wymaga akceptacji prowadzącego). Temat wymaga raportu w Pandas, a model prognozy w NumPy wprowadza metodę najmniejszych kwadratów i ocenę na ukrytych danych.
- **Co dokładnie zostanie zrobione:** Moduł `prognoza.py` przewiduje dzienny przychód na 14 dni. Model łączy trend liniowy z efektem dnia tygodnia i jest dopasowany metodą najmniejszych kwadratów. Jakość jest mierzona na ostatnich 14 dniach, których model nie widział, i porównana ze zwykłą średnią. Wynik i wykres są widoczne w panelu.
- **Nowa technologia / technika z kursu:** NumPy (wektoryzacja, `linalg.lstsq`), wykres Matplotlib
- **Jak zostanie przetestowane:** 5 testów prognozy w `tests/test_raporty.py`, w tym odtworzenie szeregu o znanym trendzie, oraz test wykresu
- **Kryterium „gotowe”:** panel pokazuje prognozę, jej błąd i błąd średniej, a przy zbyt krótkiej historii aplikacja działa bez prognozy
- **Szacowany nakład pracy:** … h

## 4. Ryzyka i plan do zajęć 13

- Największe ryzyko / niewiadoma: prognoza zakłada stały trend, więc nie przewidzi świąt ani promocji.
- Co zrobię do zajęć 13 (wersja kandydująca): sprawdzę projekt na innym komputerze i poprawię uwagi prowadzącego.

## 5. Decyzja prowadzącego (wypełnia prowadzący)

| Rozszerzenie | Decyzja (przyjęte / przyjęte z modyfikacją / odrzucone) | Możliwy wpływ na ocenę | Uwagi |
|---|---|---|---|
| 1 | | +0,5 / +1 | |
| 2 | | +0,5 / +1 | |

Data: ……………… Podpis / akceptacja w systemie: ………………
