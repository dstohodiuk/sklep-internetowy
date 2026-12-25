"""Strategie rabatowe (polimorfizm).

Koszyk nie wie, jaki rodzaj rabatu dostał: woła ``oblicz`` i odejmuje wynik.
Nowy rodzaj promocji to nowa klasa i jeden wpis w ``RODZAJE_RABATOW``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from .pieniadze import formatuj_zl
from .wyjatki import BladWalidacjiError


class Rabat(ABC):
    """Wspólny interfejs rabatów. Wszystkie kwoty są w groszach."""

    @abstractmethod
    def oblicz(self, produkty_gr: int, dostawa_gr: int) -> int:
        """Zwraca kwotę rabatu, nigdy większą niż wartość tego, co jest rabatowane."""

    @property
    @abstractmethod
    def opis(self) -> str:
        """Opis rabatu dla klienta."""


@dataclass(frozen=True)
class RabatProcentowy(Rabat):
    procent: int

    def __post_init__(self) -> None:
        if not 1 <= self.procent <= 100:
            raise BladWalidacjiError("Rabat procentowy musi mieścić się w zakresie 1–100%.")

    def oblicz(self, produkty_gr: int, dostawa_gr: int) -> int:
        return (produkty_gr * self.procent + 50) // 100

    @property
    def opis(self) -> str:
        return f"−{self.procent}% na produkty"


@dataclass(frozen=True)
class RabatKwotowy(Rabat):
    kwota_gr: int

    def __post_init__(self) -> None:
        if self.kwota_gr <= 0:
            raise BladWalidacjiError("Kwota rabatu musi być dodatnia.")

    def oblicz(self, produkty_gr: int, dostawa_gr: int) -> int:
        return min(self.kwota_gr, produkty_gr)

    @property
    def opis(self) -> str:
        return f"−{formatuj_zl(self.kwota_gr)} na produkty"


@dataclass(frozen=True)
class DarmowaDostawa(Rabat):
    def oblicz(self, produkty_gr: int, dostawa_gr: int) -> int:
        return dostawa_gr

    @property
    def opis(self) -> str:
        return "darmowa dostawa"


RODZAJE_RABATOW = {
    "procent": RabatProcentowy,
    "kwota": RabatKwotowy,
    "dostawa": lambda _wartosc: DarmowaDostawa(),
}


def utworz_rabat(rodzaj: str, wartosc: int = 0) -> Rabat:
    """Fabryka: zamienia zapis z bazy (rodzaj + wartość) na obiekt strategii."""
    try:
        konstruktor = RODZAJE_RABATOW[rodzaj]
    except KeyError:
        raise BladWalidacjiError(f"Nieznany rodzaj rabatu: {rodzaj!r}.") from None
    return konstruktor(wartosc)
