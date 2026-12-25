"""Hierarchia wyjątków domeny sklepu.

Każdy wyjątek dziedziczy po ``SklepError`` (można złapać wszystkie błędy domeny naraz)
oraz po pasującym wyjątku wbudowanym (działa też zwykłe ``except ValueError``).
"""


class SklepError(Exception):
    """Klasa bazowa wszystkich błędów domeny."""


class BrakMagazynowyError(SklepError, ValueError):
    """Próba zakupu towaru ponad stan magazynowy."""

    def __init__(self, nazwa: str, zadano: int, dostepne: int) -> None:
        self.nazwa = nazwa
        self.zadano = zadano
        self.dostepne = dostepne
        super().__init__(f"„{nazwa}”: zamówiono {zadano} szt., dostępne {dostepne} szt.")


class NiepoprawnyStanTransakcjiError(SklepError, RuntimeError):
    """Niedozwolona zmiana statusu zamówienia."""

    def __init__(self, obecny: str, nowy: str) -> None:
        self.obecny = obecny
        self.nowy = nowy
        super().__init__(f"Nie można zmienić statusu zamówienia z „{obecny}” na „{nowy}”.")


class KodRabatowyError(SklepError, ValueError):
    """Nieznany, nieważny lub wygasły kod promocyjny."""


class BladWalidacjiError(SklepError, ValueError):
    """Niepoprawne dane wejściowe (formularz, API, plik CSV)."""


class DuplikatError(SklepError, ValueError):
    """Naruszenie unikalności, np. drugi produkt z tym samym SKU."""


class NieZnalezionoError(SklepError, LookupError):
    """Obiekt o podanym identyfikatorze nie istnieje."""


class ZaMaloDanychError(SklepError, ValueError):
    """Za krótka historia sprzedaży, żeby policzyć prognozę."""
