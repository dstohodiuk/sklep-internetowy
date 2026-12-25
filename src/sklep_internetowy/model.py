"""Model domeny niezależny od bazy danych i Flaska: koszyk oraz statusy zamówienia."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .rabaty import Rabat
from .wyjatki import BladWalidacjiError, NiepoprawnyStanTransakcjiError

KOSZT_DOSTAWY_GR = 1499
PROG_DARMOWEJ_DOSTAWY_GR = 20_000
MAKS_SZTUK = 99


class StatusZamowienia(StrEnum):
    NOWE = "nowe"
    OPLACONE = "opłacone"
    WYSLANE = "wysłane"
    DOSTARCZONE = "dostarczone"
    ANULOWANE = "anulowane"

    @property
    def nastepne(self) -> tuple[StatusZamowienia, ...]:
        """Statusy, do których można przejść z obecnego."""
        return PRZEJSCIA[self]

    def sprawdz_przejscie(self, nowy: StatusZamowienia) -> None:
        if nowy not in self.nastepne:
            raise NiepoprawnyStanTransakcjiError(self.value, nowy.value)


PRZEJSCIA: dict[StatusZamowienia, tuple[StatusZamowienia, ...]] = {
    StatusZamowienia.NOWE: (StatusZamowienia.OPLACONE, StatusZamowienia.ANULOWANE),
    StatusZamowienia.OPLACONE: (StatusZamowienia.WYSLANE, StatusZamowienia.ANULOWANE),
    StatusZamowienia.WYSLANE: (StatusZamowienia.DOSTARCZONE,),
    StatusZamowienia.DOSTARCZONE: (),
    StatusZamowienia.ANULOWANE: (),
}

# Zamówienia w tych statusach liczą się w raportach jako sprzedaż.
STATUSY_SPRZEDAZY = (
    StatusZamowienia.OPLACONE,
    StatusZamowienia.WYSLANE,
    StatusZamowienia.DOSTARCZONE,
)


def sprawdz_ilosc(ilosc: object) -> int:
    """Zamienia wartość z formularza lub JSON-a na poprawną liczbę sztuk."""
    try:
        if isinstance(ilosc, bool | float):
            raise ValueError
        liczba = int(ilosc)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        raise BladWalidacjiError("Liczba sztuk musi być liczbą całkowitą.") from None
    if not 1 <= liczba <= MAKS_SZTUK:
        raise BladWalidacjiError(f"Liczba sztuk musi mieścić się w zakresie 1–{MAKS_SZTUK}.")
    return liczba


@dataclass(frozen=True)
class PozycjaKoszyka:
    wariant_id: int
    nazwa: str
    cena_gr: int
    ilosc: int
    produkt_id: int | None = None  # do odnośnika na stronę produktu

    def __post_init__(self) -> None:
        sprawdz_ilosc(self.ilosc)

    @property
    def wartosc_gr(self) -> int:
        return self.cena_gr * self.ilosc


@dataclass
class Koszyk:
    """Koszyk składa się z pozycji i opcjonalnego rabatu (kompozycja)."""

    pozycje: list[PozycjaKoszyka] = field(default_factory=list)
    rabat: Rabat | None = None

    def __len__(self) -> int:
        return sum(p.ilosc for p in self.pozycje)

    @property
    def produkty_gr(self) -> int:
        return sum(p.wartosc_gr for p in self.pozycje)

    @property
    def dostawa_gr(self) -> int:
        if not self.pozycje or self.produkty_gr >= PROG_DARMOWEJ_DOSTAWY_GR:
            return 0
        return KOSZT_DOSTAWY_GR

    @property
    def rabat_gr(self) -> int:
        return self.rabat.oblicz(self) if self.rabat else 0

    @property
    def razem_gr(self) -> int:
        return self.produkty_gr + self.dostawa_gr - self.rabat_gr

    @property
    def brakuje_do_darmowej_gr(self) -> int:
        return max(0, PROG_DARMOWEJ_DOSTAWY_GR - self.produkty_gr)
