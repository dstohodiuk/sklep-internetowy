from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest
from conftest import DANE
from matplotlib.figure import Figure

from sklep_internetowy import raporty, wykresy
from sklep_internetowy.model import StatusZamowienia
from sklep_internetowy.prognoza import macierz_cech, ocen_prognoze, prognozuj
from sklep_internetowy.wyjatki import ZaMaloDanychError

OD, DO = date(2026, 3, 1), date(2026, 3, 3)


@pytest.fixture
def zamowienia():
    return pd.DataFrame(
        {
            "zamowienie_id": [1, 2, 3, 4, 5],
            "data": pd.to_datetime(
                [
                    "2026-03-01 10:00",
                    "2026-03-01 23:59",
                    "2026-03-03 23:59",
                    "2026-03-03 12:00",
                    "2026-02-28 12:00",
                ]
            ),
            "status": ["opłacone", "dostarczone", "wysłane", "anulowane", "opłacone"],
            "razem_gr": [1000, 2000, 4000, 9999, 7777],
            "rabat_gr": [0, 100, 0, 0, 0],
            "kod": [None, "A", None, None, None],
        }
    )


@pytest.fixture
def pozycje():
    return pd.DataFrame(
        {
            "nazwa": ["Kawa", "Kubek", "Kawa", "Herbata"],
            "kategoria": ["Kawa", "Naczynia", "Kawa", "Herbata"],
            "ilosc": [1, 1, 2, 1],
            "wartosc_gr": [1000, 2500, 2000, 500],
        }
    )


def test_okres_obejmuje_cale_dni_i_tylko_sprzedaz(zamowienia):
    kopia = zamowienia.copy(deep=True)
    wynik = raporty.sprzedaz_w_okresie(zamowienia, OD, DO)
    assert wynik["zamowienie_id"].tolist() == [1, 2, 3]
    pd.testing.assert_frame_equal(zamowienia, kopia)


def test_wskazniki(zamowienia):
    wynik = raporty.wskazniki(raporty.sprzedaz_w_okresie(zamowienia, OD, DO))
    assert wynik == {"liczba": 3, "przychod_gr": 7000, "srednia_gr": 2333, "rabaty_gr": 100}


def test_wskazniki_bez_sprzedazy(zamowienia):
    assert raporty.wskazniki(zamowienia.iloc[:0])["srednia_gr"] == 0


def test_przychod_dzienny_uzupelnia_puste_dni(zamowienia):
    sprzedaz = raporty.sprzedaz_w_okresie(zamowienia, OD, DO)
    dzienny = raporty.przychod_dzienny(sprzedaz, OD, DO)
    assert dzienny["przychod_gr"].tolist() == [3000, 0, 4000]
    assert dzienny["zamowienia"].tolist() == [2, 0, 1]


def test_bestsellery_i_kategorie(pozycje):
    najlepsze = raporty.bestsellery(pozycje, 2)
    assert najlepsze["nazwa"].tolist() == ["Kawa", "Kubek"]
    assert najlepsze["sztuki"].tolist() == [3, 1]
    kategorie = raporty.sprzedaz_kategorii(pozycje)
    assert kategorie["udzial"].tolist() == [50.0, 41.7, 8.3]


def test_skutecznosc_promocji(zamowienia):
    sprzedaz = raporty.sprzedaz_w_okresie(zamowienia, OD, DO)
    wynik = raporty.skutecznosc_promocji(sprzedaz)
    oczekiwane = pd.DataFrame(
        {
            "kod": ["bez kodu", "A"],
            "zamowienia": [2, 1],
            "przychod_gr": [5000, 2000],
            "rabat_gr": [0, 100],
            "udzial": [66.7, 33.3],
            "srednia_gr": [2500, 2000],
            "przychod_na_zl": [np.nan, 20.0],
        }
    )
    pd.testing.assert_frame_equal(wynik, oczekiwane, check_dtype=False)
    assert raporty.skutecznosc_promocji(sprzedaz.iloc[:0]).empty


def test_eksport_csv_dla_polskiego_excela(zamowienia):
    sprzedaz = raporty.sprzedaz_w_okresie(zamowienia, OD, DO)
    dane = raporty.do_csv(raporty.przychod_dzienny(sprzedaz, OD, DO))
    assert dane.startswith(b"\xef\xbb\xbf")
    assert dane.decode("utf-8-sig").splitlines()[1] == "2026-03-01;2;30,00"


def test_ramki_z_bazy(serwis, kawa, kubek):
    z = serwis.zloz_zamowienie({kawa.id: 2, kubek.id: 1}, teraz=datetime(2026, 3, 2, 15), **DANE)
    serwis.zmien_status(z, StatusZamowienia.OPLACONE)
    pozycje = raporty.sprzedaz_w_okresie(raporty.ramka_pozycji(serwis.sesja), OD, DO)
    assert pozycje["wartosc_gr"].sum() == z.produkty_gr
    zamowienia = raporty.sprzedaz_w_okresie(raporty.ramka_zamowien(serwis.sesja), OD, DO)
    assert zamowienia["razem_gr"].tolist() == [z.razem_gr]


def test_baza_zwraca_tylko_zamowienia_z_okresu(serwis, kawa):
    chwile = [
        datetime(2026, 2, 28, 23, 59, 59),
        datetime(2026, 3, 1),
        datetime(2026, 3, 3, 23, 59, 59),
        datetime(2026, 3, 4),
    ]
    for teraz in chwile:
        serwis.zloz_zamowienie({kawa.id: 1}, teraz=teraz, **DANE)
    for ramka in (raporty.ramka_zamowien, raporty.ramka_pozycji):
        assert ramka(serwis.sesja, OD, DO)["data"].tolist() == chwile[1:3]
        assert len(ramka(serwis.sesja)) == 4


def test_puste_ramki_z_bazy(serwis):
    df = raporty.sprzedaz_w_okresie(raporty.ramka_zamowien(serwis.sesja), OD, DO)
    assert raporty.przychod_dzienny(df, OD, DO)["przychod_gr"].tolist() == [0, 0, 0]


# ------------------------------------------------------- prognoza (rozszerzenie 2)


def szereg(dni, start=0):
    """Dokładny trend +10 dziennie i +500 w soboty (szereg zaczyna się w środę)."""
    t = np.arange(start, start + dni)
    return 1000 + 10 * t + 500 * ((t + 2) % 7 == 5)


def test_prognoza_odtwarza_trend_i_dzien_tygodnia():
    wynik = prognozuj(szereg(42), dzien_tygodnia=2, horyzont=14)
    np.testing.assert_allclose(wynik.wartosci, szereg(14, start=42))
    assert wynik.trend_dzienny == pytest.approx(10)


def test_prognoza_nie_jest_ujemna():
    malejacy = np.linspace(1000, 0, 30)
    assert (prognozuj(malejacy, 0, 30).wartosci >= 0).all()


def test_macierz_cech():
    x = macierz_cech(0, 7, 0)
    assert x.shape == (7, 8)
    assert x[0, 2:].sum() == 0  # poniedziałek to poziom odniesienia
    np.testing.assert_array_equal(x[1:, 2:], np.eye(6))


def test_model_lepszy_od_sredniej_gdy_jest_trend():
    assert ocen_prognoze(szereg(60), 2).lepszy_od_sredniej


def test_za_malo_danych():
    with pytest.raises(ZaMaloDanychError):
        prognozuj(np.ones(20), 0)
    with pytest.raises(ZaMaloDanychError):
        ocen_prognoze(np.ones(34), 0)


# ----------------------------------------------------------------------- wykresy


def test_wykresy_zwracaja_figure():
    dzienny = pd.DataFrame(
        {"data": pd.date_range("2026-01-01", periods=30), "przychod_gr": np.arange(30) * 100}
    )
    fig = wykresy.wykres_przychodu(dzienny)
    assert isinstance(fig, Figure)
    np.testing.assert_allclose(fig.axes[0].lines[0].get_ydata(), np.arange(30))

    prognoza = wykresy.wykres_prognozy(dzienny, np.full(14, 5000))
    assert [linia.get_label() for linia in prognoza.axes[0].lines] == ["Sprzedaż", "Prognoza"]
    assert b"<svg" in wykresy.do_svg(prognoza)


def test_wykres_slupkowy(pozycje):
    df = raporty.sprzedaz_kategorii(pozycje)
    os = wykresy.wykres_slupkowy(df["kategoria"], df["wartosc_gr"]).axes[0]
    assert [s.get_width() for s in os.patches] == [30, 25, 5]
