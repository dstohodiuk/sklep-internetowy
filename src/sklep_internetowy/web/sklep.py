"""Widoki dla klienta: katalog, koszyk, zamówienie."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from ..model import Koszyk, StatusZamowienia, sprawdz_ilosc
from ..wyjatki import KodRabatowyError, SklepError
from .wspolne import liczba, serwis

bp = Blueprint("sklep", __name__)


def _zawartosc() -> dict[int, int]:
    return {int(pid): ilosc for pid, ilosc in session.get("warianty", {}).items()}


def _zapisz(zawartosc: dict[int, int]) -> None:
    session["warianty"] = {str(pid): ilosc for pid, ilosc in zawartosc.items()}


def w_koszyku() -> int:
    return sum(session.get("warianty", {}).values())


def _koszyk() -> Koszyk:
    """Koszyk z sesji. Usuwa wycofane produkty i kod, który przestał działać."""
    zawartosc = _zawartosc()
    koszyk = serwis().koszyk(zawartosc)
    dostepne = {p.wariant_id: p.ilosc for p in koszyk.pozycje}
    if dostepne != zawartosc:
        _zapisz(dostepne)
        flash("Usunęliśmy z koszyka produkty, których już nie sprzedajemy.", "info")
    if koszyk.pozycje and (kod := session.get("kod")):
        try:
            koszyk.rabat = serwis().znajdz_kod(kod, koszyk.produkty_gr).rabat
        except KodRabatowyError as blad:
            session.pop("kod")
            flash(f"{blad} Rabat został usunięty.", "blad")
    return koszyk


@bp.get("/")
def katalog():
    kategoria_id = request.args.get("kategoria", type=int)
    return render_template(
        "katalog.html",
        kategorie=serwis().kategorie(),
        produkty=serwis().produkty(
            request.args.get("q", ""), kategoria_id, request.args.get("sortuj", "nazwa")
        ),
        wybrana=kategoria_id,
    )


@bp.get("/produkt/<int:produkt_id>")
def produkt(produkt_id: int):
    return render_template("produkt.html", p=serwis().produkt(produkt_id))


@bp.get("/koszyk")
def koszyk():
    return render_template("koszyk.html", koszyk=_koszyk(), kod=session.get("kod"))


@bp.post("/koszyk/dodaj")
def dodaj():
    wariant = serwis().wariant(liczba(request.form.get("wariant", ""), "Wariant"))
    zawartosc = _zawartosc()
    try:
        ilosc = sprawdz_ilosc(request.form.get("ilosc", "1"))
        ilosc = sprawdz_ilosc(zawartosc.get(wariant.id, 0) + ilosc)
        serwis().sprawdz_dostepnosc(wariant.id, ilosc)
    except ValueError as blad:  # BrakMagazynowyError i BladWalidacjiError
        flash(str(blad), "blad")
        return redirect(url_for(".produkt", produkt_id=wariant.produkt_id))
    _zapisz(zawartosc | {wariant.id: ilosc})
    flash("Dodano do koszyka.", "ok")
    return redirect(url_for(".koszyk"))


@bp.post("/koszyk/zmien/<int:wariant_id>")
def zmien(wariant_id: int):
    zawartosc = _zawartosc()
    if "usun" in request.form:
        zawartosc.pop(wariant_id, None)
        _zapisz(zawartosc)
    elif wariant_id in zawartosc:
        try:
            ilosc = sprawdz_ilosc(request.form.get("ilosc"))
            serwis().sprawdz_dostepnosc(wariant_id, ilosc)
            _zapisz(zawartosc | {wariant_id: ilosc})
        except ValueError as blad:
            flash(str(blad), "blad")
    return redirect(url_for(".koszyk"))


@bp.post("/koszyk/kod")
def kod():
    session.pop("kod", None)
    if wpisany := request.form.get("kod", "").strip():
        try:
            znaleziony = serwis().znajdz_kod(wpisany, serwis().koszyk(_zawartosc()).produkty_gr)
            session["kod"] = znaleziony.kod
            flash(f"Kod {znaleziony.kod} dodany: {znaleziony.rabat.opis}.", "ok")
        except KodRabatowyError as blad:
            flash(str(blad), "blad")
    return redirect(url_for(".koszyk"))


@bp.route("/zamowienie", methods=["GET", "POST"])
def zloz():
    if request.method == "POST":
        try:
            nowe = serwis().zloz_zamowienie(
                _zawartosc(),
                klient=request.form.get("klient", ""),
                email=request.form.get("email", ""),
                adres=request.form.get("adres", ""),
                kod=session.get("kod"),
            )
        except SklepError as blad:
            flash(str(blad), "blad")
        else:
            session.pop("warianty", None)
            session.pop("kod", None)
            return redirect(url_for(".zamowienie", numer=nowe.numer))
    koszyk = _koszyk()
    if not koszyk.pozycje:
        return redirect(url_for(".koszyk"))
    return render_template("zloz.html", koszyk=koszyk, dane=request.form)


@bp.get("/zamowienie/<numer>")
def zamowienie(numer: str):
    return render_template("zamowienie.html", z=serwis().zamowienie(numer), Status=StatusZamowienia)


@bp.post("/zamowienie/<numer>/oplac")
def oplac(numer: str):
    """Symulacja płatności: prawdziwy sklep czekałby tu na odpowiedź operatora."""
    serwis().zmien_status(serwis().zamowienie(numer), StatusZamowienia.OPLACONE)
    flash("Płatność przyjęta. Dziękujemy!", "ok")
    return redirect(url_for(".zamowienie", numer=numer))
