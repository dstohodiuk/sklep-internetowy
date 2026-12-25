from datetime import date

import pytest

from sklep_internetowy import cli, demo, raporty


def test_demo_tworzy_spojne_dane(serwis):
    dzis = date(2026, 5, 20)
    liczba = demo.wypelnij(serwis, dzis, dni=30)
    ramka = raporty.ramka_zamowien(serwis.sesja)
    assert len(ramka) == liczba > 30
    assert ramka["data"].max().date() < dzis
    # Generowanie historii nie zmienia stanów z cennika.
    assert {w.sku: w.stan for p in serwis.produkty() for w in p.warianty}["KAW-001"] == 38


@pytest.fixture
def maly_sklep(tmp_path, monkeypatch):
    monkeypatch.setenv("SKLEP_BAZA", str(tmp_path / "sklep.db"))
    monkeypatch.setenv("SKLEP_SECRET_KEY", "test")
    pelne = demo.wypelnij
    monkeypatch.setattr(demo, "wypelnij", lambda serwis: pelne(serwis, dni=10))


def test_cli_raport(maly_sklep, capsys):
    assert cli.main(["raport", "--dni", "30"]) == 0
    assert "Bestsellery" in capsys.readouterr().out
    cli.main(["raport"])
    assert "Pusta baza" not in capsys.readouterr().out  # demo powstaje tylko raz


def test_cli_start_uruchamia_serwer(maly_sklep, monkeypatch):
    wywolania = []
    monkeypatch.setattr("flask.Flask.run", lambda _app, **opcje: wywolania.append(opcje))
    assert cli.main(["start", "--port", "8123"]) == 0
    assert wywolania == [{"host": "127.0.0.1", "port": 8123}]
