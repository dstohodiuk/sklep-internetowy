"""Kwoty jako liczba całkowita groszy: bez błędów zaokrągleń typu ``float``."""

import re
from decimal import Decimal, InvalidOperation

from .wyjatki import BladWalidacjiError

MAKS_GROSZY = 100_000_000  # 1 000 000 zł


def formatuj_zl(grosze: int) -> str:
    """``123456`` → ``1 234,56 zł`` (ze spacjami nierozdzielającymi)."""
    znak = "−" if grosze < 0 else ""
    zlote, reszta = divmod(abs(int(grosze)), 100)
    return f"{znak}{zlote:,}".replace(",", "\u00a0") + f",{reszta:02d}\u00a0zł"


def parsuj_zl(tekst: object) -> int:
    """``"1 234,56 zł"`` → ``123456``. Przyjmuje przecinek i kropkę dziesiętną."""
    czysty = re.sub(r"\s|zł|PLN", "", str(tekst), flags=re.IGNORECASE).replace(",", ".")
    try:
        kwota = Decimal(czysty) * 100
    except InvalidOperation:
        raise BladWalidacjiError(f"Niepoprawna kwota: {tekst!r}.") from None
    if not kwota.is_finite() or kwota != kwota.to_integral_value():
        raise BladWalidacjiError(f"Kwota może mieć najwyżej dwa miejsca po przecinku: {tekst!r}.")
    if not 0 <= kwota <= MAKS_GROSZY:
        raise BladWalidacjiError(f"Kwota poza dozwolonym zakresem: {tekst!r}.")
    return int(kwota)
