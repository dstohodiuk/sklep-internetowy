"""Raporty sprzedaży w Pandas.

Dwie funkcje ``ramka_*`` czytają bazę. Pozostałe przyjmują ``DataFrame`` i zwracają nowy
obiekt, bez zmieniania wejścia, dzięki czemu testuje się je bez bazy.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pandas as pd
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from .model import STATUSY_SPRZEDAZY
from .modele import Kategoria, KodRabatowy, PozycjaZamowienia, Produkt, Wariant, Zamowienie

BEZ_KODU = "bez kodu"
KOLUMNY_ZAMOWIEN = ["zamowienie_id", "data", "status", "razem_gr", "rabat_gr", "kod"]
KOLUMNY_POZYCJI = ["data", "status", "nazwa", "kategoria", "ilosc", "wartosc_gr"]


def _w_dniach(zapytanie: Select, od: date | None, do: date | None) -> Select:
    """Ogranicza zapytanie do dni od–do (włącznie), korzystając z indeksu na dacie."""
    if od is not None:
        zapytanie = zapytanie.where(Zamowienie.utworzono >= datetime.combine(od, time.min))
    if do is not None:
        koniec = datetime.combine(do + timedelta(days=1), time.min)
        zapytanie = zapytanie.where(Zamowienie.utworzono < koniec)
    return zapytanie


def ramka_zamowien(sesja: Session, od: date | None = None, do: date | None = None) -> pd.DataFrame:
    zapytanie = select(
        Zamowienie.id,
        Zamowienie.utworzono,
        Zamowienie.status,
        Zamowienie.razem_gr,
        Zamowienie.rabat_gr,
        KodRabatowy.kod,
    ).outerjoin(Zamowienie.kod)
    df = pd.DataFrame(sesja.execute(_w_dniach(zapytanie, od, do)).all(), columns=KOLUMNY_ZAMOWIEN)
    return df.assign(data=pd.to_datetime(df["data"]))


def ramka_pozycji(sesja: Session, od: date | None = None, do: date | None = None) -> pd.DataFrame:
    zapytanie = (
        select(
            Zamowienie.utworzono,
            Zamowienie.status,
            Produkt.nazwa,
            Kategoria.nazwa,
            PozycjaZamowienia.ilosc,
            PozycjaZamowienia.ilosc * PozycjaZamowienia.cena_gr,
        )
        .join(PozycjaZamowienia.zamowienie)
        .join(PozycjaZamowienia.wariant)
        .join(Wariant.produkt)
        .join(Produkt.kategoria)
    )
    df = pd.DataFrame(sesja.execute(_w_dniach(zapytanie, od, do)).all(), columns=KOLUMNY_POZYCJI)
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
    """Produkty o największej wartości sprzedaży (przed rabatami), wszystkie warianty razem."""
    return (
        pozycje.groupby("nazwa", as_index=False)
        .agg(sztuki=("ilosc", "sum"), wartosc_gr=("wartosc_gr", "sum"))
        .sort_values(["wartosc_gr", "nazwa"], ascending=[False, True])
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


def skutecznosc_promocji(zamowienia: pd.DataFrame) -> pd.DataFrame:
    """Porównuje zamówienia z każdym kodem i bez kodu.

    ``przychod_na_zl`` mówi, ile złotych przychodu przypada na złotówkę rabatu (NaN bez kodu).
    Zestawienie opisuje dane, ale nie dowodzi, że zakup nastąpił dzięki kodowi.
    """
    df = (
        zamowienia.assign(kod=zamowienia["kod"].astype(object).fillna(BEZ_KODU))
        .groupby("kod", as_index=False)
        .agg(
            zamowienia=("razem_gr", "size"),
            przychod_gr=("razem_gr", "sum"),
            rabat_gr=("rabat_gr", "sum"),
        )
        .sort_values(["przychod_gr", "kod"], ascending=[False, True])
        .reset_index(drop=True)
    )
    return df.assign(
        udzial=(100 * df["zamowienia"] / max(len(zamowienia), 1)).round(1),
        srednia_gr=(df["przychod_gr"] / df["zamowienia"]).round().astype("int64"),
        przychod_na_zl=(df["przychod_gr"] / df["rabat_gr"].where(df["rabat_gr"] > 0)).round(1),
    )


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
