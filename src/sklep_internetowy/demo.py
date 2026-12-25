"""Dane demonstracyjne: katalog z pliku CSV, kody rabatowe i wymyślona historia zamówień."""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from importlib.resources import files

from .import_csv import wczytaj_csv, wyczysc_produkty
from .model import StatusZamowienia
from .modele import Wariant
from .serwis import SklepSerwis

KLIENCI = [
    ("Anna Przykładowa", "anna@example.com", "ul. Lipowa 4, 00-001 Warszawa"),
    ("Jan Testowy", "jan@example.com", "ul. Długa 12/3, 30-001 Kraków"),
    ("Maria Demo", "maria@example.com", "ul. Morska 8, 80-001 Gdańsk"),
    ("Piotr Fikcyjny", "piotr@example.com", "ul. Polna 21, 50-001 Wrocław"),
]
S = StatusZamowienia


def wypelnij(serwis: SklepSerwis, dzis: date | None = None, dni: int = 90) -> int:
    """Wypełnia pustą bazę. Zwraca liczbę utworzonych zamówień."""
    dzis = dzis or date.today()
    los = random.Random(510)  # stałe ziarno: każdy dostaje te same dane

    surowe = wczytaj_csv(files(__package__).joinpath("dane/produkty.csv").read_bytes())
    serwis.importuj_produkty(wyczysc_produkty(surowe).produkty)
    serwis.dodaj_kod("KAWA10", "procent", 10)
    serwis.dodaj_kod("MINUS20", "kwota", 2000, min_wartosc_gr=15_000)
    serwis.dodaj_kod("DOSTAWA0", "dostawa", limit_uzyc=500)
    serwis.dodaj_kod("DUET", "2za1")
    serwis.dodaj_kod("LATO", "procent", 25, wazny_do=dzis - timedelta(days=30))

    # Historia przechodzi przez prawdziwą logikę zamówień, więc na jej czas powiększamy magazyn.
    stany = {w.id: w.stan for p in serwis.produkty() for w in p.warianty}
    popularnosc = [los.uniform(0.5, 3) for _ in stany]
    _ustaw_stany(serwis, dict.fromkeys(stany, 100_000))

    utworzone = 0
    for nr in range(dni):
        dzien = dzis - timedelta(days=dni - nr)
        weekend = 1.6 if dzien.weekday() >= 4 else 1.0
        for _ in range(round((2 + 3 * nr / dni) * weekend * los.uniform(0.6, 1.4))):
            teraz = datetime.combine(dzien, time(los.randint(8, 21), los.randint(0, 59)))
            wybrane = los.choices(list(stany), weights=popularnosc, k=los.randint(1, 3))
            zamowienie = serwis.zloz_zamowienie(
                {wariant_id: los.choice([1, 1, 1, 2]) for wariant_id in wybrane},
                *los.choice(KLIENCI),
                kod=los.choice([None] * 7 + ["KAWA10", "KAWA10", "DUET", "DOSTAWA0"]),
                teraz=teraz,
            )
            for krok, status in enumerate(_sciezka(los, (dzis - dzien).days), start=1):
                serwis.zmien_status(zamowienie, status, teraz + timedelta(hours=krok))
            utworzone += 1

    _ustaw_stany(serwis, stany)
    return utworzone


def _sciezka(los: random.Random, wiek_dni: int) -> list[StatusZamowienia]:
    """Kolejne statusy: im starsze zamówienie, tym dalej zaszło."""
    if los.random() < 0.06:
        return [S.ANULOWANE]
    if wiek_dni > 4:
        return [S.OPLACONE, S.WYSLANE, S.DOSTARCZONE]
    if wiek_dni > 2:
        return [S.OPLACONE, S.WYSLANE]
    return [S.OPLACONE] if los.random() < 0.7 else []


def _ustaw_stany(serwis: SklepSerwis, stany: dict[int, int]) -> None:
    for wariant_id, stan in stany.items():
        serwis.sesja.get(Wariant, wariant_id).stan = stan
    serwis.sesja.commit()
