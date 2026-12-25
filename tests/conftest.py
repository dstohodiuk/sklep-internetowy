"""Wspólne fixtures: świeża baza w pamięci dla każdego testu."""

import re

import pytest

from sklep_internetowy.baza import Baza
from sklep_internetowy.serwis import SklepSerwis
from sklep_internetowy.web import create_app

DANE = {"klient": "Anna Testowa", "email": "anna@example.com", "adres": "ul. Lipowa 4, Warszawa"}


@pytest.fixture
def baza():
    baza = Baza()
    baza.utworz_tabele()
    yield baza
    baza.zamknij()


@pytest.fixture
def serwis(baza):
    with baza.sesja() as sesja:
        yield SklepSerwis(sesja)


@pytest.fixture
def kawa(serwis):
    return serwis.zapisz_produkt(
        sku="KAW-1", nazwa="Kawa Żółta", cena_gr=5000, stan=10, kategoria="Kawa", opis="Jaśmin"
    )


@pytest.fixture
def kubek(serwis):
    return serwis.zapisz_produkt(
        sku="NAC-1", nazwa="Kubek", cena_gr=3000, stan=2, kategoria="Naczynia"
    )


@pytest.fixture
def app(baza):
    return create_app({"TESTING": True, "SECRET_KEY": "test", "HASLO_ADMINA": "tajne"}, baza)


class Klient:
    """Klient testowy, który jak przeglądarka odsyła token CSRF ukryty w formularzu."""

    def __init__(self, app):
        self.http = app.test_client()
        self.get = self.http.get
        self.csrf = ""

    def post(self, adres, dane=None, **opcje):
        if not self.csrf:
            strona = self.http.get("/admin/logowanie").get_data(as_text=True)
            self.csrf = re.search(r'name="csrf" value="(\w+)"', strona)[1]
        opcje.setdefault("follow_redirects", True)
        return self.http.post(adres, data={"csrf": self.csrf, **(dane or {})}, **opcje)


@pytest.fixture
def klient(app):
    return Klient(app)


@pytest.fixture
def admin(app):
    zalogowany = Klient(app)
    zalogowany.post("/admin/logowanie", {"haslo": "tajne"})
    return zalogowany
