"""Pomiary wydajności: wersja prosta i zoptymalizowana dają ten sam wynik, w innym czasie.

Uruchomienie: ``uv run python benchmarki/pomiar.py`` (wyniki opisuje docs/optymalizacja.md).
"""

from __future__ import annotations

import cProfile
import pstats
import sys
import timeit
from collections import defaultdict
from datetime import date, datetime, timedelta

import numpy as np
from sqlalchemy import event, insert, select

from sklep_internetowy import raporty
from sklep_internetowy.baza import Baza
from sklep_internetowy.model import STATUSY_SPRZEDAZY
from sklep_internetowy.modele import Kategoria, Produkt, Wariant, Zamowienie
from sklep_internetowy.prognoza import macierz_cech
from sklep_internetowy.serwis import SklepSerwis

PRODUKTY, ZAMOWIENIA, HISTORIA, DNI = 500, 20_000, 365, 30
POWTORZENIA = 5
OD = date(2026, 6, 1)
DO = OD + timedelta(days=DNI - 1)


def przygotuj_baze() -> Baza:
    baza = Baza()
    baza.utworz_tabele()
    start = datetime(2026, 1, 1, 12)
    with baza.sesja() as sesja:
        sesja.execute(insert(Kategoria), [{"id": 1, "nazwa": "Kawa"}])
        sesja.execute(
            insert(Produkt),
            [{"id": i, "nazwa": f"Produkt {i}", "kategoria_id": 1} for i in range(PRODUKTY)],
        )
        sesja.execute(
            insert(Wariant),
            [
                {"produkt_id": i // 2, "sku": f"S{i}", "nazwa": str(i), "cena_gr": 100 + i}
                for i in range(2 * PRODUKTY)
            ],
        )
        sesja.execute(
            insert(Zamowienie),
            [
                {
                    "numer": str(i),
                    "klient": "Test",
                    "email": "test@example.com",
                    "adres": "Test",
                    "status": "dostarczone",
                    "utworzono": start + timedelta(days=i % HISTORIA),
                    "produkty_gr": 1000 + i,
                    "dostawa_gr": 0,
                    "razem_gr": 1000 + i,
                }
                for i in range(ZAMOWIENIA)
            ],
        )
        sesja.commit()
    return baza


# ------------------------------------------------ 1. katalog: N+1 zapytań i selectinload


def katalog_prosty(baza: Baza) -> list:
    with baza.sesja() as sesja:
        produkty = sesja.scalars(select(Produkt).where(Produkt.aktywny))
        return sorted((p.nazwa, p.kategoria.nazwa, p.cena_od_gr) for p in produkty)


def katalog_szybki(baza: Baza) -> list:
    with baza.sesja() as sesja:
        produkty = SklepSerwis(sesja).produkty()
        return sorted((p.nazwa, p.kategoria.nazwa, p.cena_od_gr) for p in produkty)


# ------------------- 2. raport: cała tabela jako obiekty i tylko potrzebne wiersze


def raport_prosty(baza: Baza) -> list[int]:
    dni: dict[date, int] = defaultdict(int)
    with baza.sesja() as sesja:
        for z in sesja.scalars(select(Zamowienie)):
            if z.stan in STATUSY_SPRZEDAZY and OD <= z.utworzono.date() <= DO:
                dni[z.utworzono.date()] += z.razem_gr
    return [dni[OD + timedelta(days=i)] for i in range(DNI)]


def raport_szybki(baza: Baza) -> list[int]:
    with baza.sesja() as sesja:
        sprzedaz = raporty.sprzedaz_w_okresie(raporty.ramka_zamowien(sesja, OD, DO), OD, DO)
    return raporty.przychod_dzienny(sprzedaz, OD, DO)["przychod_gr"].tolist()


# -------------------------------------------- 3. macierz cech: pętla i wektoryzacja NumPy


def macierz_prosta(ile: int) -> np.ndarray:
    return np.array(
        [[1.0, t] + [1.0 if t % 7 == dzien else 0.0 for dzien in range(1, 7)] for t in range(ile)]
    )


def macierz_szybka(ile: int) -> np.ndarray:
    return macierz_cech(0, ile, 0)


# ---------------------------------------------------------------------------------------


def liczba_zapytan(baza: Baza, funkcja) -> int:
    zapytania: list[str] = []

    def zapisz(_pol, _kursor, sql, *_reszta) -> None:
        zapytania.append(sql)

    event.listen(baza.silnik, "before_cursor_execute", zapisz)
    funkcja(baza)
    event.remove(baza.silnik, "before_cursor_execute", zapisz)
    return len(zapytania)


def porownaj(nazwa: str, prosta, szybka, argument) -> None:
    np.testing.assert_array_equal(prosta(argument), szybka(argument))
    czasy = [
        min(timeit.repeat(lambda f=f: f(argument), number=1, repeat=POWTORZENIA)) * 1000
        for f in (prosta, szybka)
    ]
    print(f"{nazwa:<42}{czasy[0]:>9.1f} ms {czasy[1]:>9.1f} ms {czasy[0] / czasy[1]:>7.1f}x")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    baza = przygotuj_baze()
    print(f"{'Najlepszy czas z ' + str(POWTORZENIA) + ' prób':<42}{'prosta':>12} {'szybka':>12}")
    porownaj(f"Katalog, {PRODUKTY} produktów", katalog_prosty, katalog_szybki, baza)
    porownaj(f"Raport {DNI} dni, {ZAMOWIENIA} zamówień w bazie", raport_prosty, raport_szybki, baza)
    porownaj("Macierz cech, 100 000 dni", macierz_prosta, macierz_szybka, 100_000)
    zapytania = [liczba_zapytan(baza, f) for f in (katalog_prosty, katalog_szybki)]
    print(f"Zapytania SQL w katalogu: {zapytania[0]} i {zapytania[1]}")

    for funkcja in (katalog_prosty, raport_prosty):
        print(f"\ncProfile: {funkcja.__name__}, 6 pozycji o największym czasie łącznym")
        profil = cProfile.Profile()
        profil.runcall(funkcja, baza)
        pstats.Stats(profil).strip_dirs().sort_stats("cumulative").print_stats(6)
    baza.zamknij()


if __name__ == "__main__":
    main()
