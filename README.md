# Ziarno i Liść: sklep internetowy (mini e-commerce)

Projekt zaliczeniowy z przedmiotu **Programowanie w języku Python**

| | |
|---|---|
| Temat | 5.10 Sklep internetowy (mini e-commerce) |
| Poziom | 5 (ambitny), indywidualnie |
| Autor | Stohodiuk Denys |
| Technologie | Flask, SQLAlchemy (SQLite), Pandas, NumPy, Matplotlib, pytest, pytest-cov |

Sklep z kawą i herbatą. Klient przegląda katalog, wypełnia koszyk, używa kodu rabatowego i składa
zamówienie. Administrator prowadzi magazyn, zmienia statusy zamówień i ogląda raporty sprzedaży.

![Katalog](docs/katalog.png)

## Uruchomienie

Potrzebny jest tylko [`uv`](https://docs.astral.sh/uv/getting-started/installation/).

```pwsh
uv sync
uv run sklep-internetowy
```

Sklep działa pod adresem <http://127.0.0.1:5000>, a panel pod <http://127.0.0.1:5000/admin>
(hasło: `admin`). Przy pierwszym uruchomieniu powstaje baza z wymyślonymi produktami i zamówieniami
z ostatnich 90 dni. Aby zacząć od nowa, usuń plik `instance/sklep.db`.

| Polecenie | Działanie |
|---|---|
| `uv run sklep-internetowy start --port 8000` | serwer na innym porcie |
| `uv run sklep-internetowy raport --dni 30` | raport sprzedaży w konsoli |
| `uv run pytest` | testy |
| `uv run pytest --cov` | testy z pomiarem pokrycia |
| `uv run python benchmarki/pomiar.py` | pomiary wydajności i profil |
| `uv run ruff check` | kontrola stylu kodu |

Ustawienia można zmienić zmiennymi środowiskowymi: `SKLEP_HASLO_ADMINA`, `SKLEP_BAZA` (ścieżka do
pliku bazy) i `SKLEP_SECRET_KEY`.

**Kody do wypróbowania:** `KAWA10` (−10%), `MINUS20` (−20 zł od 150 zł), `DUET` (2 w cenie 1),
`DOSTAWA0` (darmowa dostawa), `LATO` (wygasły, pokazuje obsługę błędu).

## Struktura

```text
src/sklep_internetowy/
├── wyjatki.py      hierarchia wyjątków domeny
├── pieniadze.py    kwoty w groszach: odczyt i formatowanie
├── rabaty.py       strategie rabatowe (dziedziczenie, polimorfizm)
├── model.py        koszyk i statusy zamówienia
├── modele.py       tabele SQLAlchemy
├── baza.py         połączenie z SQLite
├── serwis.py       logika sklepu i transakcje
├── import_csv.py   czyszczenie cennika CSV (Pandas)
├── raporty.py      raporty sprzedaży (Pandas)
├── prognoza.py     prognoza przychodu (NumPy)
├── wykresy.py      wykresy zwracające Figure (Matplotlib)
├── demo.py         dane demonstracyjne
├── cli.py          polecenie sklep-internetowy
└── web/            fabryka aplikacji Flask, blueprinty sklep / admin / api, szablony
tests/              testy pytest
benchmarki/         pomiary wydajności
docs/               opis optymalizacji, zgłoszenie rozszerzeń, zrzuty ekranu
```

Widoki tylko odczytują żądanie, wołają `SklepSerwis` i wybierają odpowiedź. Strona, API i dane demo
używają więc tej samej logiki.

## Model domeny

```mermaid
classDiagram
    class Rabat {
        <<abstract>>
        +oblicz(koszyk) int
        +opis str
    }
    Rabat <|-- RabatProcentowy
    Rabat <|-- RabatKwotowy
    Rabat <|-- DarmowaDostawa
    Rabat <|-- DwaWCenieJednego
    class Koszyk {
        +produkty_gr
        +dostawa_gr
        +rabat_gr
        +razem_gr
    }
    Koszyk *-- "0..*" PozycjaKoszyka
    Koszyk o-- "0..1" Rabat
    SklepSerwis ..> Koszyk : buduje
    SklepSerwis ..> StatusZamowienia : sprawdza przejścia
```

- **Dziedziczenie i polimorfizm:** koszyk woła `rabat.oblicz(...)` i nie zna rodzaju rabatu.
- **Produkt i wariant:** produkt ma wspólny opis, a cenę, SKU i stan magazynowy ma wariant
  (np. 250 g i 1 kg).
- **Kompozycja:** `Koszyk` składa się z obiektów `PozycjaKoszyka`.

### Wyjątki

```mermaid
classDiagram
    Exception <|-- SklepError
    SklepError <|-- BrakMagazynowyError
    SklepError <|-- NiepoprawnyStanTransakcjiError
    SklepError <|-- KodRabatowyError
    SklepError <|-- BladWalidacjiError
    SklepError <|-- DuplikatError
    SklepError <|-- NieZnalezionoError
    SklepError <|-- ZaMaloDanychError
    ValueError <|-- BrakMagazynowyError
    ValueError <|-- KodRabatowyError
    RuntimeError <|-- NiepoprawnyStanTransakcjiError
```

### Statusy zamówienia

```mermaid
stateDiagram-v2
    [*] --> nowe
    nowe --> opłacone
    nowe --> anulowane
    opłacone --> wysłane
    opłacone --> anulowane
    wysłane --> dostarczone
```

Każde inne przejście zgłasza `NiepoprawnyStanTransakcjiError`. Anulowanie oddaje towar do magazynu
i zwalnia użycie kodu rabatowego.

## Baza danych

```mermaid
erDiagram
    kategorie ||--o{ produkty : zawiera
    produkty ||--o{ warianty : "ma"
    warianty ||--o{ pozycje_zamowien : "jest w"
    zamowienia ||--|{ pozycje_zamowien : "składa się z"
    kody_rabatowe |o--o{ zamowienia : "użyty w"
    zamowienia ||--|{ historia_statusow : "ma historię"
    kategorie {
        int id PK
        string nazwa UK
    }
    produkty {
        int id PK
        string nazwa UK
        string opis
        string kolor
        bool aktywny
        int kategoria_id FK
    }
    warianty {
        int id PK
        int produkt_id FK "UNIQUE z nazwa"
        string sku UK
        string nazwa
        int cena_gr "CHECK > 0"
        int stan "CHECK >= 0"
    }
    kody_rabatowe {
        int id PK
        string kod UK
        string rodzaj "CHECK: procent, kwota, dostawa, 2za1"
        int wartosc
        int min_wartosc_gr
        date wazny_do
        int limit_uzyc
        int uzyto "CHECK <= limit_uzyc"
    }
    zamowienia {
        int id PK
        string numer UK
        string klient
        string email
        string adres
        string status
        datetime utworzono
        int produkty_gr
        int dostawa_gr
        int rabat_gr
        int razem_gr "CHECK >= 0"
        int kod_id FK
    }
    pozycje_zamowien {
        int id PK
        int zamowienie_id FK "UNIQUE z wariant_id"
        int wariant_id FK
        string nazwa
        int cena_gr
        int ilosc "CHECK > 0"
    }
    historia_statusow {
        int id PK
        int zamowienie_id FK
        string status
        datetime kiedy
    }
```

Relacja N-N między zamówieniami i wariantami przechodzi przez `pozycje_zamowien`.

Ważniejsze decyzje:

- **Kwoty w groszach** (`int`), bo `float` gubi grosze.
- **Złożenie zamówienia to jedna transakcja.** Gdy zabraknie towaru albo kod jest nieważny, wycofywane
  są wszystkie zmiany.
- **Ostatnia sztuka:** warunek `stan >= ilosc` jest częścią `UPDATE`, więc nie kupi jej dwóch klientów.
- **Nazwa i cena są kopiowane do pozycji**, dlatego zmiana cennika nie zmienia starych zamówień.

## Raport sprzedaży i optymalizacja

Panel pokazuje przychód w czasie, najlepsze produkty, kategorie i skuteczność promocji: ile zamówień
użyło kodu, ile kosztowały rabaty i jaki przychód przypada na złotówkę rabatu.

Najwolniejsze miejsca zostały znalezione profilerem i zmierzone przed zmianą i po niej: katalog 7,5×,
raport 10×, macierz prognozy 21× szybciej. Szczegóły: [docs/optymalizacja.md](docs/optymalizacja.md).

## Rozszerzenia

Formularz zgłoszeniowy: [docs/zgloszenie_rozszerzen.md](docs/zgloszenie_rozszerzen.md).

### 1. REST API

| Metoda i adres | Działanie |
|---|---|
| `GET /api/v1/produkty?q=&kategoria=&sortuj=` | lista produktów |
| `GET /api/v1/produkty/<id>` | jeden produkt |
| `POST /api/v1/zamowienia` | nowe zamówienie (201 i nagłówek `Location`) |
| `GET /api/v1/zamowienia/<numer>` | zamówienie |

```pwsh
$dane = @{ klient="Anna"; email="anna@example.com"; adres="Warszawa"; pozycje=@(@{wariant_id=1; ilosc=2}) }
Invoke-RestMethod http://127.0.0.1:5000/api/v1/zamowienia -Method Post -ContentType application/json -Body ($dane | ConvertTo-Json)
```

Błędy mają postać `{"blad": "BrakMagazynowyError", "opis": "..."}` i kod 400, 404 albo 409.

### 2. Prognoza sprzedaży w NumPy

Panel przewiduje przychód na 14 dni z trendu liniowego i dnia tygodnia (metoda najmniejszych
kwadratów, macierz cech liczona wektorowo). Obok prognozy widać jej średni błąd na ostatnich
14 dniach, których model nie widział, oraz błąd zwykłej średniej dla porównania.

![Raporty](docs/raporty.png)

## Testy

170 testów, pokrycie 97% (`uv run pytest --cov`). Każdy test dostaje świeżą bazę w pamięci (fixtures
w `tests/conftest.py`). Testy używają parametryzacji, `tmp_path`, `monkeypatch`,
`pandas.testing.assert_frame_equal` oraz celowo zabrudzonego pliku `tests/dane_brudne.csv`.

## Ograniczenia

- Płatność jest symulowana, a sklep nie wysyła e-maili.
- Panel ma jedno wspólne hasło, bez kont użytkowników.
- `uv run sklep-internetowy` uruchamia serwer deweloperski Flaska, dostępny tylko na tym komputerze.
