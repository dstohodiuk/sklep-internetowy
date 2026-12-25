"""Modele SQLAlchemy, czyli schemat bazy danych (diagram znajduje się w README)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .model import StatusZamowienia
from .pieniadze import formatuj_zl
from .rabaty import Rabat, utworz_rabat
from .wyjatki import KodRabatowyError


class Model(DeclarativeBase):
    """Klasa bazowa modeli ORM."""


class Kategoria(Model):
    __tablename__ = "kategorie"

    id: Mapped[int] = mapped_column(primary_key=True)
    nazwa: Mapped[str] = mapped_column(String(50), unique=True)

    produkty: Mapped[list[Produkt]] = relationship(back_populates="kategoria")


class Produkt(Model):
    """Wspólny opis. Cenę, SKU i stan magazynowy ma dopiero wariant."""

    __tablename__ = "produkty"

    id: Mapped[int] = mapped_column(primary_key=True)
    nazwa: Mapped[str] = mapped_column(String(100), unique=True)
    opis: Mapped[str] = mapped_column(default="")
    kolor: Mapped[str] = mapped_column(String(7), default="#2f6b4f")
    aktywny: Mapped[bool] = mapped_column(default=True)
    kategoria_id: Mapped[int] = mapped_column(ForeignKey("kategorie.id"), index=True)

    kategoria: Mapped[Kategoria] = relationship(back_populates="produkty")
    warianty: Mapped[list[Wariant]] = relationship(
        back_populates="produkt", order_by="Wariant.cena_gr, Wariant.id"
    )

    @property
    def cena_od_gr(self) -> int:
        return min((w.cena_gr for w in self.warianty), default=0)

    @property
    def stan(self) -> int:
        return sum(w.stan for w in self.warianty)


class Wariant(Model):
    """To, co klient naprawdę kupuje, np. „Etiopia Yirgacheffe, 250 g”."""

    __tablename__ = "warianty"
    __table_args__ = (
        UniqueConstraint("produkt_id", "nazwa", name="uq_wariant_nazwa"),
        CheckConstraint("cena_gr > 0", name="ck_wariant_cena"),
        CheckConstraint("stan >= 0", name="ck_wariant_stan"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    produkt_id: Mapped[int] = mapped_column(ForeignKey("produkty.id"))
    sku: Mapped[str] = mapped_column(String(20), unique=True)
    nazwa: Mapped[str] = mapped_column(String(50), default="")  # pusta, gdy wariant jest jeden
    cena_gr: Mapped[int]
    stan: Mapped[int] = mapped_column(default=0)

    produkt: Mapped[Produkt] = relationship(back_populates="warianty")

    @property
    def pelna_nazwa(self) -> str:
        return f"{self.produkt.nazwa}, {self.nazwa}" if self.nazwa else self.produkt.nazwa


class KodRabatowy(Model):
    __tablename__ = "kody_rabatowe"
    __table_args__ = (
        CheckConstraint("rodzaj IN ('procent', 'kwota', 'dostawa', '2za1')", name="ck_kod_rodzaj"),
        CheckConstraint("limit_uzyc IS NULL OR uzyto <= limit_uzyc", name="ck_kod_limit"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kod: Mapped[str] = mapped_column(String(20), unique=True)
    rodzaj: Mapped[str] = mapped_column(String(10))
    wartosc: Mapped[int] = mapped_column(default=0)  # procenty albo grosze
    min_wartosc_gr: Mapped[int] = mapped_column(default=0)
    wazny_do: Mapped[date | None]
    limit_uzyc: Mapped[int | None]
    uzyto: Mapped[int] = mapped_column(default=0)

    @property
    def rabat(self) -> Rabat:
        return utworz_rabat(self.rodzaj, self.wartosc)

    def sprawdz(self, produkty_gr: int, dzis: date) -> None:
        """Zgłasza ``KodRabatowyError``, jeśli kodu nie można teraz użyć."""
        if self.wazny_do is not None and dzis > self.wazny_do:
            raise KodRabatowyError(f"Kod {self.kod} wygasł {self.wazny_do:%d.%m.%Y}.")
        if self.limit_uzyc is not None and self.uzyto >= self.limit_uzyc:
            raise KodRabatowyError(f"Limit użyć kodu {self.kod} został wyczerpany.")
        if produkty_gr < self.min_wartosc_gr:
            raise KodRabatowyError(
                f"Kod {self.kod} działa od {formatuj_zl(self.min_wartosc_gr)} wartości produktów."
            )


class Zamowienie(Model):
    __tablename__ = "zamowienia"
    __table_args__ = (CheckConstraint("razem_gr >= 0", name="ck_zamowienie_razem"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    numer: Mapped[str] = mapped_column(String(20), unique=True)
    klient: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(120))
    adres: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(15), default=StatusZamowienia.NOWE.value)
    utworzono: Mapped[datetime] = mapped_column(index=True)
    produkty_gr: Mapped[int]
    dostawa_gr: Mapped[int]
    rabat_gr: Mapped[int] = mapped_column(default=0)
    razem_gr: Mapped[int]
    kod_id: Mapped[int | None] = mapped_column(ForeignKey("kody_rabatowe.id"))

    kod: Mapped[KodRabatowy | None] = relationship()
    pozycje: Mapped[list[PozycjaZamowienia]] = relationship(
        back_populates="zamowienie", cascade="all, delete-orphan"
    )
    historia: Mapped[list[ZmianaStatusu]] = relationship(
        cascade="all, delete-orphan", order_by="ZmianaStatusu.id"
    )

    @property
    def stan(self) -> StatusZamowienia:
        return StatusZamowienia(self.status)


class PozycjaZamowienia(Model):
    """Relacja N-N zamówienie–wariant. Nazwa i cena są kopią z chwili zakupu."""

    __tablename__ = "pozycje_zamowien"
    __table_args__ = (
        UniqueConstraint("zamowienie_id", "wariant_id", name="uq_pozycja"),
        CheckConstraint("ilosc > 0", name="ck_pozycja_ilosc"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    zamowienie_id: Mapped[int] = mapped_column(ForeignKey("zamowienia.id"))
    wariant_id: Mapped[int] = mapped_column(ForeignKey("warianty.id"))
    nazwa: Mapped[str] = mapped_column(String(160))
    cena_gr: Mapped[int]
    ilosc: Mapped[int]

    zamowienie: Mapped[Zamowienie] = relationship(back_populates="pozycje")
    wariant: Mapped[Wariant] = relationship()

    @property
    def wartosc_gr(self) -> int:
        return self.cena_gr * self.ilosc


class ZmianaStatusu(Model):
    __tablename__ = "historia_statusow"

    id: Mapped[int] = mapped_column(primary_key=True)
    zamowienie_id: Mapped[int] = mapped_column(ForeignKey("zamowienia.id"), index=True)
    status: Mapped[str] = mapped_column(String(15))
    kiedy: Mapped[datetime]
