"""Warstwa WWW: fabryka aplikacji Flask."""

from __future__ import annotations

import hmac
import os
import secrets
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask, abort, g, request, session

from ..baza import Baza
from ..pieniadze import formatuj_zl
from . import admin, api, bledy, sklep

KATALOG_PROJEKTU = Path(__file__).resolve().parents[3]


def domyslna_baza() -> Path:
    return Path(os.environ.get("SKLEP_BAZA", KATALOG_PROJEKTU / "instance" / "sklep.db"))


def create_app(konfiguracja: Mapping[str, Any] | None = None, baza: Baza | None = None) -> Flask:
    """Tworzy aplikację. Testy podają własną konfigurację i bazę w pamięci."""
    app = Flask(__name__)
    app.config.update(
        HASLO_ADMINA=os.environ.get("SKLEP_HASLO_ADMINA", "admin"),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.from_mapping(konfiguracja or {})
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _klucz_sesji()

    app.extensions["baza"] = baza or Baza(domyslna_baza())
    app.extensions["baza"].utworz_tabele()

    app.register_blueprint(sklep.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(api.bp)
    bledy.zarejestruj(app)

    app.before_request(_sprawdz_csrf)
    app.teardown_appcontext(_zamknij_sesje)
    app.add_template_filter(formatuj_zl, "zl")
    # Zmienne globalne Jinja działają także w makrach importowanych przez „from … import”.
    app.add_template_global(_token_csrf, "token_csrf")
    app.add_template_global(sklep.w_koszyku, "w_koszyku")
    return app


def _klucz_sesji() -> str:
    """Losowy klucz zapisany lokalnie: nie trafia do repozytorium, przeżywa restart."""
    if klucz := os.environ.get("SKLEP_SECRET_KEY"):
        return klucz
    plik = KATALOG_PROJEKTU / "instance" / "secret_key"
    if not plik.exists():
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(secrets.token_hex(32), encoding="ascii")
    return plik.read_text(encoding="ascii")


def _token_csrf() -> str:
    return session.setdefault("csrf", secrets.token_hex(16))


def _sprawdz_csrf() -> None:
    # API nie używa ciasteczek, więc nie grozi mu CSRF.
    if request.method != "POST" or request.blueprint == "api":
        return
    if not hmac.compare_digest(
        session.get("csrf", "").encode() or b"-", request.form.get("csrf", "").encode()
    ):
        abort(400, "Sesja formularza wygasła. Odśwież stronę i spróbuj ponownie.")


def _zamknij_sesje(_blad: BaseException | None) -> None:
    if serwis := g.pop("serwis", None):
        serwis.sesja.close()
