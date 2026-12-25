# Optymalizacja: pomiary przed i po

Pomiar: `uv run python benchmarki/pomiar.py`. Skrypt sprawdza, że obie wersje dają ten sam wynik,
podaje najlepszy czas z 5 prób (`timeit`) i profil wersji prostych (`cProfile`). Baza jest w pamięci:
500 produktów z 1000 wariantów i 20 000 zamówień z 365 dni.

| Miejsce | Wersja prosta | Wersja w projekcie | Przyspieszenie |
|---|---|---|---|
| Katalog, 500 produktów | 92,6 ms, 502 zapytania SQL | 12,4 ms, 2 zapytania | 7,5× |
| Raport za 30 dni | 148,2 ms | 14,6 ms | 10,2× |
| Macierz cech prognozy, 100 000 dni | 112,4 ms | 5,3 ms | 21,4× |

Czasy zależą od komputera (tu Windows 11, Python 3.14). Liczba zapytań jest stała.

## 1. Katalog: problem N+1

Profil pokazał, że prawie cały czas zajmuje `cena_od_gr`, bo dla każdego produktu osobne zapytanie
pobierało jego warianty. `SklepSerwis.produkty` używa `selectinload` dla wariantów i `joinedload` dla
kategorii. Test `test_katalog_nie_ma_problemu_n_plus_1` pilnuje, żeby liczba zapytań nie rosła.

## 2. Raport: tylko potrzebne dane

W profilu dominowało tworzenie 20 000 obiektów ORM (`loading.py`). Samo przejście na kolumny i Pandas
dało tylko 1,3×, bo program nadal czytał całą historię. Dopiero filtr dat w SQL, korzystający
z indeksu na `zamowienia.utworzono`, przyniósł dziesięciokrotną poprawę.

## 3. Prognoza: wektoryzacja

Pętla po dniach została zastąpiona porównaniem całych tablic NumPy (`macierz_cech`). Przy 90 dniach,
których używa panel, różnica jest niezauważalna. Znaczenie ma dopiero przy długich szeregach.
