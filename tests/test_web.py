import io

import pytest
from conftest import DANE

from sklep_internetowy.model import StatusZamowienia


def tekst(odpowiedz):
    return odpowiedz.get_data(as_text=True)


def test_katalog_i_wyszukiwanie(klient, kawa, kubek):
    assert "Kawa Żółta" in tekst(klient.get("/"))
    wynik = tekst(klient.get("/?q=kubek"))
    assert "Kubek" in wynik
    assert "Kawa Żółta" not in wynik
    assert "Nic nie pasuje" in tekst(klient.get("/?q=rower"))


def test_cala_sciezka_zakupu(klient, serwis, kawa):
    serwis.dodaj_kod("KAWA10", "procent", 10)
    klient.post(f"/koszyk/dodaj/{kawa.id}", {"ilosc": 2})
    assert "KAWA10" in tekst(klient.post("/koszyk/kod", {"kod": "kawa10"}))
    assert "Dane do dostawy" in tekst(klient.get("/zamowienie"))

    strona = klient.post("/zamowienie", DANE)
    assert "104,99" in tekst(strona)  # 100,00 − 10,00 + 14,99
    assert "Zapłać" in tekst(strona)

    strona = klient.post(strona.request.path + "/oplac")
    assert "Płatność przyjęta" in tekst(strona)
    serwis.sesja.expire_all()
    assert kawa.stan == 8
    assert serwis.zamowienia()[0].stan is StatusZamowienia.OPLACONE
    assert "Koszyk jest pusty" in tekst(klient.get("/koszyk"))


def test_koszyk_nie_przyjmie_wiecej_niz_w_magazynie(klient, kubek):
    klient.post(f"/koszyk/dodaj/{kubek.id}", {"ilosc": 2})
    assert "dostępne 2 szt." in tekst(klient.post(f"/koszyk/dodaj/{kubek.id}", {"ilosc": 1}))
    assert "dostępne 2 szt." in tekst(klient.post(f"/koszyk/zmien/{kubek.id}", {"ilosc": 5}))


def test_zmiana_i_usuwanie_pozycji(klient, kawa):
    klient.post(f"/koszyk/dodaj/{kawa.id}")
    assert "150,00" in tekst(klient.post(f"/koszyk/zmien/{kawa.id}", {"ilosc": 3}))
    assert "Koszyk jest pusty" in tekst(klient.post(f"/koszyk/zmien/{kawa.id}", {"usun": 1}))


def test_kod_znika_gdy_koszyk_przestaje_spelniac_warunek(klient, serwis, kawa):
    serwis.dodaj_kod("DUZY", "kwota", 1000, min_wartosc_gr=10_000)
    klient.post(f"/koszyk/dodaj/{kawa.id}", {"ilosc": 2})
    klient.post("/koszyk/kod", {"kod": "DUZY"})
    strona = klient.post(f"/koszyk/zmien/{kawa.id}", {"ilosc": 1})
    assert "Rabat został usunięty" in tekst(strona)


def test_wycofany_produkt_znika_z_koszyka(klient, serwis, kawa):
    klient.post(f"/koszyk/dodaj/{kawa.id}")
    kawa.aktywny = False
    serwis.sesja.commit()
    strona = tekst(klient.get("/koszyk"))
    assert "już nie sprzedajemy" in strona
    assert "Koszyk jest pusty" in strona


def test_bledny_formularz_zachowuje_wpisane_dane(klient, kawa):
    klient.post(f"/koszyk/dodaj/{kawa.id}")
    strona = tekst(klient.post("/zamowienie", DANE | {"email": "zly"}))
    assert "poprawny adres e-mail" in strona
    assert "Anna Testowa" in strona


@pytest.mark.parametrize(
    ("adres", "kod"),
    [("/nie-ma", 404), ("/produkt/999", 404), ("/zamowienie/X", 404), (f"/produkt/{10**30}", 400)],
)
def test_strony_bledow(klient, adres, kod):
    assert klient.get(adres).status_code == kod


def test_formularz_bez_tokenu_csrf_jest_odrzucany(klient, kawa):
    assert klient.http.post(f"/koszyk/dodaj/{kawa.id}").status_code == 400


def test_nazwa_produktu_jest_escapowana(klient, serwis):
    serwis.zapisz_produkt(sku="X", nazwa="<script>", cena_gr=1, stan=1, kategoria="Kawa")
    assert "<script>" not in tekst(klient.get("/"))


# ------------------------------------------------------------------------- panel


@pytest.mark.parametrize("adres", ["/admin/", "/admin/produkty", "/admin/raport.csv"])
def test_panel_wymaga_logowania(klient, adres):
    odpowiedz = klient.get(adres)
    assert odpowiedz.status_code == 302
    assert odpowiedz.location == "/admin/logowanie"


def test_zle_haslo_i_wylogowanie(klient, admin):
    assert "Niepoprawne hasło" in tekst(klient.post("/admin/logowanie", {"haslo": "zło"}))
    admin.post("/admin/wyloguj")
    assert admin.get("/admin/").status_code == 302


def test_panel_dodaje_i_edytuje_produkt(admin, serwis):
    dane = {
        "sku": "N-1", "nazwa": "Nowy", "kategoria": "Kawa", "cena": "12,50",
        "stan": "3", "kolor": "#112233", "aktywny": "on",
    }  # fmt: skip
    assert "Zapisano: Nowy" in tekst(admin.post("/admin/produkty/nowy", dane))
    produkt = serwis.produkty()[0]
    assert produkt.cena_gr == 1250
    formularz = admin.get(f"/admin/produkty/{produkt.id}")
    assert "12,50" in tekst(formularz)
    admin.post(f"/admin/produkty/{produkt.id}", dane | {"cena": "13"})
    assert "już istnieje" in tekst(admin.post("/admin/produkty/nowy", dane))
    assert "liczbę całkowitą" in tekst(admin.post("/admin/produkty/nowy", dane | {"stan": "x"}))
    serwis.sesja.expire_all()
    assert produkt.cena_gr == 1300


def test_panel_importuje_csv(admin, serwis):
    plik = (io.BytesIO(b"sku;nazwa;kategoria;cena;stan\nA;Kawa;Kawa;5,00;1\nB;;;;\n"), "c.csv")
    strona = admin.post("/admin/produkty/import", {"plik": plik})
    assert "dodane 1, zaktualizowane 0, odrzucone wiersze 1" in tekst(strona)
    assert "Wybierz plik" in tekst(admin.post("/admin/produkty/import"))


def test_panel_zmienia_status(admin, serwis, kawa):
    z = serwis.zloz_zamowienie({kawa.id: 1}, **DANE)
    adres = f"/admin/zamowienia/{z.numer}"
    assert z.numer in tekst(admin.get("/admin/zamowienia?status=nowe"))
    assert "Nowy status: opłacone" in tekst(admin.post(adres, {"status": "opłacone"}))
    assert "Nie można zmienić" in tekst(admin.post(adres, {"status": "dostarczone"}))
    assert admin.post(adres, {"status": "zgubione"}).status_code == 400


def test_panel_dodaje_kody(admin, serwis):
    admin.post("/admin/kody", {"kod": "ZIMA", "rodzaj": "kwota", "wartosc": "15,50"})
    admin.post("/admin/kody", {"kod": "WYSYLKA", "rodzaj": "dostawa", "wazny_do": "2030-01-01"})
    assert [k.rabat.opis for k in serwis.kody()] == [
        "darmowa dostawa",
        "−15,50\u00a0zł na produkty",
    ]
    zly = {"kod": "ZLY", "rodzaj": "procent", "wartosc": "500"}
    assert "1–100%" in tekst(admin.post("/admin/kody", zly))


def test_raporty_w_panelu(admin, serwis, kawa):
    assert "nie było sprzedaży" in tekst(admin.get("/admin/"))
    z = serwis.zloz_zamowienie({kawa.id: 1}, **DANE)
    serwis.zmien_status(z, StatusZamowienia.OPLACONE)
    strona = tekst(admin.get("/admin/?dni=7"))
    assert "64,99" in strona
    assert "Prognoza" not in strona  # za krótka historia
    for nazwa in ("przychod", "bestsellery", "kategorie"):
        odpowiedz = admin.get(f"/admin/wykres/{nazwa}.svg")
        assert odpowiedz.mimetype == "image/svg+xml"
    assert admin.get("/admin/wykres/prognoza.svg").status_code == 400
    assert admin.get("/admin/wykres/inny.svg").status_code == 404
    assert "64,99" in tekst(admin.get("/admin/raport.csv"))
