"""Panel administratora: raporty, zamówienia, produkty, kody rabatowe."""

from __future__ import annotations

import hmac
from datetime import date, timedelta

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .. import raporty, wykresy
from ..import_csv import wczytaj_csv, wyczysc_produkty
from ..model import StatusZamowienia
from ..pieniadze import parsuj_zl
from ..prognoza import ocen_prognoze, prognozuj
from ..wyjatki import BladWalidacjiError, SklepError, ZaMaloDanychError
from .wspolne import liczba, serwis

bp = Blueprint("admin", __name__, url_prefix="/admin")

OKRESY = (7, 30, 90)


@bp.before_request
def _wymagaj_logowania():
    if request.endpoint != "admin.logowanie" and not session.get("admin"):
        return redirect(url_for("admin.logowanie"))
    return None


@bp.route("/logowanie", methods=["GET", "POST"])
def logowanie():
    if request.method == "POST":
        haslo = request.form.get("haslo", "").encode()
        if hmac.compare_digest(haslo, current_app.config["HASLO_ADMINA"].encode()):
            session["admin"] = True
            return redirect(url_for(".pulpit"))
        flash("Niepoprawne hasło.", "blad")
    return render_template("admin/logowanie.html")


@bp.post("/wyloguj")
def wyloguj():
    session.pop("admin", None)
    return redirect(url_for("sklep.katalog"))


# -------------------------------------------------------------------- raporty


def _okres() -> int:
    dni = request.args.get("dni", 30, type=int)
    return dni if dni in OKRESY else 30


def _sprzedaz(ramka, dni: int):
    """``ramka`` to jedna z funkcji ``raporty.ramka_*``."""
    do = date.today()
    od = do - timedelta(days=dni - 1)
    return raporty.sprzedaz_w_okresie(ramka(serwis().sesja, od, do), od, do), od, do


def _dane_prognozy():
    """Pełne dni z ostatnich 90. Dzisiejszy dzień jeszcze trwa, więc zaniżałby trend."""
    wczoraj = date.today() - timedelta(days=1)
    od = wczoraj - timedelta(days=89)
    ramka = raporty.ramka_zamowien(serwis().sesja, od, wczoraj)
    sprzedaz = raporty.sprzedaz_w_okresie(ramka, od, wczoraj)
    if sprzedaz.empty:
        raise ZaMaloDanychError("Brak sprzedaży, na której można oprzeć prognozę.")
    dzienny = raporty.przychod_dzienny(sprzedaz, sprzedaz["data"].min().date(), wczoraj)
    return dzienny, dzienny["przychod_gr"].to_numpy(), dzienny["data"].iloc[0].weekday()


@bp.get("/")
def pulpit():
    dni = _okres()
    zamowienia, od, do = _sprzedaz(raporty.ramka_zamowien, dni)
    pozycje, _, _ = _sprzedaz(raporty.ramka_pozycji, dni)
    prognoza = ocena = None
    try:
        _, historia, dzien = _dane_prognozy()
        prognoza = prognozuj(historia, dzien)
        ocena = ocen_prognoze(historia, dzien)
    except ZaMaloDanychError:
        pass
    return render_template(
        "admin/pulpit.html",
        dni=dni,
        okresy=OKRESY,
        od=od,
        do=do,
        w=raporty.wskazniki(zamowienia),
        dzienny=raporty.przychod_dzienny(zamowienia, od, do).to_dict("records"),
        bestsellery=raporty.bestsellery(pozycje).to_dict("records"),
        kategorie=raporty.sprzedaz_kategorii(pozycje).to_dict("records"),
        promocje=raporty.skutecznosc_promocji(zamowienia).to_dict("records"),
        prognoza=prognoza,
        ocena=ocena,
        niski_stan=serwis().niski_stan(),
    )


@bp.get("/wykres/<nazwa>.svg")
def wykres(nazwa: str):
    dni = _okres()
    if nazwa == "prognoza":
        dzienny, historia, dzien = _dane_prognozy()
        fig = wykresy.wykres_prognozy(dzienny, prognozuj(historia, dzien).wartosci)
    elif nazwa == "przychod":
        zamowienia, od, do = _sprzedaz(raporty.ramka_zamowien, dni)
        fig = wykresy.wykres_przychodu(raporty.przychod_dzienny(zamowienia, od, do))
    elif nazwa in ("bestsellery", "kategorie"):
        pozycje, _, _ = _sprzedaz(raporty.ramka_pozycji, dni)
        if nazwa == "bestsellery":
            df, etykieta = raporty.bestsellery(pozycje), "nazwa"
        else:
            df, etykieta = raporty.sprzedaz_kategorii(pozycje), "kategoria"
        fig = wykresy.wykres_slupkowy(df[etykieta], df["wartosc_gr"])
    else:
        abort(404)
    return Response(
        wykresy.do_svg(fig), mimetype="image/svg+xml", headers={"Cache-Control": "no-store"}
    )


@bp.get("/raport.csv")
def raport_csv():
    dni = _okres()
    zamowienia, od, do = _sprzedaz(raporty.ramka_zamowien, dni)
    return Response(
        raporty.do_csv(raporty.przychod_dzienny(zamowienia, od, do)),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=sprzedaz_{od}_{do}.csv"},
    )


# ----------------------------------------------------------------- zamówienia


@bp.get("/zamowienia")
def zamowienia():
    try:
        status = StatusZamowienia(request.args.get("status", ""))
    except ValueError:
        status = None
    return render_template(
        "admin/zamowienia.html",
        zamowienia=serwis().zamowienia(status),
        liczby=serwis().liczba_wg_statusu(),
        statusy=list(StatusZamowienia),
        wybrany=status,
    )


@bp.route("/zamowienia/<numer>", methods=["GET", "POST"])
def zamowienie(numer: str):
    z = serwis().zamowienie(numer)
    if request.method == "POST":
        try:
            nowy = StatusZamowienia(request.form.get("status", ""))
        except ValueError:
            raise BladWalidacjiError("Nieznany status zamówienia.") from None
        try:
            serwis().zmien_status(z, nowy)
            flash(f"Nowy status: {nowy.value}.", "ok")
        except SklepError as blad:
            flash(str(blad), "blad")
        return redirect(url_for(".zamowienie", numer=numer))
    return render_template("admin/zamowienie.html", z=z)


# ------------------------------------------------------------------- produkty


@bp.get("/produkty")
def produkty():
    return render_template("admin/produkty.html", produkty=serwis().produkty(tylko_aktywne=False))


@bp.route("/produkty/nowy", methods=["GET", "POST"])
@bp.route("/produkty/<int:produkt_id>", methods=["GET", "POST"])
def produkt(produkt_id: int | None = None):
    p = serwis().produkt(produkt_id, tylko_aktywny=False) if produkt_id else None
    if request.method == "POST":
        f = request.form
        try:
            zapisany = serwis().zapisz_produkt(
                produkt_id=produkt_id,
                nazwa=f.get("nazwa", ""),
                kategoria=f.get("kategoria", ""),
                opis=f.get("opis", ""),
                kolor=f.get("kolor", ""),
                aktywny="aktywny" in f,
            )
            flash(f"Zapisano: {zapisany.nazwa}.", "ok")
            return redirect(url_for(".produkt", produkt_id=zapisany.id))
        except SklepError as blad:
            flash(str(blad), "blad")
    return render_template(
        "admin/produkt.html", p=p, f=request.form, kategorie=serwis().kategorie()
    )


@bp.post("/produkty/<int:produkt_id>/warianty")
def wariant(produkt_id: int):
    f = request.form
    try:
        zapisany = serwis().zapisz_wariant(
            produkt_id,
            wariant_id=liczba(f["id"], "Wariant") if f.get("id") else None,
            sku=f.get("sku", ""),
            nazwa=f.get("nazwa", ""),
            cena_gr=parsuj_zl(f.get("cena", "")),
            stan=liczba(f.get("stan", ""), "Stan magazynowy"),
        )
        flash(f"Zapisano wariant {zapisany.sku}.", "ok")
    except SklepError as blad:
        flash(str(blad), "blad")
    return redirect(url_for(".produkt", produkt_id=produkt_id))


@bp.post("/produkty/import")
def importuj():
    plik = request.files.get("plik")
    try:
        if not plik or not plik.filename:
            raise BladWalidacjiError("Wybierz plik CSV.")
        wynik = wyczysc_produkty(wczytaj_csv(plik.read()))
        dodane, zmienione = serwis().importuj_produkty(wynik.produkty)
        flash(
            f"Import: dodane {dodane}, zaktualizowane {zmienione}, "
            f"odrzucone wiersze {wynik.odrzucone}, duplikaty {wynik.duplikaty}.",
            "ok",
        )
    except SklepError as blad:
        flash(str(blad), "blad")
    return redirect(url_for(".produkty"))


# -------------------------------------------------------------- kody rabatowe


@bp.route("/kody", methods=["GET", "POST"])
def kody():
    if request.method == "POST":
        try:
            _dodaj_kod()
            flash("Dodano kod rabatowy.", "ok")
            return redirect(url_for(".kody"))
        except SklepError as blad:
            flash(str(blad), "blad")
    return render_template(
        "admin/kody.html", kody=serwis().kody(), f=request.form, dzis=date.today()
    )


def _dodaj_kod() -> None:
    f = request.form
    rodzaj, wartosc = f.get("rodzaj", ""), f.get("wartosc", "").strip()
    if rodzaj == "procent":
        kwota = liczba(wartosc, "Wartość")
    else:
        kwota = parsuj_zl(wartosc) if rodzaj == "kwota" else 0
    try:
        wazny_do = date.fromisoformat(f["wazny_do"]) if f.get("wazny_do") else None
    except ValueError:
        raise BladWalidacjiError("Niepoprawna data ważności.") from None
    serwis().dodaj_kod(
        f.get("kod", ""),
        rodzaj,
        kwota,
        min_wartosc_gr=parsuj_zl(f.get("min_wartosc") or "0"),
        wazny_do=wazny_do,
        limit_uzyc=liczba(f["limit_uzyc"], "Limit użyć") if f.get("limit_uzyc") else None,
    )
