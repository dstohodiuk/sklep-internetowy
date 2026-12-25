"""Wykresy Matplotlib. Każda funkcja zwraca ``Figure``, więc da się ją testować.

``Figure`` powstaje bez ``pyplot``, bo pyplot trzyma stan globalny i nie nadaje się do serwera.
"""

from __future__ import annotations

import io

import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

KOLOR = "#1f7a5a"
TEKST = "#17211b"
TEKST_2 = "#5b675f"
SIATKA = "#e1e6e0"
TLO = "#ffffff"


def _liczba(wartosc: float, _pozycja: int | None = None) -> str:
    return f"{wartosc:,.0f}".replace(",", " ")


def _nowy_wykres(wysokosc: float, szerokosc: float = 9) -> tuple[Figure, Axes]:
    fig = Figure(figsize=(szerokosc, wysokosc), facecolor=TLO, layout="constrained")
    ax = fig.add_subplot(facecolor=TLO)
    ax.spines[:].set_visible(False)
    ax.tick_params(colors=TEKST_2, length=0, labelsize=10)
    ax.set_axisbelow(True)
    return fig, ax


def _os_dat(ax: Axes) -> None:
    lokalizator = mdates.AutoDateLocator(minticks=4, maxticks=8)
    ax.xaxis.set_major_locator(lokalizator)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))
    ax.yaxis.set_major_formatter(FuncFormatter(_liczba))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.grid(axis="y", color=SIATKA, linewidth=1)
    ax.set_ylabel("zł", color=TEKST_2, rotation=0, labelpad=12)


def wykres_przychodu(dzienny: pd.DataFrame) -> Figure:
    fig, ax = _nowy_wykres(3.4)
    kwoty = dzienny["przychod_gr"] / 100
    ax.fill_between(dzienny["data"], kwoty, color=KOLOR, alpha=0.1, linewidth=0)
    ax.plot(dzienny["data"], kwoty, color=KOLOR, linewidth=2, solid_capstyle="round")
    _os_dat(ax)
    ax.set_ylim(bottom=0)
    return fig


def wykres_slupkowy(etykiety: pd.Series, wartosci_gr: pd.Series) -> Figure:
    """Poziome słupki od największego, z kwotą na końcu słupka."""
    fig, ax = _nowy_wykres(max(1.5, 0.45 * len(etykiety) + 0.2), szerokosc=5.4)
    kwoty = wartosci_gr / 100
    slupki = ax.barh(np.arange(len(etykiety)), kwoty, height=0.5, color=KOLOR)
    ax.bar_label(
        slupki, labels=[f"{_liczba(k)} zł" for k in kwoty], padding=6, color=TEKST, fontsize=10
    )
    ax.set_yticks(np.arange(len(etykiety)), etykiety, color=TEKST)
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.margins(x=0.2)
    return fig


def wykres_prognozy(dzienny: pd.DataFrame, prognoza_gr: np.ndarray) -> Figure:
    fig, ax = _nowy_wykres(3.4)
    historia = dzienny.tail(42)
    ostatni = historia["data"].iloc[-1]
    przyszle = pd.date_range(ostatni + pd.Timedelta(days=1), periods=len(prognoza_gr))
    ax.plot(
        historia["data"], historia["przychod_gr"] / 100, color=KOLOR, linewidth=2, label="Sprzedaż"
    )
    ax.plot(
        przyszle,
        np.asarray(prognoza_gr) / 100,
        color=TEKST_2,
        linewidth=2,
        linestyle=(0, (3, 2)),
        label="Prognoza",
    )
    _os_dat(ax)
    ax.set_ylim(bottom=0)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=2, frameon=False, labelcolor=TEKST_2)
    return fig


def do_svg(fig: Figure) -> bytes:
    bufor = io.BytesIO()
    fig.savefig(bufor, format="svg", metadata={"Date": None})
    return bufor.getvalue()
