from datetime import date, datetime, timedelta

import pytest
from conftest import DANE, dodaj
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from sklep_internetowy.baza import Baza
from sklep_internetowy.model import StatusZamowienia
from sklep_internetowy.modele import PozycjaZamowienia, Wariant
from sklep_internetowy.serwis import SklepSerwis
from sklep_internetowy.wyjatki import (
    BladWalidacjiError,
    BrakMagazynowyError,
    DuplikatError,
    KodRabatowyError,
    NiepoprawnyStanTransakcjiError,
    NieZnalezionoError,
)

S = StatusZamowienia


def test_duplikaty_zglaszaja_wyjatek_domeny(serwis, kawa):
    pid = kawa.produkt_id
    with pytest.raises(DuplikatError):  # to samo SKU
        serwis.zapisz_wariant(pid, sku="kaw-1", nazwa="1 kg", cena_gr=1, stan=1)
    with pytest.raises(DuplikatError):  # ta sama nazwa wariantu
        serwis.zapisz_wariant(pid, sku="KAW-2", nazwa="250 g", cena_gr=1, stan=1)
    with pytest.raises(DuplikatError):  # ta sama nazwa produktu
        serwis.zapisz_produkt(nazwa="Kawa Żółta", kategoria="Kawa")
    assert len(serwis.produkty()) == 1  # sesja nadal działa


def test_warianty_maja_wlasne_ceny_i_stany(serwis, kawa):
    kilo = serwis.zapisz_wariant(kawa.produkt_id, sku="KAW-1K", nazwa="1 kg", cena_gr=900, stan=3)
    produkt = kawa.produkt
    assert (produkt.cena_od_gr, produkt.stan) == (900, 13)
    z = serwis.zloz_zamowienie({kawa.id: 1, kilo.id: 2}, **DANE)
    assert (kawa.stan, kilo.stan) == (9, 1)
    assert [p.nazwa for p in z.pozycje] == ["Kawa Żółta, 250 g", "Kawa Żółta, 1 kg"]


def test_wariant_innego_produktu(serwis, kawa, kubek):
    with pytest.raises(NieZnalezionoError):
        serwis.zapisz_wariant(kawa.produkt_id, wariant_id=kubek.id, sku="X", cena_gr=1, stan=1)


def test_produkt_bez_wariantow_nie_jest_w_sklepie(serwis):
    serwis.zapisz_produkt(nazwa="Pusty", kategoria="Kawa")
    assert serwis.produkty() == []
    assert len(serwis.produkty(tylko_aktywne=False)) == 1


def test_edycja_produktu_i_wariantu(serwis, kawa):
    pid = kawa.produkt_id
    serwis.zapisz_produkt(produkt_id=pid, nazwa="Nowa", kategoria="Herbata")
    serwis.zapisz_wariant(pid, wariant_id=kawa.id, sku="KAW-9", cena_gr=1, stan=3)
    assert (kawa.pelna_nazwa, kawa.stan, kawa.produkt.kategoria.nazwa) == ("Nowa", 3, "Herbata")


@pytest.mark.parametrize("zmiana", [{"nazwa": " "}, {"kolor": "red"}, {"nazwa": "X" * 101}])
def test_walidacja_produktu(serwis, zmiana):
    with pytest.raises(BladWalidacjiError):
        serwis.zapisz_produkt(**{"nazwa": "A", "kategoria": "A"} | zmiana)


@pytest.mark.parametrize("zmiana", [{"cena_gr": 0}, {"stan": -1}, {"sku": " "}, {"sku": "X" * 21}])
def test_walidacja_wariantu(serwis, kawa, zmiana):
    with pytest.raises(BladWalidacjiError):
        serwis.zapisz_wariant(kawa.produkt_id, **{"sku": "A", "cena_gr": 1, "stan": 1} | zmiana)


@pytest.mark.parametrize("liczba", [1, 30])
def test_katalog_nie_ma_problemu_n_plus_1(baza, serwis, liczba):
    """Liczba zapytań SQL nie zależy od liczby produktów."""
    for nr in range(liczba):
        dodaj(serwis, f"S{nr}", f"Produkt {nr}", 100, 1)
    serwis.sesja.expunge_all()
    zapytania = []
    event.listen(baza.silnik, "before_cursor_execute", lambda *a: zapytania.append(a[2]))
    for p in serwis.produkty():
        assert (p.kategoria.nazwa, p.cena_od_gr) == ("Kawa", 100)
    assert len(zapytania) == 2


def test_niski_stan(serwis, kawa, kubek):
    assert serwis.niski_stan() == [kubek]


def test_baza_pilnuje_ujemnego_stanu(serwis, kawa):
    kawa.stan = -1
    with pytest.raises(IntegrityError):
        serwis.sesja.commit()


def test_baza_pilnuje_kluczy_obcych(serwis):
    serwis.sesja.add(PozycjaZamowienia(zamowienie_id=9, wariant_id=9, nazwa="", cena_gr=1, ilosc=1))
    with pytest.raises(IntegrityError):
        serwis.sesja.commit()


def test_szukanie_ignoruje_wielkosc_polskich_liter(serwis, kawa, kubek):
    assert serwis.produkty("żÓŁTA") == [kawa.produkt]
    assert serwis.produkty("jaśmin") == [kawa.produkt]


def test_filtr_kategorii_i_sortowanie(serwis, kawa, kubek):
    k, n = kawa.produkt, kubek.produkt
    assert serwis.produkty(kategoria_id=n.kategoria_id) == [n]
    assert serwis.produkty(sortuj="cena-rosnaco") == [n, k]
    assert serwis.produkty(sortuj="cena-malejaco") == [k, n]


def test_zamowienie_zmniejsza_stan_i_zapisuje_kwoty(serwis, kawa, kubek):
    z = serwis.zloz_zamowienie({kawa.id: 2, kubek.id: 1}, **DANE)
    assert (kawa.stan, kubek.stan) == (8, 1)
    assert (z.produkty_gr, z.dostawa_gr, z.razem_gr) == (13_000, 1499, 14_499)
    assert z.stan is S.NOWE
    assert serwis.zamowienie(z.numer) is z


def test_zmiana_ceny_nie_zmienia_starego_zamowienia(serwis, kawa):
    z = serwis.zloz_zamowienie({kawa.id: 1}, **DANE)
    kawa.cena_gr = 9999
    serwis.sesja.commit()
    assert z.pozycje[0].cena_gr == 5000


def test_brak_towaru_wycofuje_cale_zamowienie(serwis, kawa, kubek):
    with pytest.raises(BrakMagazynowyError) as info:
        serwis.zloz_zamowienie({kawa.id: 1, kubek.id: 3}, **DANE)
    assert (info.value.zadano, info.value.dostepne) == (3, 2)
    assert kawa.stan == 10  # pierwsza pozycja też wróciła na magazyn
    assert serwis.zamowienia() == []


def test_ostatniej_sztuki_nie_kupi_dwoch_klientow(tmp_path):
    """Drugi klient ma w pamięci stary stan magazynu, ale decyduje baza."""
    baza = Baza(tmp_path / "sklep.db")
    baza.utworz_tabele()
    with baza.sesja() as s1, baza.sesja() as s2:
        pierwszy, drugi = SklepSerwis(s1), SklepSerwis(s2)
        pid = dodaj(pierwszy, "A", "A", 100, 1).id
        assert drugi.wariant(pid).stan == 1
        s2.rollback()
        pierwszy.zloz_zamowienie({pid: 1}, **DANE)
        with pytest.raises(BrakMagazynowyError):
            drugi.zloz_zamowienie({pid: 1}, **DANE)
        assert s1.get(Wariant, pid).stan == 0
    baza.zamknij()


@pytest.mark.parametrize(
    "zmiana", [{"klient": " "}, {"adres": ""}, {"email": "bez-malpy"}, {"klient": "x" * 101}]
)
def test_walidacja_danych_klienta(serwis, kawa, zmiana):
    with pytest.raises(BladWalidacjiError):
        serwis.zloz_zamowienie({kawa.id: 1}, **DANE | zmiana)


def test_pusty_koszyk_i_nieistniejacy_produkt(serwis, kawa):
    with pytest.raises(BladWalidacjiError):
        serwis.zloz_zamowienie({}, **DANE)
    with pytest.raises(NieZnalezionoError):
        serwis.zloz_zamowienie({kawa.id: 1, 999: 1}, **DANE)


def test_anulowanie_oddaje_towar_i_kod(serwis, kawa):
    kod = serwis.dodaj_kod("RAZ", "procent", 10, limit_uzyc=1)
    z = serwis.zloz_zamowienie({kawa.id: 4}, kod="raz", **DANE)
    assert (kawa.stan, kod.uzyto, z.rabat_gr) == (6, 1, 2000)
    serwis.zmien_status(z, S.ANULOWANE)
    assert (kawa.stan, kod.uzyto) == (10, 0)
    with pytest.raises(NiepoprawnyStanTransakcjiError):
        serwis.zmien_status(z, S.ANULOWANE)
    assert kawa.stan == 10


def test_historia_statusow(serwis, kawa):
    z = serwis.zloz_zamowienie({kawa.id: 1}, **DANE)
    for status in (S.OPLACONE, S.WYSLANE, S.DOSTARCZONE):
        serwis.zmien_status(z, status)
    assert [h.status for h in z.historia] == ["nowe", "opłacone", "wysłane", "dostarczone"]
    assert serwis.liczba_wg_statusu() == {"dostarczone": 1}


def test_rownolegla_zmiana_statusu_jest_wykrywana(serwis, kawa, monkeypatch):
    z = serwis.zloz_zamowienie({kawa.id: 1}, **DANE)
    serwis.zmien_status(z, S.ANULOWANE)
    # Symulacja: ten proces wciąż widzi status sprzed anulowania.
    monkeypatch.setattr(type(z), "stan", property(lambda _: S.NOWE))
    with pytest.raises(NiepoprawnyStanTransakcjiError):
        serwis.zmien_status(z, S.ANULOWANE)
    assert kawa.stan == 10


def test_kod_dziala_do_konca_ostatniego_dnia(serwis):
    dzis = date(2026, 1, 10)
    serwis.dodaj_kod("ZIMA", "procent", 10, wazny_do=dzis)
    assert serwis.znajdz_kod(" zima ", 100, dzis).kod == "ZIMA"
    with pytest.raises(KodRabatowyError, match="wygasł"):
        serwis.znajdz_kod("ZIMA", 100, dzis + timedelta(days=1))


def test_nieznany_kod_i_minimalna_wartosc(serwis):
    serwis.dodaj_kod("DUZY", "kwota", 2000, min_wartosc_gr=15_000)
    with pytest.raises(KodRabatowyError, match="Nie ma"):
        serwis.znajdz_kod("BRAK", 100)
    with pytest.raises(KodRabatowyError, match="działa od"):
        serwis.znajdz_kod("DUZY", 14_999)


def test_wyczerpany_kod_wycofuje_zamowienie(serwis, kawa):
    serwis.dodaj_kod("RAZ", "dostawa", limit_uzyc=1)
    pierwsze = serwis.zloz_zamowienie({kawa.id: 1}, kod="RAZ", **DANE)
    assert pierwsze.razem_gr == 5000
    with pytest.raises(KodRabatowyError, match="Limit"):
        serwis.zloz_zamowienie({kawa.id: 1}, kod="RAZ", **DANE)
    assert kawa.stan == 9


def test_bledne_i_powtorzone_kody(serwis):
    serwis.dodaj_kod("RAZ", "procent", 5)
    with pytest.raises(DuplikatError):
        serwis.dodaj_kod("raz", "procent", 5)
    with pytest.raises(BladWalidacjiError):
        serwis.dodaj_kod("A B", "procent", 5)
    with pytest.raises(BladWalidacjiError):
        serwis.dodaj_kod("ZERO", "procent", 5, limit_uzyc=0)


def test_numer_zamowienia_zawiera_rok(serwis, kawa):
    z = serwis.zloz_zamowienie({kawa.id: 1}, teraz=datetime(2025, 3, 1, 12), **DANE)
    assert z.numer.startswith("2025-")
