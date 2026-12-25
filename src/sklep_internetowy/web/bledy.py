"""Zamiana wyjątków domeny na odpowiedzi HTTP: HTML dla strony, JSON dla API."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from ..wyjatki import (
    BrakMagazynowyError,
    DuplikatError,
    NiepoprawnyStanTransakcjiError,
    NieZnalezionoError,
    SklepError,
)

KODY_HTTP: dict[type[SklepError], int] = {
    NieZnalezionoError: 404,
    BrakMagazynowyError: 409,
    NiepoprawnyStanTransakcjiError: 409,
    DuplikatError: 409,
}


def zarejestruj(app: Flask) -> None:
    app.register_error_handler(SklepError, _blad_domeny)
    app.register_error_handler(HTTPException, _blad_http)
    app.register_error_handler(OverflowError, _za_duza_liczba)


def _blad_domeny(blad: SklepError):
    return _odpowiedz(KODY_HTTP.get(type(blad), 400), str(blad), type(blad).__name__)


def _blad_http(blad: HTTPException):
    if blad.code is None or blad.code < 400:
        return blad
    opisy = {404: "Nie ma takiej strony.", 413: "Plik jest za duży (limit 2 MB)."}
    return _odpowiedz(blad.code, opisy.get(blad.code, blad.description), blad.name)


def _za_duza_liczba(_blad: OverflowError):
    # SQLite przechowuje najwyżej 64-bitowe liczby, a adres lub JSON może podać większą.
    return _odpowiedz(400, "Podana liczba jest za duża.", "OverflowError")


def _odpowiedz(kod: int, opis: str | None, typ: str):
    if request.path.startswith("/api/"):
        return jsonify(blad=typ, opis=opis), kod
    return render_template("blad.html", kod=kod, opis=opis), kod
