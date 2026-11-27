"""Download statistics of the LangSci books: read the reports of the different sources, keep them, add them up, plot them.

    sources.py     readers of the report files (OMP, OAPEN/COUNTER, the historical awstats table)
    store.py       what has been read is kept in a SQLite file, so a file is read only once
    aggregate.py   the figures per book and month: sources added up, Zenodo reconstructed, editions merged, corrections applied
    report.py      the tables (rankings, the CSV of all months, suspicious figures)
    plots.py       the plots (matplotlib)
    cli.py         the command: scripts/statstools/downloadstats.py

See new/docs/downloadstats.md.
"""
