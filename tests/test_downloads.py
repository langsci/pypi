"""langsci.downloads: the readers of the reports, the state file, the adding up (with the rules for Zenodo), the tables, the plots, the command.

All with small files made here in the formats of the real reports (a UTF-8 BOM in the OMP report, a header of five lines, quoted titles)."""

import sqlite3
from pathlib import Path

import pytest

from langsci.catalog.titlemapping import ID_to_title
from langsci.downloads import aggregate, cli, report, sources
from langsci.downloads.store import Store

TITLE_292 = ID_to_title[292]  # "Language change for the worse"
TITLE_46 = ID_to_title[46]  # first edition; 101 and 224 are later editions of it
TITLE_101 = ID_to_title[101]


def omp_report(rows: list[tuple[str, int]], trailer: bool = False) -> str:
    head = (
        '\ufeff"PKP Usage statistics report"\n"PKP Default usage statistics report (COUNTER ready)"\n"Metric: omp::counter"\n'
        '"Report URL: https://example.org/report?a=b"\n\n,Monograph,Count\n'
    )
    body = "".join(f',"{title}",{count}\n' for title, count in rows)
    return head + body + ('"total",\n' if trailer else "")


def counter_csv(rows: list[tuple[str, dict[str, int]]]) -> str:
    months = sorted({m for _, per in rows for m in per})
    head = '\ufeff"id","title","publisherName",' + ",".join(f'"monthTotals.{m}"' for m in months) + ',"total"\n'
    lines = [f'"x/1","{title}","LSP",' + ",".join(str(per.get(m, 0)) for m in months) + f",{sum(per.values())}\n" for title, per in rows]
    return head + "".join(lines)


def awstats_csv(table: dict[str, dict[int, int]], highest: int = 4) -> str:
    lines = [",".join([""] + [str(i) for i in range(1, highest + 1)])]
    for month, per_book in table.items():
        lines.append(",".join([month] + [str(per_book.get(i, 0)) for i in range(1, highest + 1)]))
    return "\n".join(lines) + "\n"


def zenodo_db(path: Path, rows: list[tuple[int, int, int, int, int, int]]) -> Path:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE downloads (book_id INTEGER, year INTEGER, month INTEGER, day INTEGER, thischapterdownloads INTEGER, zenodoID INTEGER)")
    conn.executemany("INSERT INTO downloads VALUES (?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()
    return path


# --- the readers --------------------------------------------------------------------------------------------------------------------


def test_omp_report_gives_every_line_with_title_and_count_including_the_last_one(tmp_path):
    path = tmp_path / "statistics-202601.csv"
    path.write_text(omp_report([("A grammar of Pite Saami", 93), ("Production, perception, and comprehension of subphonemic detail", 7), (" The Alor-Pantar languages", 1524)]), encoding="utf-8")
    figures = sources.read_omp(path)
    assert [(f.month, f.title, f.downloads) for f in figures] == [
        ("2026_01", "A grammar of Pite Saami", 93),
        ("2026_01", "Production, perception, and comprehension of subphonemic detail", 7),  # a comma inside the title
        ("2026_01", " The Alor-Pantar languages", 1524),
    ]  # the last line is a book (the old script dropped it)


def test_omp_report_of_an_earlier_month_is_not_used_and_other_files_are_refused(tmp_path):
    old = tmp_path / "statistics-202311.csv"
    old.write_text(omp_report([("A", 1)]), encoding="utf-8")
    assert sources.read_omp(old) == []  # until 2023_11 the history table has it
    december = tmp_path / "statistics-202312.csv"
    december.write_text(omp_report([("A", 1)]), encoding="utf-8")
    assert len(sources.read_omp(december)) == 1  # 2023_12 is the first month of the newer sources (the old test dropped it by mistake)
    wrong = tmp_path / "statistics-202401.csv"
    wrong.write_text("just,some,table\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not an OMP usage report"):
        sources.read_omp(wrong)
    with pytest.raises(ValueError, match="not a name like"):
        sources.read_omp(tmp_path / "usage.csv")


def test_counter_export_gives_a_figure_per_title_and_month_from_2023_12_on(tmp_path):
    path = tmp_path / "OAPEN_2024.csv"
    path.write_text(counter_csv([("Analyzing meaning", {"2023-11": 5, "2023-12": 6, "2024-01": 0, "2024-02": 7})]), encoding="utf-8")
    assert [(f.month, f.downloads) for f in sources.read_counter(path)] == [("2023_12", 6), ("2024_01", 0), ("2024_02", 7)]


def test_awstats_history_has_a_column_per_book_and_skips_the_header_and_zeros(tmp_path):
    path = tmp_path / "langscidownloads_2023.csv"
    path.write_text(awstats_csv({"2020_01": {1: 10, 3: 5}, "2020_02": {2: 7}}), encoding="utf-8")
    assert [(f.month, f.book, f.downloads) for f in sources.read_awstats(path)] == [("2020_01", 1, 10), ("2020_01", 3, 5), ("2020_02", 2, 7)]


def test_source_of_names_the_history_file_but_not_the_older_tables():
    assert sources.source_of("statistics-202601.csv") == "omp"
    assert sources.source_of("OAPEN_2024.csv") == sources.source_of("monthly_requests_per_title.csv") == "counter"
    assert sources.source_of("langscidownloads_2023.csv") == "awstats"
    assert sources.source_of("langscidownloads_awstats.csv") is None and sources.source_of("langscidownloads.csv") is None  # older tables, own output
    assert sources.source_of("langscidownloads_2026.csv", history="langscidownloads_2026.csv") == "awstats"


# --- the state file ---------------------------------------------------------------------------------------------------------------


def test_a_file_is_read_once_a_changed_file_again_and_a_vanished_file_keeps_its_figures(tmp_path):
    directory = tmp_path / "in"
    directory.mkdir()
    january = directory / "statistics-202601.csv"
    january.write_text(omp_report([(TITLE_292, 10)]), encoding="utf-8")
    store = Store(tmp_path / "state.db")
    assert store.update(directory).read == ["statistics-202601.csv"]
    outcome = store.update(directory)
    assert outcome.read == [] and outcome.unchanged == ["statistics-202601.csv"]  # nothing is read twice
    january.write_text(omp_report([(TITLE_292, 12)]), encoding="utf-8")  # a corrected report
    assert store.update(directory).read == ["statistics-202601.csv"]
    assert [(name, [f.downloads for f in figures]) for name, _, figures in store.figures()] == [("statistics-202601.csv", [12])]  # replaced, not added
    january.unlink()  # the report is archived
    outcome = store.update(directory)
    assert outcome.kept == ["statistics-202601.csv"] and sum(len(f) for _, _, f in store.figures()) == 1  # the figures stay
    assert store.update(directory, rebuild=True).kept == []  # --rebuild forgets what cannot be read again


def test_an_unreadable_file_is_reported_and_does_not_stop_the_others(tmp_path):
    (tmp_path / "statistics-202602.csv").write_text("not a report\n", encoding="utf-8")
    (tmp_path / "statistics-202603.csv").write_text(omp_report([(TITLE_292, 3)]), encoding="utf-8")
    outcome = Store(tmp_path / "s.db").update(tmp_path)
    assert outcome.read == ["statistics-202603.csv"] and list(outcome.unreadable) == ["statistics-202602.csv"]


def test_titles_are_matched_when_adding_up_so_a_new_alias_needs_no_new_reading(tmp_path, monkeypatch):
    (tmp_path / "statistics-202601.csv").write_text(omp_report([(TITLE_292, 3), ("A brand new title", 8)]), encoding="utf-8")
    store = Store(tmp_path / "s.db")
    store.update(tmp_path)
    assert aggregate.aggregate(store).unmatched == {"A brand new title": 8}
    from langsci.catalog import titlemapping

    monkeypatch.setitem(titlemapping.reversematcher, "A brand new title", 292)  # what a row in title_aliases.csv does
    result = aggregate.aggregate(store)
    assert result.unmatched == {} and result.stats[292]["2026_01"]["total"] == 11


# --- adding up ---------------------------------------------------------------------------------------------------------------------


def make_store(tmp_path, files: dict[str, str]) -> Store:
    directory = tmp_path / "in"
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (directory / name).write_text(text, encoding="utf-8")
    store = Store(tmp_path / "state.db")
    store.update(directory)
    return store


def test_sources_are_added_per_book_and_month_omp_adds_titles_counter_overwrites(tmp_path):
    store = make_store(
        tmp_path,
        {
            "langscidownloads_2023.csv": awstats_csv({"2023_11": {292: 40}}, highest=300),
            "statistics-202401.csv": omp_report([(TITLE_292, 10), (" " + TITLE_292, 5)]),  # two lines, one book: added
            "OAPEN_2024.csv": counter_csv([(TITLE_292, {"2024-01": 7}), (TITLE_292, {"2024-01": 9})]),  # a later row for the same month replaces
        },
    )
    result = aggregate.aggregate(store)
    assert result.stats[292]["2023_11"] == {"awstats": 40, "total": 40}
    assert result.stats[292]["2024_01"] == {"omp": 15, "counter": 9, "total": 24}


def zenodo_rows(book: int, cumulative: dict[tuple[int, int], int], day: int = 28):
    return [(book, y, m, day, n, -1) for (y, m), n in cumulative.items()] + [(book, y, m, day, 1, 999) for (y, m) in cumulative]  # chapter rows too


def test_zenodo_months_are_differences_of_the_cumulative_numbers_on_day_28(tmp_path):
    rows = zenodo_rows(292, {(2024, 1): 1050, (2024, 2): 1100, (2024, 3): 1180}) + [(292, 2024, 2, 15, 77777, -1)]  # a row of another day is ignored
    store = make_store(tmp_path, {})
    result = aggregate.aggregate(store, zenodo_db(tmp_path / "d.db", rows))
    assert result.stats[292]["2024_02"]["zenodo"] == 50 and result.stats[292]["2024_03"]["zenodo"] == 80
    assert result.stats[292]["2024_01"]["zenodo"] == 1050  # no history of the book otherwise: nothing to spread it over


def test_rule_2_the_history_in_2024_01_is_spread_over_the_months_the_book_existed(tmp_path):
    store = make_store(tmp_path, {"langscidownloads_2023.csv": awstats_csv({"2020_01": {292: 4}, "2023_11": {292: 50}}, highest=300)})
    rows = zenodo_rows(292, {(2024, 1): 1050, (2024, 2): 1100})
    result = aggregate.aggregate(store, zenodo_db(tmp_path / "d.db", rows))
    # published 2020_01: (2024-2020)*12 - 1 = 47 months, from 2024_01 back; surplus 1050 - 50 = 1000; share int(1000/47) = 21
    spread = [m for m, f in result.stats[292].items() if f.get("zenodo") == 21]
    assert len(spread) == 47 and "2024_01" in spread and "2023_12" in spread and "2020_03" in spread and "2020_02" not in spread  # as the old script counted
    assert result.stats[292]["2024_02"]["zenodo"] == 50  # the later months are the real differences
    assert result.stats[292]["2020_01"] == {"awstats": 4, "total": 4}


def test_rule_2_does_not_apply_below_the_surplus_or_without_downloads_in_2023_11(tmp_path):
    store = make_store(tmp_path / "a", {"langscidownloads_2023.csv": awstats_csv({"2020_01": {292: 4}, "2023_11": {292: 50, 291: 50}}, highest=300)})
    rows = zenodo_rows(292, {(2024, 1): 140}) + zenodo_rows(291, {(2024, 1): 100})  # surplus 90 and 50: not above 100
    result = aggregate.aggregate(store, zenodo_db(tmp_path / "a.db", rows))
    assert result.stats[292]["2024_01"]["zenodo"] == 140 and result.stats[291]["2024_01"]["zenodo"] == 100
    store = make_store(tmp_path / "b", {"langscidownloads_2023.csv": awstats_csv({"2020_01": {292: 4}}, highest=300)})
    again = aggregate.aggregate(store, zenodo_db(tmp_path / "b.db", zenodo_rows(292, {(2024, 1): 5000})))
    assert again.stats[292]["2024_01"]["zenodo"] == 5000  # no figure for 2023_11 at all: kept as it is


def test_rule_1_a_cumulative_number_that_goes_down_is_replaced_by_half_the_previous_figure(tmp_path):
    store = make_store(tmp_path, {})
    rows = zenodo_rows(292, {(2024, 1): 100, (2024, 2): 90, (2024, 3): 260})
    result = aggregate.aggregate(store, zenodo_db(tmp_path / "d.db", rows))
    # 2024_01: 100. 2024_02: 90 < 100 -> half of 100 = 50, and the cumulative number goes on as 100 + 100 = 200. 2024_03: 260 - 200 = 60
    assert [result.stats[292][m]["zenodo"] for m in ("2024_01", "2024_02", "2024_03")] == [100, 50, 60]


def test_editions_are_always_spread_but_never_over_months_before_the_book_existed(tmp_path):
    older = make_store(tmp_path / "older", {"langscidownloads_2023.csv": awstats_csv({"2022_06": {101: 5}}, highest=101)})
    result = aggregate.aggregate(older, zenodo_db(tmp_path / "d.db", zenodo_rows(101, {(2024, 1): 500})))
    # 101 is a later edition (of 46): awstats of 2023_11 counts as 1, surplus 499; first month 2022_06: (2024-2022)*12 - 6 = 18 months from 2024_01
    # back to 2022_08, int(499/18) = 27 each; the month 2022_06 keeps its 5. The totals are then counted for 46.
    totals = {month: figures["total"] for month, figures in result.stats[46].items()}
    assert [m for m, t in totals.items() if t == 27].__len__() == 18 and totals["2024_01"] == 27 and totals["2022_08"] == 27 and totals["2022_06"] == 5
    fresh = make_store(tmp_path / "fresh", {})
    result = aggregate.aggregate(fresh, zenodo_db(tmp_path / "d2.db", zenodo_rows(101, {(2024, 1): 500})))
    assert {m: f["total"] for m, f in result.stats[46].items()} == {"2024_01": 500}  # no other figures: nothing to spread over (the old script spread over the wrong months)


def test_a_book_with_the_doi_of_another_book_does_not_count_the_history_of_the_record_again(tmp_path):
    """HPSG² (478) has the DOI of HPSG (259): in its first non-zero month the database holds the whole history of the record, which 259 has counted"""
    store = make_store(tmp_path, {})
    rows = zenodo_rows(478, {(2024, 2): 0, (2024, 3): 18121, (2024, 4): 18645, (2024, 5): 18943}) + zenodo_rows(292, {(2024, 3): 18121, (2024, 4): 18645})
    result = aggregate.aggregate(store, zenodo_db(tmp_path / "d.db", rows))
    assert [result.stats[478][m]["zenodo"] for m in ("2024_02", "2024_03", "2024_04", "2024_05")] == [0, 0, 524, 298]  # the first figure is the baseline
    assert result.stats[292]["2024_03"]["zenodo"] == 18121  # any other book keeps its first figure
    assert any("book 478 (18,121 in 2024_03)" in note and "not counted" in note for note in result.notes)
    assert aggregate.without_baseline({"2024_01": 0, "2024_02": 7, "2024_03": 10}) == ({"2024_01": 0, "2024_02": 0, "2024_03": 3}, "2024_02", 7)
    assert aggregate.without_baseline({"2024_01": 0}) == ({"2024_01": 0}, "", 0)  # no figure yet: nothing to subtract


def test_a_missing_zenodo_database_and_months_without_day_28_are_reported(tmp_path):
    store = make_store(tmp_path, {})
    assert "no Zenodo database" in aggregate.aggregate(store, tmp_path / "absent.db").notes[0]
    rows = zenodo_rows(292, {(2024, 1): 10, (2024, 3): 30}) + [(292, 2024, 2, 30, 20, -1)]  # February only has day 30
    result = aggregate.aggregate(store, zenodo_db(tmp_path / "d.db", rows))
    assert "no figures for day 28 in 2024_02" in result.notes[0]
    assert result.stats[292]["2024_03"]["zenodo"] == 20  # the difference covers the month without figures


def test_later_editions_are_counted_for_the_first_edition(tmp_path):
    store = make_store(
        tmp_path,
        {
            "langscidownloads_2023.csv": awstats_csv({"2022_01": {46: 10}}, highest=101),
            "statistics-202401.csv": omp_report([(TITLE_46, 5), (TITLE_101, 7)]),
            "statistics-202402.csv": omp_report([(TITLE_101, 2)]),
        },
    )
    result = aggregate.aggregate(store)
    assert result.merged[101] == 46 and 101 not in result.stats
    assert {m: f["total"] for m, f in result.stats[46].items()} == {"2022_01": 10, "2024_01": 12, "2024_02": 2}


def test_describe_shows_the_sources_by_month_for_looking_at_suspicious_figures(tmp_path):
    store = make_store(tmp_path, {"statistics-202401.csv": omp_report([(TITLE_292, 10)]), "OAPEN_2024.csv": counter_csv([(TITLE_292, {"2024-01": 3})])})
    result = aggregate.aggregate(store)
    text = aggregate.describe(result, 292)
    assert "2024_01" in text and text.splitlines()[0].split()[2:] == ["awstats", "omp", "zenodo", "counter", "total"] and text.splitlines()[1].split()[-5:] == ["0", "10", "0", "3", "13"]
    assert "no figures" in aggregate.describe(result, 5) and "counted for edition 46" in aggregate.describe(
        aggregate.Result({}, {101: 46}), 101
    )


# --- the tables -------------------------------------------------------------------------------------------------------------------


def test_months_before_counts_calendar_months_across_a_year_boundary():
    assert report.months_before("2026_02", 4) == ["2025_11", "2025_12", "2026_01", "2026_02"]
    assert len(report.months_before("2026_10", 12)) == 12 and report.months_before("2026_10", 12)[0] == "2025_11"


def make_result() -> aggregate.Result:
    stats = {
        292: {"2025_12": {"total": 40}, "2026_01": {"total": 100}, "2026_02": {"total": 30}},
        46: {"2020_01": {"total": 1000}, "2026_02": {"total": 80}},
        5: {"2026_02": {"total": 0}},
    }
    return aggregate.Result(stats)


def test_rankings_name_the_best_books_of_the_month_the_year_and_all_time():
    text = report.rankings(make_result(), "2026_02")
    sections = text.split("------------------------------\n")
    assert "1. " + report.title_of(46) + ": 80 downloads" in sections[1] and "2. " + report.title_of(292) + ": 30 downloads" in sections[1]
    assert "1. " + report.title_of(292) + ": 170 downloads" in sections[3]  # 12 months until 2026_02: 40 + 100 + 30; book 46's 2020 is not in it
    assert "1. " + report.title_of(46) + ": 1,080 downloads" in sections[5]
    assert text.endswith("Total downloads over all books and all months: 1,250")
    assert "book 5" not in text  # a book without downloads is not listed


def test_the_csv_has_a_column_per_book_and_can_be_read_back_as_a_history(tmp_path):
    path = tmp_path / "langscidownloads.csv"
    assert report.write_csv(make_result(), path) == 4
    lines = path.read_text().splitlines()
    assert lines[0] == ",".join([""] + [str(book) for book in range(1, 293)])  # a column for every book up to the highest ID
    assert [line.split(",")[0] for line in lines[1:]] == ["2020_01", "2025_12", "2026_01", "2026_02"]
    assert {f.book: f.downloads for f in sources.read_awstats(path) if f.month == "2026_01"} == {292: 100}


# --- the plots ---------------------------------------------------------------------------------------------------------------------


def test_plots_are_written_for_books_with_enough_downloads_and_copied_to_later_editions(tmp_path):
    pytest.importorskip("matplotlib")
    from langsci.downloads import plots

    stats = {
        292: {f"2025_{m:02}": {"total": 30 + m} for m in range(1, 13)},
        46: {"2025_01": {"total": 100}, "2025_02": {"total": 50}},
        5: {"2025_01": {"total": 3}},  # fewer than 20 downloads: no plot
    }
    result = aggregate.Result(stats, merged={101: 46})
    written = plots.plot_books(result, tmp_path / "out") + plots.plot_cumulative(result, tmp_path / "out")
    names = sorted(p.name for p in written)
    assert names == ["101.png", "101.svg", "292.png", "292.svg", "46.png", "46.svg", "cumulativeall0.png", "cumulativeall0.svg"]
    assert (tmp_path / "out" / "46.png").read_bytes() == (tmp_path / "out" / "101.png").read_bytes()
    assert (tmp_path / "out" / "292.png").read_bytes()[:4] == b"\x89PNG"
    assert plots.plot_cumulative(aggregate.Result({5: {"2025_01": {"total": 3}}}), tmp_path / "none") == []


# --- the command --------------------------------------------------------------------------------------------------------------------


def run(argv, capsys):
    code = cli.main(argv)
    return code, capsys.readouterr()


def test_the_command_reads_each_report_once_and_writes_the_csv_and_the_rankings(tmp_path, capsys):
    directory = tmp_path / "in"
    directory.mkdir()
    (directory / "statistics-202401.csv").write_text(omp_report([(TITLE_292, 10), ("Unknown title", 4)]), encoding="utf-8")
    (directory / "statistics-202402.csv").write_text("broken\n", encoding="utf-8")
    out = tmp_path / "out"
    args = ["--dir", str(directory), "--out", str(out), "--no-plots"]
    code, first = run(args, capsys)
    assert code == 1 and "CANNOT READ statistics-202402.csv" in first.err  # the exit status says that a report was not read
    assert "1 read" in first.out and "'Unknown title': 4 downloads" in first.out and (out / "langscidownloads.csv").is_file()
    assert f"1. {report.title_of(292)}: 10 downloads" in first.out
    assert (directory / "downloadstats_state.db").is_file()
    (directory / "statistics-202402.csv").unlink()
    code, second = run(args, capsys)
    assert code == 0 and "0 read, 1 unchanged" in second.out  # the second run reads nothing


def test_the_command_shows_the_figures_of_books_and_checks_its_arguments(tmp_path, capsys):
    directory = tmp_path / "in"
    directory.mkdir()
    (directory / "statistics-202401.csv").write_text(omp_report([(TITLE_292, 10)]), encoding="utf-8")
    code, shown = run(["--dir", str(directory), "--show", "292", "5"], capsys)
    assert code == 0 and "2024_01" in shown.out and "5: no figures" in shown.out and not (tmp_path / "out").exists()  # nothing is written
    with pytest.raises(SystemExit):
        cli.main(["--dir", str(directory), "--month", "March"])
    empty = tmp_path / "empty"
    empty.mkdir()
    code, nothing = run(["--dir", str(empty)], capsys)
    assert code == 1 and "No figures at all" in nothing.err
