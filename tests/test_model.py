import pytest

from sklep_internetowy.model import Koszyk, PozycjaKoszyka, StatusZamowienia, sprawdz_ilosc
from sklep_internetowy.pieniadze import formatuj_zl, parsuj_zl
from sklep_internetowy.rabaty import (
    DarmowaDostawa,
    DwaWCenieJednego,
    Rabat,
    RabatKwotowy,
    RabatProcentowy,
)
from sklep_internetowy.rabaty import utworz_rabat as utworz
from sklep_internetowy.wyjatki import (
    BladWalidacjiError,
    BrakMagazynowyError,
    KodRabatowyError,
    NiepoprawnyStanTransakcjiError,
    SklepError,
)

S = StatusZamowienia


@pytest.mark.parametrize(
    ("wyjatek", "wbudowany"),
    [
        (BrakMagazynowyError, ValueError),
        (NiepoprawnyStanTransakcjiError, RuntimeError),
        (KodRabatowyError, ValueError),
    ],
)
def test_wyjatki_dziedzicza_po_bazie_i_wbudowanym(wyjatek, wbudowany):
    assert issubclass(wyjatek, SklepError)
    assert issubclass(wyjatek, wbudowany)


@pytest.mark.parametrize(
    ("tekst", "grosze"),
    [("54,90", 5490), ("54.9", 5490), ("1 234,56 zł", 123456), ("7", 700), ("0,29", 29)],
)
def test_parsuj_zl(tekst, grosze):
    assert parsuj_zl(tekst) == grosze


@pytest.mark.parametrize("tekst", ["", "abc", "1,999", "-5", "nan", "inf", "1,2,3", "1e20"])
def test_parsuj_zl_odrzuca_bledne_kwoty(tekst):
    with pytest.raises(BladWalidacjiError):
        parsuj_zl(tekst)


def test_formatowanie_i_parsowanie_sa_odwrotne():
    assert formatuj_zl(123456) == "1\u00a0234,56\u00a0zł"
    assert parsuj_zl(formatuj_zl(123456)) == 123456


KOSZYK = [PozycjaKoszyka(1, "A", 2000, 3), PozycjaKoszyka(2, "B", 4000, 1)]  # 100 zł


@pytest.mark.parametrize(
    ("rabat", "oczekiwany"),
    [
        (RabatProcentowy(10), 1000),
        (RabatProcentowy(100), 10_000),
        (RabatKwotowy(2000), 2000),
        (RabatKwotowy(50_000), 10_000),  # nie więcej niż wartość produktów
        (DarmowaDostawa(), 1499),
        (DwaWCenieJednego(), 2000),  # z trzech sztuk A jedna gratis, B bez pary
    ],
)
def test_strategie_rabatow(rabat, oczekiwany):
    assert isinstance(rabat, Rabat)
    assert Koszyk(KOSZYK, rabat).rabat_gr == oczekiwany


@pytest.mark.parametrize(("sztuki", "platne"), [(1, 1), (2, 1), (3, 2), (4, 2)])
def test_dwa_w_cenie_jednego(sztuki, platne):
    koszyk = Koszyk([PozycjaKoszyka(1, "A", 30_000, sztuki)], DwaWCenieJednego())
    assert koszyk.razem_gr == platne * 30_000


def test_rabat_procentowy_zaokragla_do_grosza():
    assert Koszyk([PozycjaKoszyka(1, "A", 333, 1)], RabatProcentowy(15)).rabat_gr == 50  # 49,95


@pytest.mark.parametrize(
    ("rodzaj", "wartosc"), [("procent", 0), ("procent", 101), ("kwota", 0), ("gratis", 5)]
)
def test_fabryka_odrzuca_bledne_rabaty(rodzaj, wartosc):
    with pytest.raises(BladWalidacjiError):
        utworz(rodzaj, wartosc)


def test_koszyk_liczy_sume_z_dostawa_i_rabatem():
    koszyk = Koszyk(
        [PozycjaKoszyka(1, "A", 5000, 2), PozycjaKoszyka(2, "B", 3000, 1)], RabatProcentowy(10)
    )
    assert len(koszyk) == 3
    assert (koszyk.produkty_gr, koszyk.dostawa_gr, koszyk.rabat_gr) == (13_000, 1499, 1300)
    assert koszyk.razem_gr == 13_199


@pytest.mark.parametrize(("cena", "dostawa"), [(19_999, 1499), (20_000, 0)])
def test_prog_darmowej_dostawy(cena, dostawa):
    assert Koszyk([PozycjaKoszyka(1, "A", cena, 1)]).dostawa_gr == dostawa


def test_pusty_koszyk_nic_nie_kosztuje():
    assert Koszyk().razem_gr == 0


@pytest.mark.parametrize("ilosc", [0, -1, 100, "x", None, 1.5, True])
def test_niepoprawna_ilosc(ilosc):
    with pytest.raises(BladWalidacjiError):
        sprawdz_ilosc(ilosc)


DOZWOLONE = {
    (S.NOWE, S.OPLACONE),
    (S.NOWE, S.ANULOWANE),
    (S.OPLACONE, S.WYSLANE),
    (S.OPLACONE, S.ANULOWANE),
    (S.WYSLANE, S.DOSTARCZONE),
}


@pytest.mark.parametrize("obecny", S)
@pytest.mark.parametrize("nowy", S)
def test_wszystkie_przejscia_statusow(obecny, nowy):
    if (obecny, nowy) in DOZWOLONE:
        obecny.sprawdz_przejscie(nowy)
    else:
        with pytest.raises(NiepoprawnyStanTransakcjiError):
            obecny.sprawdz_przejscie(nowy)
