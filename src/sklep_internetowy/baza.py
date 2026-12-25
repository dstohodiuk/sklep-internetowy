"""Połączenie z bazą SQLite."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .modele import Model


class Baza:
    """Silnik bazy i fabryka sesji. ``Baza(None)`` tworzy bazę w pamięci (do testów)."""

    def __init__(self, plik: Path | str | None = None) -> None:
        if plik is None:
            self.silnik = create_engine(
                "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
        else:
            Path(plik).parent.mkdir(parents=True, exist_ok=True)
            self.silnik = create_engine(URL.create("sqlite", database=str(plik)))
        event.listen(self.silnik, "connect", _wlacz_klucze_obce)
        self._sesje = sessionmaker(self.silnik)

    def utworz_tabele(self) -> None:
        Model.metadata.create_all(self.silnik)

    def sesja(self) -> Session:
        return self._sesje()

    def skopiuj_do(self, cel: Baza) -> None:
        """Przenosi całą zawartość bazy jedną operacją, zastępując zawartość celu."""
        with self.silnik.connect() as zrodlo, cel.silnik.connect() as docelowe:
            zrodlo.connection.driver_connection.backup(docelowe.connection.driver_connection)

    def zamknij(self) -> None:
        self.silnik.dispose()


def _wlacz_klucze_obce(polaczenie, _rekord) -> None:
    # SQLite domyślnie NIE pilnuje kluczy obcych.
    kursor = polaczenie.cursor()
    kursor.execute("PRAGMA foreign_keys = ON")
    kursor.close()
