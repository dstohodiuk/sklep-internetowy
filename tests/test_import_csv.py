from pathlib import Path

import pandas as pd
import pytest

from sklep_internetowy.import_csv import wczytaj_csv, wyczysc_produkty
from sklep_internetowy.wyjatki import BladWalidacjiError

PLIK = Path(__file__).with_name("dane_brudne.csv")


@pytest.fixture
def brudne():
    return wczytaj_csv(PLIK.read_bytes())


def test_czyszczenie_brudnego_pliku(brudne):
    wynik = wyczysc_produkty(brudne)
    oczekiwane = pd.DataFrame(
        {
            "sku": ["A-1", "B-2"],
            "nazwa": ["Kawa testowa", "Herbata"],
            "kategoria": ["Kawa", "Herbata"],
            "cena_gr": [5490, 2850],
            "stan": [7, 0],
            "opis": ["Nowszy wiersz", ""],
            "kolor": ["", ""],
        }
    )
    pd.testing.assert_frame_equal(wynik.produkty, oczekiwane, check_dtype=False)
    assert (wynik.odrzucone, wynik.duplikaty) == (6, 1)


def test_czyszczenie_nie_zmienia_wejscia(brudne):
    kopia = brudne.copy(deep=True)
    wyczysc_produkty(brudne)
    pd.testing.assert_frame_equal(brudne, kopia)


def test_brak_wymaganej_kolumny():
    with pytest.raises(BladWalidacjiError, match="cena"):
        wyczysc_produkty(
            pd.DataFrame({"sku": ["A"], "nazwa": ["A"], "kategoria": [""], "stan": [1]})
        )


@pytest.mark.parametrize(
    "dane",
    [
        "sku,nazwa,kategoria,cena,stan\nA,Żurek,Kawa,5.5,1\n".encode(),
        "sku;nazwa;kategoria;cena;stan\nA;Żurek;Kawa;5,5;1\n".encode("cp1250"),
        "sku;nazwa;kategoria;cena;stan\nA;Żurek;Kawa;5,5;1\n".encode("utf-8-sig"),
    ],
)
def test_rozne_separatory_i_kodowania(dane):
    produkt = wyczysc_produkty(wczytaj_csv(dane)).produkty.iloc[0]
    assert (produkt["nazwa"], produkt["cena_gr"]) == ("Żurek", 550)


def test_pusty_plik():
    with pytest.raises(BladWalidacjiError):
        wczytaj_csv(b"")


def test_import_dodaje_i_aktualizuje(serwis, brudne):
    czyste = wyczysc_produkty(brudne).produkty
    assert serwis.importuj_produkty(czyste) == (2, 0)
    # Drugi plik bez opisów nie może skasować istniejących.
    assert serwis.importuj_produkty(czyste.assign(stan=50, opis="")) == (0, 2)
    kawa = serwis.produkty("Kawa testowa")[0]
    assert (kawa.stan, kawa.opis) == (50, "Nowszy wiersz")
