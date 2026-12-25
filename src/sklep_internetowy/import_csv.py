"""Wczytywanie i czyszczenie cennika CSV. Funkcje nie zmieniają ramki wejściowej."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

import pandas as pd

from .pieniadze import parsuj_zl
from .wyjatki import BladWalidacjiError

WYMAGANE = ["sku", "nazwa", "kategoria", "cena", "stan"]
OPCJONALNE = ["wariant", "opis", "kolor"]
KOLUMNY_WYNIKU = ["sku", "nazwa", "wariant", "kategoria", "cena_gr", "stan", "opis", "kolor"]


@dataclass(frozen=True)
class WynikCzyszczenia:
    produkty: pd.DataFrame
    odrzucone: int
    duplikaty: int


def wczytaj_csv(dane: bytes) -> pd.DataFrame:
    """Czyta CSV z Excela (średnik, cp1250) i standardowy (przecinek, UTF-8) jako tekst."""
    try:
        tekst = dane.decode("utf-8-sig")
    except UnicodeDecodeError:
        tekst = dane.decode("cp1250", errors="replace")
    naglowek = tekst.partition("\n")[0]
    separator = ";" if naglowek.count(";") >= naglowek.count(",") else ","
    try:
        return pd.read_csv(io.StringIO(tekst), sep=separator, dtype=str)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, csv.Error) as blad:
        raise BladWalidacjiError("Nie udało się odczytać pliku CSV.") from blad


def _cena(wartosc: str) -> int | None:
    try:
        return parsuj_zl(wartosc) or None
    except BladWalidacjiError:
        return None


def _stan(wartosc: str) -> int | None:
    return int(wartosc) if re.fullmatch(r"[0-9]{1,6}", wartosc) else None


def wyczysc_produkty(surowe: pd.DataFrame) -> WynikCzyszczenia:
    """Czyści cennik.

    Odrzuca wiersze bez SKU, nazwy, kategorii, poprawnej ceny lub stanu. Przy powtórzonym
    SKU zostaje ostatni poprawny wiersz.
    """
    df = surowe.rename(columns=lambda k: str(k).strip().lower())
    brakujace = [k for k in WYMAGANE if k not in df.columns]
    if brakujace:
        raise BladWalidacjiError(f"W pliku brakuje kolumn: {', '.join(brakujace)}.")

    df = df.reindex(columns=WYMAGANE + OPCJONALNE).astype(object).fillna("").astype(str)
    df = df.apply(lambda kolumna: kolumna.str.strip().str.replace(r"\s+", " ", regex=True))
    df["sku"] = df["sku"].str.upper()
    df["kategoria"] = df["kategoria"].str.capitalize()
    df["cena_gr"] = df["cena"].map(_cena).astype("Int64")
    df["stan"] = df["stan"].map(_stan).astype("Int64")
    df["kolor"] = df["kolor"].where(df["kolor"].str.fullmatch(r"#[0-9a-fA-F]{6}"), "")

    poprawne = (
        df["sku"].str.len().between(1, 20)
        & df["nazwa"].str.len().between(1, 100)
        & df["wariant"].str.len().le(50)
        & df["kategoria"].str.len().between(1, 50)
        & df["cena_gr"].notna()
        & df["stan"].notna()
    )
    dobre = df.loc[poprawne]
    bez_duplikatow = dobre.drop_duplicates("sku", keep="last")
    wynik = (
        bez_duplikatow[KOLUMNY_WYNIKU]
        .astype({"cena_gr": "int64", "stan": "int64"})
        .reset_index(drop=True)
    )
    return WynikCzyszczenia(
        produkty=wynik,
        odrzucone=int((~poprawne).sum()),
        duplikaty=len(dobre) - len(bez_duplikatow),
    )
