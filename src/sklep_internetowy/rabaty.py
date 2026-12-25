"""Strategie rabatowe (polimorfizm).

Koszyk nie wie, jaki rodzaj rabatu dostał: woła ``oblicz`` i odejmuje wynik.
Nowy rodzaj promocji to nowa klasa i jeden wpis w ``RODZAJE_RABATOW``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .pieniadze import formatuj_zl
from .wyjatki import BladWalidacjiError

if TYPE_CHECKING:
    from .model import Koszyk


class Rabat(ABC):
    """Wspólny interfejs rabatów. Wszystkie kwoty są w groszach."""

    @abstractmethod
    def oblicz(self, koszyk: Koszyk) -> int:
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

    def oblicz(self, koszyk: Koszyk) -> int:
        return (koszyk.produkty_gr * self.procent + 50) // 100

    @property
    def opis(self) -> str:
        return f"−{self.procent}% na produkty"


@dataclass(frozen=True)
class RabatKwotowy(Rabat):
    kwota_gr: int

    def __post_init__(self) -> None:
        if self.kwota_gr <= 0:
            raise BladWalidacjiError("Kwota rabatu musi być dodatnia.")

    def oblicz(self, koszyk: Koszyk) -> int:
        return min(self.kwota_gr, koszyk.produkty_gr)

    @property
    def opis(self) -> str:
        return f"−{formatuj_zl(self.kwota_gr)} na produkty"


@dataclass(frozen=True)
class DarmowaDostawa(Rabat):
    def oblicz(self, koszyk: Koszyk) -> int:
        return koszyk.dostawa_gr

    @property
    def opis(self) -> str:
        return "darmowa dostawa"


@dataclass(frozen=True)
class DwaWCenieJednego(Rabat):
    """Co druga sztuka tego samego wariantu jest za darmo."""

    def oblicz(self, koszyk: Koszyk) -> int:
        return sum(p.cena_gr * (p.ilosc // 2) for p in koszyk.pozycje)

    @property
    def opis(self) -> str:
        return "2 w cenie 1 (ten sam wariant)"


RODZAJE_RABATOW = {
    "procent": RabatProcentowy,
    "kwota": RabatKwotowy,
    "dostawa": lambda _wartosc: DarmowaDostawa(),
    "2za1": lambda _wartosc: DwaWCenieJednego(),
}


def utworz_rabat(rodzaj: str, wartosc: int = 0) -> Rabat:
    """Fabryka: zamienia zapis z bazy (rodzaj + wartość) na obiekt strategii."""
    try:
        konstruktor = RODZAJE_RABATOW[rodzaj]
    except KeyError:
        raise BladWalidacjiError(f"Nieznany rodzaj rabatu: {rodzaj!r}.") from None
    return konstruktor(wartosc)
