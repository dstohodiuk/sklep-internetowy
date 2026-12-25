"""REST API (rozszerzenie 1)."""

import pytest
from conftest import DANE


@pytest.fixture
def api(app):
    return app.test_client()


def test_lista_i_szczegoly(api, kawa, kubek):
    assert [p["nazwa"] for p in api.get("/api/v1/produkty").json] == ["Kawa Żółta", "Kubek"]
    assert [p["nazwa"] for p in api.get("/api/v1/produkty?q=kubek").json] == ["Kubek"]
    [wariant] = api.get(f"/api/v1/produkty/{kawa.produkt_id}").json["warianty"]
    assert wariant == {"id": kawa.id, "sku": "KAW-1", "nazwa": "250 g", "cena_gr": 5000, "stan": 10}


def test_zlozenie_i_odczyt_zamowienia(api, serwis, kawa):
    pozycje = [{"wariant_id": kawa.id, "ilosc": 1}, {"wariant_id": kawa.id, "ilosc": 2}]
    odpowiedz = api.post("/api/v1/zamowienia", json=DANE | {"pozycje": pozycje})
    assert odpowiedz.status_code == 201
    assert odpowiedz.json["razem_gr"] == 16_499
    assert odpowiedz.json["pozycje"][0]["ilosc"] == 3
    assert api.get(odpowiedz.location).json == odpowiedz.json
    serwis.sesja.expire_all()
    assert kawa.stan == 7


def test_brak_towaru_to_konflikt(api, kubek):
    dane = DANE | {"pozycje": [{"wariant_id": kubek.id, "ilosc": 3}]}
    odpowiedz = api.post("/api/v1/zamowienia", json=dane)
    assert odpowiedz.status_code == 409
    assert odpowiedz.json["blad"] == "BrakMagazynowyError"


@pytest.mark.parametrize(
    "zmiana",
    [
        {"pozycje": []},
        {"pozycje": "wszystko"},
        {"pozycje": [{"ilosc": 1}]},
        {"pozycje": [{"wariant_id": 1, "ilosc": "dużo"}]},
        {"pozycje": [{"wariant_id": 10**30, "ilosc": 1}]},
        {"klient": 5},
        {"kod": 5},
        {"kod": "NIEMA"},
    ],
)
def test_bledne_dane_daja_400(api, kawa, zmiana):
    dane = DANE | {"pozycje": [{"wariant_id": kawa.id, "ilosc": 1}]} | zmiana
    odpowiedz = api.post("/api/v1/zamowienia", json=dane)
    assert odpowiedz.status_code == 400
    assert odpowiedz.json["opis"]


def test_bledy_sa_w_json(api):
    assert api.get("/api/v1/produkty/999").json["blad"] == "NieZnalezionoError"
    assert api.get("/api/v1/brak").is_json
    assert api.post("/api/v1/zamowienia", data="{", content_type="application/json").is_json
    assert api.post("/api/v1/zamowienia", json=[1]).status_code == 400
