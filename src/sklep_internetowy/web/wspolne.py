"""Pomocnicze funkcje widoków."""

from __future__ import annotations

from flask import current_app, g

from ..serwis import SklepSerwis
from ..wyjatki import BladWalidacjiError


def serwis() -> SklepSerwis:
    """Jeden serwis (i jedna sesja bazy) na żądanie HTTP."""
    if "serwis" not in g:
        g.serwis = SklepSerwis(current_app.extensions["baza"].sesja())
    return g.serwis


def liczba(tekst: str, nazwa: str) -> int:
    try:
        return int(tekst)
    except ValueError:
        raise BladWalidacjiError(f"{nazwa}: podaj liczbę całkowitą.") from None
