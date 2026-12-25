"""Prognoza dziennego przychodu w NumPy (rozszerzenie 2).

Model: ``y = a + b·t + efekt dnia tygodnia``, dopasowany metodą najmniejszych kwadratów.
Cała macierz cech powstaje bez pętli.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .wyjatki import ZaMaloDanychError

MIN_DNI = 21


@dataclass(frozen=True)
class Prognoza:
    wartosci: np.ndarray  # przewidywane kwoty na kolejne dni
    trend_dzienny: float  # o ile przeciętnie zmienia się przychód z dnia na dzień


@dataclass(frozen=True)
class OcenaPrognozy:
    mae_modelu: float
    mae_sredniej: float

    @property
    def lepszy_od_sredniej(self) -> bool:
        return self.mae_modelu < self.mae_sredniej


def macierz_cech(start: int, ile: int, dzien_tygodnia: int) -> np.ndarray:
    """Kolumny: wyraz wolny, numer dnia, sześć wskaźników dni tygodnia (0 = pominięty)."""
    t = np.arange(start, start + ile)
    dni = (t + dzien_tygodnia) % 7
    wskazniki = dni[:, None] == np.arange(1, 7)
    return np.column_stack([np.ones(ile), t, wskazniki]).astype(float)


def prognozuj(historia: np.ndarray, dzien_tygodnia: int, horyzont: int = 14) -> Prognoza:
    """Prognoza na ``horyzont`` dni.

    ``dzien_tygodnia`` to dzień pierwszej obserwacji (0 = poniedziałek).
    """
    y = np.asarray(historia, dtype=float)
    if y.size < MIN_DNI:
        raise ZaMaloDanychError(f"Prognoza wymaga co najmniej {MIN_DNI} dni sprzedaży.")
    wspolczynniki, *_ = np.linalg.lstsq(macierz_cech(0, y.size, dzien_tygodnia), y, rcond=None)
    przyszlosc = macierz_cech(y.size, horyzont, dzien_tygodnia) @ wspolczynniki
    return Prognoza(np.clip(przyszlosc, 0, None), float(wspolczynniki[1]))


def ocen_prognoze(historia: np.ndarray, dzien_tygodnia: int, test: int = 14) -> OcenaPrognozy:
    """Uczciwy sprawdzian: ukrywa ostatnie dni i porównuje model ze zwykłą średnią."""
    y = np.asarray(historia, dtype=float)
    if y.size < MIN_DNI + test:
        raise ZaMaloDanychError(f"Ocena prognozy wymaga co najmniej {MIN_DNI + test} dni.")
    uczace, prawdziwe = y[:-test], y[-test:]
    model = prognozuj(uczace, dzien_tygodnia, test).wartosci
    return OcenaPrognozy(
        mae_modelu=float(np.abs(prawdziwe - model).mean()),
        mae_sredniej=float(np.abs(prawdziwe - uczace.mean()).mean()),
    )
