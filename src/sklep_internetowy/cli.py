"""Polecenie ``sklep-internetowy``: uruchamianie serwera, dane demo i raport w konsoli."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import date, timedelta

from . import demo, raporty
from .baza import Baza
from .pieniadze import formatuj_zl
from .serwis import SklepSerwis
from .web import create_app, domyslna_baza


def main(argumenty: Sequence[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="sklep-internetowy", description="Sklep Ziarno i Liść")
    polecenia = parser.add_subparsers(dest="polecenie")
    start = polecenia.add_parser("start", help="uruchamia stronę (polecenie domyślne)")
    start.add_argument("--port", type=int, default=5000)
    raport = polecenia.add_parser("raport", help="wypisuje raport sprzedaży")
    raport.add_argument("--dni", type=int, default=30)
    opcje = parser.parse_args(argumenty)

    baza = Baza(domyslna_baza())
    baza.utworz_tabele()
    try:
        with baza.sesja() as sesja:
            pusta = not SklepSerwis(sesja).produkty(tylko_aktywne=False)
        if pusta:
            print("Pusta baza: tworzę dane demonstracyjne...")
            print(f"Gotowe, zamówień: {utworz_demo(baza)}.")
        if opcje.polecenie == "raport":
            with baza.sesja() as sesja:
                wypisz_raport(SklepSerwis(sesja), opcje.dni)
            return 0

        port = getattr(opcje, "port", 5000)
        print(f"Sklep: http://127.0.0.1:{port}   Panel: http://127.0.0.1:{port}/admin")
        create_app(baza=baza).run(host="127.0.0.1", port=port)
        return 0
    finally:
        baza.zamknij()


def utworz_demo(cel: Baza) -> int:
    """Buduje dane w pamięci i kopiuje gotową bazę: szybciej niż setki zapisów na dysk."""
    robocza = Baza()
    robocza.utworz_tabele()
    try:
        with robocza.sesja() as sesja:
            liczba = demo.wypelnij(SklepSerwis(sesja))
        robocza.skopiuj_do(cel)
        return liczba
    finally:
        robocza.zamknij()


def wypisz_raport(serwis: SklepSerwis, dni: int) -> None:
    do = date.today()
    od = do - timedelta(days=max(dni, 1) - 1)
    zamowienia = raporty.sprzedaz_w_okresie(raporty.ramka_zamowien(serwis.sesja, od, do), od, do)
    pozycje = raporty.sprzedaz_w_okresie(raporty.ramka_pozycji(serwis.sesja, od, do), od, do)
    dane = raporty.wskazniki(zamowienia)
    print(f"\nSprzedaż {od:%d.%m.%Y} – {do:%d.%m.%Y}")
    print(f"  Zamówienia:         {dane['liczba']}")
    print(f"  Przychód:           {formatuj_zl(dane['przychod_gr'])}")
    print(f"  Średnie zamówienie: {formatuj_zl(dane['srednia_gr'])}")
    print("\nBestsellery (wartość przed rabatami)")
    for wiersz in raporty.bestsellery(pozycje).itertuples():
        print(f"  {wiersz.nazwa:<32}{wiersz.sztuki:>4} szt. {formatuj_zl(wiersz.wartosc_gr):>14}")
