"""REST API w formacie JSON (rozszerzenie 1). Kwoty są podawane w groszach."""

from __future__ import annotations

from flask import Blueprint, jsonify, request, url_for

from ..model import sprawdz_ilosc
from ..modele import Produkt, Zamowienie
from ..wyjatki import BladWalidacjiError
from .wspolne import serwis

bp = Blueprint("api", __name__, url_prefix="/api/v1")


def _produkt(p: Produkt) -> dict:
    return {
        "id": p.id,
        "nazwa": p.nazwa,
        "opis": p.opis,
        "kategoria": p.kategoria.nazwa,
        "warianty": [
            {"id": w.id, "sku": w.sku, "nazwa": w.nazwa, "cena_gr": w.cena_gr, "stan": w.stan}
            for w in p.warianty
        ],
    }


def _zamowienie(z: Zamowienie) -> dict:
    return {
        "numer": z.numer,
        "status": z.status,
        "utworzono": z.utworzono.isoformat(timespec="seconds"),
        "pozycje": [
            {
                "wariant_id": p.wariant_id,
                "nazwa": p.nazwa,
                "ilosc": p.ilosc,
                "cena_gr": p.cena_gr,
            }
            for p in z.pozycje
        ],
        "produkty_gr": z.produkty_gr,
        "dostawa_gr": z.dostawa_gr,
        "rabat_gr": z.rabat_gr,
        "razem_gr": z.razem_gr,
    }


@bp.get("/produkty")
def produkty():
    lista = serwis().produkty(
        szukaj=request.args.get("q", ""),
        kategoria_id=request.args.get("kategoria", type=int),
        sortuj=request.args.get("sortuj", "nazwa"),
    )
    return jsonify([_produkt(p) for p in lista])


@bp.get("/produkty/<int:produkt_id>")
def produkt(produkt_id: int):
    return jsonify(_produkt(serwis().produkt(produkt_id)))


@bp.post("/zamowienia")
def zloz():
    dane = request.get_json()
    if not isinstance(dane, dict):
        raise BladWalidacjiError("Oczekiwano obiektu JSON.")
    teksty = {pole: dane.get(pole) for pole in ("klient", "email", "adres")}
    if not all(isinstance(t, str) for t in teksty.values()):
        raise BladWalidacjiError("Pola klient, email i adres są wymagane i muszą być tekstem.")
    if not isinstance(dane.get("kod"), str | None):
        raise BladWalidacjiError("Pole kod musi być tekstem.")
    nowe = serwis().zloz_zamowienie(_pozycje(dane.get("pozycje")), kod=dane.get("kod"), **teksty)
    naglowki = {"Location": url_for(".zamowienie", numer=nowe.numer)}
    return jsonify(_zamowienie(nowe)), 201, naglowki


def _pozycje(pozycje: object) -> dict[int, int]:
    if not isinstance(pozycje, list):
        raise BladWalidacjiError("Pole pozycje musi być listą.")
    zawartosc: dict[int, int] = {}
    for pozycja in pozycje:
        if not isinstance(pozycja, dict) or type(pozycja.get("wariant_id")) is not int:
            raise BladWalidacjiError("Każda pozycja musi mieć wariant_id i ilosc.")
        wariant_id = pozycja["wariant_id"]
        ilosc = sprawdz_ilosc(pozycja.get("ilosc"))
        zawartosc[wariant_id] = sprawdz_ilosc(zawartosc.get(wariant_id, 0) + ilosc)
    return zawartosc


@bp.get("/zamowienia/<numer>")
def zamowienie(numer: str):
    return jsonify(_zamowienie(serwis().zamowienie(numer)))
