"""Raporty sprzedaży w Pandas.

Dwie funkcje ``ramka_*`` czytają bazę. Pozostałe przyjmują ``DataFrame`` i zwracają nowy
obiekt, bez zmieniania wejścia, dzięki czemu testuje się je bez bazy.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from .model import STATUSY_SPRZEDAZY
from .modele import Kategoria, KodRabatowy, PozycjaZamowienia, Produkt, Zamowienie

KOLUMNY_ZAMOWIEN = ["zamowienie_id", "data", "status", "razem_gr", "rabat_gr", "kod"]
KOLUMNY_POZYCJI = ["data", "status", "sku", "nazwa", "kategoria", "ilosc", "wartosc_gr"]


def ramka_zamowien(sesja: Session) -> pd.DataFrame:
    zapytanie = select(
        Zamowienie.id,
        Zamowienie.utworzono,
        Zamowienie.status,
        Zamowienie.razem_gr,
        Zamowienie.rabat_gr,
        KodRabatowy.kod,
    ).outerjoin(Zamowienie.kod)
    df = pd.DataFrame(sesja.execute(zapytanie).all(), columns=KOLUMNY_ZAMOWIEN)
    return df.assign(data=pd.to_datetime(df["data"]))


def ramka_pozycji(sesja: Session) -> pd.DataFrame:
    zapytanie = (
        select(
            Zamowienie.utworzono,
            Zamowienie.status,
            Produkt.sku,
            Produkt.nazwa,
            Kategoria.nazwa,
            PozycjaZamowienia.ilosc,
            PozycjaZamowienia.ilosc * PozycjaZamowienia.cena_gr,
        )
        .join(PozycjaZamowienia.zamowienie)
        .join(PozycjaZamowienia.produkt)
        .join(Produkt.kategoria)
    )
    df = pd.DataFrame(sesja.execute(zapytanie).all(), columns=KOLUMNY_POZYCJI)
    return df.assign(data=pd.to_datetime(df["data"]))


def sprzedaz_w_okresie(df: pd.DataFrame, od: date, do: date) -> pd.DataFrame:
    """Tylko opłacone zamówienia z dni od–do (włącznie)."""
    dni = df["data"].dt.normalize()
    w_okresie = dni.between(pd.Timestamp(od), pd.Timestamp(do))
    sprzedane = df["status"].isin([s.value for s in STATUSY_SPRZEDAZY])
    return df.loc[w_okresie & sprzedane].reset_index(drop=True)


def wskazniki(zamowienia: pd.DataFrame) -> dict[str, int]:
    liczba = len(zamowienia)
    przychod = int(zamowienia["razem_gr"].sum())
    return {
        "liczba": liczba,
        "przychod_gr": przychod,
        "srednia_gr": round(przychod / liczba) if liczba else 0,
        "rabaty_gr": int(zamowienia["rabat_gr"].sum()),
    }


def przychod_dzienny(zamowienia: pd.DataFrame, od: date, do: date) -> pd.DataFrame:
    """Kolumny: data, przychod_gr, zamowienia. Dni bez sprzedaży mają zera."""
    dni = pd.date_range(od, do, freq="D", name="data")
    return (
        zamowienia.groupby(zamowienia["data"].dt.normalize())
        .agg(przychod_gr=("razem_gr", "sum"), zamowienia=("razem_gr", "size"))
        .reindex(dni, fill_value=0)
        .astype("int64")
        .reset_index()
    )


def bestsellery(pozycje: pd.DataFrame, ile: int = 5) -> pd.DataFrame:
    """Produkty o największej wartości sprzedaży (przed rabatami)."""
    return (
        pozycje.groupby(["sku", "nazwa"], as_index=False)
        .agg(sztuki=("ilosc", "sum"), wartosc_gr=("wartosc_gr", "sum"))
        .sort_values(["wartosc_gr", "sku"], ascending=[False, True])
        .head(ile)
        .reset_index(drop=True)
    )


def sprzedaz_kategorii(pozycje: pd.DataFrame) -> pd.DataFrame:
    """Wartość sprzedaży (przed rabatami) i udział procentowy kategorii."""
    df = (
        pozycje.groupby("kategoria", as_index=False)
        .agg(sztuki=("ilosc", "sum"), wartosc_gr=("wartosc_gr", "sum"))
        .sort_values("wartosc_gr", ascending=False)
        .reset_index(drop=True)
    )
    suma = df["wartosc_gr"].sum()
    return df.assign(udzial=(100 * df["wartosc_gr"] / suma).round(1) if suma else 0.0)


def do_csv(dzienny: pd.DataFrame) -> bytes:
    """Raport dzienny dla polskiego Excela: średnik, przecinek dziesiętny, UTF-8 z BOM."""
    df = pd.DataFrame(
        {
            "data": dzienny["data"].dt.strftime("%Y-%m-%d"),
            "zamowienia": dzienny["zamowienia"],
            "przychod_zl": dzienny["przychod_gr"] / 100,
        }
    )
    tekst = df.to_csv(index=False, sep=";", decimal=",", float_format="%.2f", lineterminator="\r\n")
    return tekst.encode("utf-8-sig")
