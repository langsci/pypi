"""downloadstats: read the download reports in a directory, add them up, write the plots and tables.

    downloadstats [--dir DIR] [--out DIR] [--month YYYY_MM] [--no-plots] [--show BOOK ...] [--rebuild]

Input (in --dir, default the current directory; see new/docs/downloadstats.md):
    langscidownloads_2023.csv       the history up to 2023_11 (--history; the older langscidownloads_*.csv are not read)
    statistics-YYYYMM.csv           the OMP report of a month
    OAPEN_*.csv, monthly_requests_per_title.csv   the OAPEN COUNTER exports
    downloads.db                    the Zenodo numbers (written by zenodostats; --zenodo-db)
Output (in --out, default the current directory): <book>.svg|png, cumulativeall<N>.svg|png, langscidownloads.csv, and the rankings on the screen.
What was read is kept in downloadstats_state.db (--state): a report file is read once; run the command again after every new month.
"""

import argparse
import sys
from pathlib import Path

from langsci.downloads import aggregate, report
from langsci.downloads.sources import DEFAULT_HISTORY
from langsci.downloads.store import Store


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Add up the download reports of the LangSci books; write plots and tables")
    parser.add_argument("--dir", type=Path, default=Path("."), help="the directory with the report files (default: the current directory)")
    parser.add_argument("--out", type=Path, default=Path("."), help="where plots and tables go (default: the current directory)")
    parser.add_argument("--state", type=Path, help="the SQLite file in which what was read is kept (default: DIR/downloadstats_state.db)")
    parser.add_argument("--zenodo-db", type=Path, help="the Zenodo database (default: DIR/downloads.db)")
    parser.add_argument("--month", help="the month of the rankings, YYYY_MM (default: the latest month with figures)")
    parser.add_argument("--no-plots", action="store_true", help="write the CSV and the rankings only")
    parser.add_argument("--show", type=int, nargs="+", metavar="BOOK", help="print the figures of these books by month and source, and nothing else")
    parser.add_argument("--rebuild", action="store_true", help="forget what was kept and read all files again")
    parser.add_argument("--history", default=DEFAULT_HISTORY, help="the file with the history up to 2023_11 (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.month and not (len(args.month) == 7 and args.month[4] == "_" and args.month[:4].isdigit() and args.month[5:].isdigit()):
        parser.error("--month must look like 2026_03")

    state = args.state or args.dir / "downloadstats_state.db"
    store = Store(state)
    try:
        outcome = store.update(args.dir, rebuild=args.rebuild, history=args.history)
        print(f"Reports: {len(outcome.read)} read, {len(outcome.unchanged)} unchanged, {len(outcome.kept)} kept from earlier runs (no longer in {args.dir})")
        for name in outcome.read:
            print(f"  read {name}")
        for name, why in outcome.unreadable.items():
            print(f"  CANNOT READ {name}: {why}", file=sys.stderr)
        result = aggregate.aggregate(store, args.zenodo_db or args.dir / "downloads.db")
    finally:
        store.close()

    for note in result.notes:
        print(f"Note: {note}")
    if result.unmatched:
        print("Titles that are not in the title data (add them to langsci/catalog/data/title_aliases.csv; their downloads are not counted):")
        for title, downloads in sorted(result.unmatched.items(), key=lambda item: -item[1]):
            print(f"  {title!r}: {downloads:,} downloads")
    if args.show:
        for book in args.show:
            print(aggregate.describe(result, book))
        return 0

    if not result.months():
        print("No figures at all: nothing to write.", file=sys.stderr)
        return 1
    month = args.month or result.months()[-1]
    args.out.mkdir(parents=True, exist_ok=True)
    rows = report.write_csv(result, args.out / report.CSV_NAME)
    print(f"{args.out / report.CSV_NAME} written ({rows} months)")
    if not args.no_plots:
        from langsci.downloads import plots  # matplotlib is only needed here

        written = plots.plot_books(result, args.out) + plots.plot_cumulative(result, args.out)
        print(f"{len(written)} plot files written to {args.out}")
    print()
    print(report.rankings(result, month))
    return 1 if outcome.unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
