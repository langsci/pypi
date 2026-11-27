"""The plots: one for each book (cumulative downloads), and plots of the books with most downloads together. Needs matplotlib (extra `stats`)."""

import zlib
from pathlib import Path
from shutil import copyfile

import matplotlib as mpl

mpl.use("Agg")  # files only, no window
import matplotlib.pyplot as plt  # noqa: E402

from langsci.downloads.aggregate import Result  # noqa: E402
from langsci.downloads.report import title_of  # noqa: E402

MIN_FOR_OWN_PLOT = 20  # books with fewer downloads in all get no plot of their own
MIN_FOR_SHARED_PLOT = 30  # ... and are not shown in the plots of all books ("no test or bogus data")
BOOKS_PER_PLOT = 45
TIMEFRAME = 13  # months shown in the plots of all books
MARKERS = "v^osp*D"


def _style(axes) -> None:
    axes.spines["right"].set_visible(False)
    axes.spines["top"].set_visible(False)
    axes.yaxis.set_ticks_position("left")
    axes.xaxis.set_ticks_position("bottom")
    axes.set_ylabel("downloads")
    axes.set_xlabel("months")


def _figure(labels: list[str], timeframe: int, width: float):
    figure = plt.figure(figsize=(width, 12))
    plt.rc("legend", fontsize=9)
    shown = min(timeframe, len(labels))  # (a history shorter than the time frame has fewer ticks)
    plt.xticks(range(len(labels) + 1)[-shown:], [label[-5:].replace("_", "/") for label in labels[-shown:]], fontsize=10)
    return figure


def _save(figure, stem: Path) -> list[Path]:
    paths = [stem.with_suffix(".svg"), stem.with_suffix(".png")]
    for path in paths:
        figure.savefig(path)
    plt.close(figure)
    return paths


def plot_books(result: Result, directory: Path) -> list[Path]:
    """`<book>.svg` and `<book>.png` for every book with at least MIN_FOR_OWN_PLOT downloads; later editions get the plot of their first edition"""
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for book in sorted(result.stats):
        monthly = result.monthly_totals(book)
        cumulative = result.cumulative(book)
        if not cumulative or cumulative[-1] < MIN_FOR_OWN_PLOT:
            continue
        labels = [month for month, _ in monthly]
        sparse = [label if i % 4 == 0 else "." for i, label in enumerate(labels[::-1])][::-1]  # every fourth month is named
        width = max(6, int(len(cumulative) / 2))  # the standard width is 12; longer histories get wider plots
        figure = _figure(sparse, len(labels), width)
        axes = plt.subplot(111)
        _style(axes)
        xs, ys = range(0, len(labels) + 1), [0] + cumulative
        axes.plot(xs, ys, color="blue", linewidth=1.5)
        axes.text(len(xs) - 1, cumulative[-1], f" {cumulative[-1]}", fontsize=2 * width)
        bottom, top = plt.ylim()
        plt.ylim(bottom=max(0, bottom), top=top)
        written += _save(figure, directory / str(book))
    for later, first in sorted(result.merged.items()):
        for suffix in (".png", ".svg"):
            source = directory / f"{first}{suffix}"
            if source.exists():
                copyfile(source, directory / f"{later}{suffix}")
                written.append(directory / f"{later}{suffix}")
    return written


def _style_of(book: int, colors: list) -> tuple[str, tuple]:
    seed = zlib.crc32(f"{book}a".encode()) + 14  # the same book always gets the same marker and colour (the old script used the randomised hash())
    return MARKERS[seed % len(MARKERS)], colors[seed % len(colors)]


def plot_cumulative(result: Result, directory: Path) -> list[Path]:
    """`cumulativeall<N>.svg|png`: the last TIMEFRAME months of the books with most downloads, at most BOOKS_PER_PLOT books in a plot"""
    directory.mkdir(parents=True, exist_ok=True)
    labels = result.months()
    colormap = plt.get_cmap("Dark2")
    colors = [colormap(i / 44) for i in range(45)]
    points = min(TIMEFRAME, len(labels)) + 1  # the last 13 months, and the month before them as the starting point
    tallied = []
    for book in sorted(result.stats):
        cumulative = result.cumulative(book)
        if not cumulative:
            continue
        cumulative = [0] * max(0, points - len(cumulative)) + cumulative  # right-aligned: every book ends with the last month
        if cumulative[-1] >= MIN_FOR_SHARED_PLOT:
            tallied.append((cumulative[-1], book, cumulative))
    tallied.sort()
    if not tallied:
        return []
    plots = int(len(tallied) / BOOKS_PER_PLOT) + 1
    per_plot = max(1.0, len(tallied) / plots - 1)
    stretch = 25 / per_plot
    written = []
    for number in range(plots):
        figure = _figure(labels, TIMEFRAME, 12)
        axes = plt.subplot(111)
        _style(axes)
        plotted = 0
        while tallied:
            total, book, cumulative = tallied.pop()  # the largest first
            xs = list(range(len(labels) + 1))[-points:] + [None]
            ys = cumulative[-points:] + [None]
            marker, color = _style_of(book, colors)
            title = title_of(book)
            axes.plot(xs, ys, color=color, linewidth=1.5)
            axes.plot(xs, ys, marker, color=color, label=f"({ys[-2]}) {title[:50]}")
            axes.legend(loc="center left", bbox_to_anchor=(1, 0.5), frameon=False, numpoints=1, labelspacing=stretch)
            plotted += 1
            if plotted > per_plot:
                break
        bottom, top = plt.ylim()
        plt.ylim(bottom=max(0, bottom), top=top)
        box = axes.get_position()
        axes.set_position([box.x0, box.y0, box.width * 0.66, box.height])  # room for the legend
        written += _save(figure, directory / f"cumulativeall{number}")
    return written
