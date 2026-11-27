"""The tables: rankings of the books, and the CSV of all months (which is also the input of the next year: `langscidownloads_*.csv`)."""

from pathlib import Path

from langsci.catalog.titlemapping import ID_to_title
from langsci.downloads.aggregate import Result

# a title in the title data that is shown differently in the plots and rankings
DISPLAY_TITLES = {"语法理论": "Grammatical theory (Chinese edition)"}
CSV_NAME = "langscidownloads.csv"  # (no underscore: it is not read back as the awstats history by mistake)


def title_of(book: int) -> str:
    title = ID_to_title.get(book, f"book {book}")
    return DISPLAY_TITLES.get(title, title)


def months_before(month: str, count: int) -> list[str]:
    """The `count` months ending with `month` (a calendar window, also for months without any figure)"""
    year, number = int(month[:4]), int(month[5:7])
    out = []
    for _ in range(count):
        out.append(f"{year}_{number:02}")
        year, number = (year - 1, 12) if number == 1 else (year, number - 1)
    return out[::-1]


def rankings(result: Result, month: str, top: int = 4) -> str:
    """The books with the most downloads in `month`, in the 12 months ending with it, and in all, as text"""
    last12 = months_before(month, 12)
    per_month, per_year, lifetime = [], [], []
    for book, figures in result.stats.items():
        per_month.append((figures.get(month, {}).get("total", 0), book))
        per_year.append((sum(figures.get(m, {}).get("total", 0) for m in last12), book))
        lifetime.append((sum(f.get("total", 0) for f in figures.values()), book))
    out = []
    for heading, entries in ((f"Highest downloads in {month}", per_month), (f"Highest downloads in the 12 months until {month}", per_year), ("Highest overall downloads", lifetime)):
        out += [heading, 30 * "-"]
        best = sorted(entries, reverse=True)[:top]
        out += [f"{i}. {title_of(book)}: {downloads:,} downloads" for i, (downloads, book) in enumerate(best, start=1) if downloads]
        out.append(30 * "-")
    total = sum(f.get("total", 0) for figures in result.stats.values() for f in figures.values())
    out.append(f"Total downloads over all books and all months: {total:,}")
    return "\n".join(out)


def write_csv(result: Result, path: Path) -> int:
    """`month,downloads of book 1,downloads of book 2,...` with a header line of book IDs; returns the number of month rows"""
    highest = max(result.stats, default=0)
    months = result.months()
    lines = [",".join([""] + [str(book) for book in range(1, highest + 1)])]
    for month in months:
        row = [month] + [str(result.stats.get(book, {}).get(month, {}).get("total", 0)) for book in range(1, highest + 1)]
        lines.append(",".join(row))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(months)
