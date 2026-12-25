"""Logika sklepu. Widoki WWW, REST API i dane demo korzystają z tej samej klasy."""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import date, datetime

import pandas as pd
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .model import Koszyk, PozycjaKoszyka, StatusZamowienia, sprawdz_ilosc
from .modele import (
    Kategoria,
    KodRabatowy,
    PozycjaZamowienia,
    Produkt,
    Zamowienie,
    ZmianaStatusu,
)
from .rabaty import utworz_rabat
from .wyjatki import (
    BladWalidacjiError,
    BrakMagazynowyError,
    DuplikatError,
    KodRabatowyError,
    NiepoprawnyStanTransakcjiError,
    NieZnalezionoError,
)

SORTOWANIE = {
    "nazwa": Produkt.nazwa.asc(),
    "cena-rosnaco": Produkt.cena_gr.asc(),
    "cena-malejaco": Produkt.cena_gr.desc(),
}
WZOR_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
WZOR_KOLORU = re.compile(r"#[0-9a-fA-F]{6}")
MAKS_STAN = 1_000_000


class SklepSerwis:
    def __init__(self, sesja: Session) -> None:
        self.sesja = sesja

    @contextmanager
    def _transakcja(self) -> Iterator[None]:
        """Wszystko albo nic: przy dowolnym błędzie wycofuje wszystkie zmiany."""
        try:
            yield
            self.sesja.commit()
        except BaseException:
            self.sesja.rollback()
            raise

    # ---------------------------------------------------------------- katalog

    def kategorie(self) -> list[Kategoria]:
        return list(self.sesja.scalars(select(Kategoria).order_by(Kategoria.id)))

    def produkty(
        self,
        szukaj: str = "",
        kategoria_id: int | None = None,
        sortuj: str = "nazwa",
        tylko_aktywne: bool = True,
    ) -> list[Produkt]:
        zapytanie = select(Produkt).options(joinedload(Produkt.kategoria))
        if tylko_aktywne:
            zapytanie = zapytanie.where(Produkt.aktywny)
        if kategoria_id is not None:
            zapytanie = zapytanie.where(Produkt.kategoria_id == kategoria_id)
        zapytanie = zapytanie.order_by(SORTOWANIE.get(sortuj, SORTOWANIE["nazwa"]))
        produkty = list(self.sesja.scalars(zapytanie))
        # LIKE w SQLite nie łączy wielkich i małych polskich liter, więc filtrujemy tutaj.
        fraza = szukaj.strip().casefold()
        return [p for p in produkty if fraza in f"{p.nazwa} {p.opis}".casefold()]

    def produkt(self, produkt_id: int, tylko_aktywny: bool = True) -> Produkt:
        produkt = self.sesja.get(Produkt, produkt_id)
        if produkt is None or (tylko_aktywny and not produkt.aktywny):
            raise NieZnalezionoError("Nie ma takiego produktu.")
        return produkt

    def zapisz_produkt(
        self,
        *,
        sku: str,
        nazwa: str,
        cena_gr: int,
        stan: int,
        kategoria: str,
        opis: str = "",
        kolor: str = "#2f6b4f",
        aktywny: bool = True,
        produkt_id: int | None = None,
    ) -> Produkt:
        """Dodaje produkt albo zmienia istniejący (gdy podano ``produkt_id``)."""
        sku, nazwa, kategoria = sku.strip().upper(), nazwa.strip(), kategoria.strip()
        if not sku or not nazwa or not kategoria:
            raise BladWalidacjiError("SKU, nazwa i kategoria są wymagane.")
        if len(sku) > 20 or len(nazwa) > 100 or len(kategoria) > 50:
            raise BladWalidacjiError("Zbyt długie SKU, nazwa lub kategoria.")
        if cena_gr <= 0:
            raise BladWalidacjiError("Cena musi być większa od zera.")
        if not 0 <= stan <= MAKS_STAN:
            raise BladWalidacjiError("Stan magazynowy jest poza dozwolonym zakresem.")
        if not WZOR_KOLORU.fullmatch(kolor):
            raise BladWalidacjiError("Kolor musi mieć postać #rrggbb.")

        produkt = Produkt() if produkt_id is None else self.produkt(produkt_id, False)
        try:
            with self._transakcja():
                with self.sesja.no_autoflush:
                    produkt.kategoria = self._kategoria(kategoria)
                produkt.sku, produkt.nazwa, produkt.opis = sku, nazwa, opis.strip()
                produkt.cena_gr, produkt.stan = cena_gr, stan
                produkt.kolor, produkt.aktywny = kolor, aktywny
                self.sesja.add(produkt)
        except IntegrityError:
            raise DuplikatError(f"Produkt o SKU {sku} już istnieje.") from None
        return produkt

    def _kategoria(self, nazwa: str) -> Kategoria:
        kategoria = self.sesja.scalar(select(Kategoria).where(Kategoria.nazwa == nazwa))
        if kategoria is None:
            kategoria = Kategoria(nazwa=nazwa)
            self.sesja.add(kategoria)
        return kategoria

    def importuj_produkty(self, ramka: pd.DataFrame) -> tuple[int, int]:
        """Zapisuje oczyszczoną ramkę z ``import_csv``. Zwraca (dodane, zaktualizowane)."""
        dodane = zaktualizowane = 0
        with self._transakcja():
            for wiersz in ramka.to_dict("records"):
                produkt = self.sesja.scalar(select(Produkt).where(Produkt.sku == wiersz["sku"]))
                if produkt is None:
                    produkt = Produkt(sku=wiersz["sku"])
                    dodane += 1
                else:
                    zaktualizowane += 1
                with self.sesja.no_autoflush:
                    produkt.kategoria = self._kategoria(wiersz["kategoria"])
                produkt.nazwa = wiersz["nazwa"]
                produkt.cena_gr = int(wiersz["cena_gr"])
                produkt.stan = int(wiersz["stan"])
                # Brak opisu lub koloru w pliku nie kasuje wartości zapisanych wcześniej.
                if wiersz["opis"]:
                    produkt.opis = wiersz["opis"]
                if wiersz["kolor"]:
                    produkt.kolor = wiersz["kolor"]
                self.sesja.add(produkt)
                self.sesja.flush()
        return dodane, zaktualizowane

    # ---------------------------------------------------------- kody rabatowe

    def kody(self) -> list[KodRabatowy]:
        return list(self.sesja.scalars(select(KodRabatowy).order_by(KodRabatowy.kod)))

    def dodaj_kod(
        self,
        kod: str,
        rodzaj: str,
        wartosc: int = 0,
        min_wartosc_gr: int = 0,
        wazny_do: date | None = None,
        limit_uzyc: int | None = None,
    ) -> KodRabatowy:
        kod = kod.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{3,20}", kod):
            raise BladWalidacjiError("Kod musi mieć 3–20 znaków: litery A–Z i cyfry.")
        if limit_uzyc is not None and limit_uzyc < 1:
            raise BladWalidacjiError("Limit użyć musi być dodatni.")
        utworz_rabat(rodzaj, wartosc)  # walidacja rodzaju i wartości
        nowy = KodRabatowy(
            kod=kod,
            rodzaj=rodzaj,
            wartosc=wartosc,
            min_wartosc_gr=min_wartosc_gr,
            wazny_do=wazny_do,
            limit_uzyc=limit_uzyc,
        )
        try:
            with self._transakcja():
                self.sesja.add(nowy)
        except IntegrityError:
            raise DuplikatError(f"Kod {kod} już istnieje.") from None
        return nowy

    def znajdz_kod(self, kod: str, produkty_gr: int, dzis: date | None = None) -> KodRabatowy:
        """Zwraca kod gotowy do użycia albo zgłasza ``KodRabatowyError``."""
        znaleziony = self.sesja.scalar(
            select(KodRabatowy).where(KodRabatowy.kod == kod.strip().upper())
        )
        if znaleziony is None:
            raise KodRabatowyError("Nie ma takiego kodu rabatowego.")
        znaleziony.sprawdz(produkty_gr, dzis or date.today())
        return znaleziony

    # ---------------------------------------------------- koszyk i zamówienia

    def koszyk(self, zawartosc: Mapping[int, int]) -> Koszyk:
        """Buduje koszyk z par produkt → ilość, z aktualnymi cenami z bazy."""
        if not zawartosc:
            return Koszyk()
        produkty = self.sesja.scalars(
            select(Produkt).where(Produkt.id.in_(zawartosc), Produkt.aktywny).order_by(Produkt.id)
        )
        return Koszyk(
            [
                PozycjaKoszyka(p.id, p.nazwa, p.cena_gr, sprawdz_ilosc(zawartosc[p.id]))
                for p in produkty
            ]
        )

    def sprawdz_dostepnosc(self, produkt_id: int, ilosc: int) -> None:
        produkt = self.produkt(produkt_id)
        if ilosc > produkt.stan:
            raise BrakMagazynowyError(produkt.nazwa, ilosc, produkt.stan)

    def zloz_zamowienie(
        self,
        zawartosc: Mapping[int, int],
        klient: str,
        email: str,
        adres: str,
        kod: str | None = None,
        teraz: datetime | None = None,
    ) -> Zamowienie:
        """Składa zamówienie w jednej transakcji: magazyn, kod rabatowy i zapis zamówienia."""
        teraz = teraz or datetime.now()
        klient, email, adres = klient.strip(), email.strip(), adres.strip()
        if not klient or not adres:
            raise BladWalidacjiError("Podaj imię i nazwisko oraz adres dostawy.")
        if len(klient) > 100 or len(email) > 120 or len(adres) > 200:
            raise BladWalidacjiError("Dane zamawiającego są zbyt długie.")
        if not WZOR_EMAIL.fullmatch(email):
            raise BladWalidacjiError("Podaj poprawny adres e-mail.")

        koszyk = self.koszyk(zawartosc)
        if not koszyk.pozycje:
            raise BladWalidacjiError("Koszyk jest pusty.")
        if len(koszyk.pozycje) != len(zawartosc):
            raise NieZnalezionoError("Część produktów z koszyka nie jest już dostępna.")

        with self._transakcja():
            for pozycja in koszyk.pozycje:
                self._zdejmij_z_magazynu(pozycja)

            uzyty_kod = None
            if kod:
                uzyty_kod = self.znajdz_kod(kod, koszyk.produkty_gr, teraz.date())
                self._wykorzystaj_kod(uzyty_kod)
                koszyk.rabat = uzyty_kod.rabat

            zamowienie = Zamowienie(
                numer=f"{teraz:%Y}-{secrets.token_hex(6).upper()}",
                klient=klient,
                email=email,
                adres=adres,
                status=StatusZamowienia.NOWE.value,
                utworzono=teraz,
                produkty_gr=koszyk.produkty_gr,
                dostawa_gr=koszyk.dostawa_gr,
                rabat_gr=koszyk.rabat_gr,
                razem_gr=koszyk.razem_gr,
                kod=uzyty_kod,
                pozycje=[
                    PozycjaZamowienia(
                        produkt_id=p.produkt_id, nazwa=p.nazwa, cena_gr=p.cena_gr, ilosc=p.ilosc
                    )
                    for p in koszyk.pozycje
                ],
                historia=[ZmianaStatusu(status=StatusZamowienia.NOWE.value, kiedy=teraz)],
            )
            self.sesja.add(zamowienie)
        return zamowienie

    def _zdejmij_z_magazynu(self, pozycja: PozycjaKoszyka) -> None:
        # Warunek jest częścią UPDATE, więc dwóch klientów nie kupi tej samej ostatniej sztuki.
        wynik = self.sesja.execute(
            update(Produkt)
            .where(Produkt.id == pozycja.produkt_id, Produkt.stan >= pozycja.ilosc)
            .values(stan=Produkt.stan - pozycja.ilosc)
        )
        if wynik.rowcount == 0:
            dostepne = self.sesja.scalar(
                select(Produkt.stan).where(Produkt.id == pozycja.produkt_id)
            )
            raise BrakMagazynowyError(pozycja.nazwa, pozycja.ilosc, dostepne or 0)

    def _wykorzystaj_kod(self, kod: KodRabatowy) -> None:
        wynik = self.sesja.execute(
            update(KodRabatowy)
            .where(
                KodRabatowy.id == kod.id,
                KodRabatowy.limit_uzyc.is_(None) | (KodRabatowy.uzyto < KodRabatowy.limit_uzyc),
            )
            .values(uzyto=KodRabatowy.uzyto + 1)
        )
        if wynik.rowcount == 0:
            raise KodRabatowyError(f"Limit użyć kodu {kod.kod} został wyczerpany.")

    def zmien_status(
        self, zamowienie: Zamowienie, nowy: StatusZamowienia, teraz: datetime | None = None
    ) -> Zamowienie:
        """Zmienia status. Anulowanie oddaje towar do magazynu i zwalnia kod rabatowy."""
        obecny = zamowienie.stan
        obecny.sprawdz_przejscie(nowy)
        with self._transakcja():
            wynik = self.sesja.execute(
                update(Zamowienie)
                .where(Zamowienie.id == zamowienie.id, Zamowienie.status == obecny.value)
                .values(status=nowy.value)
            )
            if wynik.rowcount == 0:  # ktoś zmienił status w międzyczasie
                raise NiepoprawnyStanTransakcjiError(obecny.value, nowy.value)
            zamowienie.historia.append(
                ZmianaStatusu(status=nowy.value, kiedy=teraz or datetime.now())
            )
            if nowy is StatusZamowienia.ANULOWANE:
                for pozycja in zamowienie.pozycje:
                    self.sesja.execute(
                        update(Produkt)
                        .where(Produkt.id == pozycja.produkt_id)
                        .values(stan=Produkt.stan + pozycja.ilosc)
                    )
                if zamowienie.kod_id is not None:
                    self.sesja.execute(
                        update(KodRabatowy)
                        .where(KodRabatowy.id == zamowienie.kod_id, KodRabatowy.uzyto > 0)
                        .values(uzyto=KodRabatowy.uzyto - 1)
                    )
        return zamowienie

    def zamowienie(self, numer: str) -> Zamowienie:
        znalezione = self.sesja.scalar(select(Zamowienie).where(Zamowienie.numer == numer))
        if znalezione is None:
            raise NieZnalezionoError("Nie ma takiego zamówienia.")
        return znalezione

    def zamowienia(self, status: StatusZamowienia | None = None, limit: int = 100):
        zapytanie = select(Zamowienie).order_by(Zamowienie.utworzono.desc()).limit(limit)
        if status is not None:
            zapytanie = zapytanie.where(Zamowienie.status == status.value)
        return list(self.sesja.scalars(zapytanie))

    def liczba_wg_statusu(self) -> dict[str, int]:
        wiersze = self.sesja.execute(
            select(Zamowienie.status, func.count()).group_by(Zamowienie.status)
        )
        return {status: liczba for status, liczba in wiersze}
