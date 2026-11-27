# Download statistics (`downloadstats`)

Adds up the download figures of the LangSci books from the different sources, per book and month, and writes plots and tables. Ported from the old
`downloadstats.py`; meant to run **once a month on one local computer**. (`zenodostats`, which fills the Zenodo database, is *not* part of this
package: it runs on the server and depends on the HTML of langsci-press.org, see finding F59.)

```sh
pip install -e "new/[stats]"                  # matplotlib
python new/scripts/statstools/downloadstats.py --dir DIR --out OUT      # or the binary `downloadstats`
```

## Input (all in `--dir`, default the current directory)

| Source | File | Format |
|---|---|---|
| history up to 2023_11 (`awstats`) | `langscidownloads_2023.csv` (`--history NAME`) | first cell the month `YYYY_MM`, then one column per book ID; the header line has the IDs. The older `langscidownloads_awstats.csv` and `_historic.csv` (up to 2021) are **not** read |
| OMP (`omp`) | `statistics-YYYYMM.csv` | the report "Default usage statistics" of the month (UTF-8 with BOM, header of five lines, then `,Monograph,Count` and the lines `,"title",count`) |
| OAPEN (`counter`) | `OAPEN_*.csv`, `monthly_requests_per_title.csv` | COUNTER export: a row per title, columns `monthTotals.YYYY-MM` |
| Zenodo (`zenodo`) | `downloads.db` (`--zenodo-db`) | SQLite table `downloads(book_id, year, month, day, thischapterdownloads, zenodoID)`, cumulative numbers per day; `zenodoID = -1` is the total of the book |

OMP and OAPEN figures from before 2023_12 are ignored (the history table has them). A title that is not in the title data is **not counted** and listed
at the end of the run: add it to `new/src/langsci/catalog/data/title_aliases.csv` (`title,id`); no report has to be read again.

## What it does (rules of the old script, now written down; `langsci/downloads/aggregate.py`)

1. The sources are added per book and month. OMP: several lines of one book are added. OAPEN: a later row or file replaces an earlier one for the same book and month.
2. **Zenodo** has cumulative numbers; the monthly figure is the difference between day 28 of two months (day 28 is the last day that every month has).
   - A book that has the **same DOI as another book** (`new/src/langsci/downloads/data/zenodo_shared_records.csv`: HPSG² 478 = HPSG 259) starts with the whole history
     of the record in its first non-zero figure; that first figure is **subtracted** (it was counted for the other book). Checked on the data: 478 had 18,121 in 2024_11, exactly the figure of 259 in that month.
   - Rule 1: a cumulative number that goes down is replaced: the month gets half of the previous figure ("avoid overshooting").
   - Rule 2: the database begins in 2024_01 with the whole history of each book in that month. If this is more than 100 above the awstats figure of 2023_11, the surplus is spread
     in equal shares over the months from the book's first month until 2024_01. Books with several editions are always spread.
3. `total` = history + OMP + Zenodo + OAPEN.
4. Later editions (`superseded_by` in `new/src/langsci/catalog/data/books.csv`) are added to the first edition. The history table `langscidownloads_2023.csv` already has the editions merged.

## Output (in `--out`)

`<book>.svg|png` (cumulative downloads of every book with at least 20 downloads; later editions get the plot of their first edition), `cumulativeall<N>.svg|png` (the last 13 months of the books
with most downloads, 45 books per plot), `langscidownloads.csv` (all months, a column per book: the format of the history table; rename it `langscidownloads_<year>.csv` to use it as the next history),
and on the screen the books with most downloads in `--month` (default: the latest month with figures), in the last 12 months and overall.

## Persistence

What was read from the report files is kept in `downloadstats_state.db` (`--state`): a file is read **once** (identified by name and SHA-256), a changed file is read again, and a file
that has been moved away **keeps its figures**, so old reports can be archived. The figures are stored with their *titles*, so the title data of the day is used every time. The second run of the
sample data took 0.2 s instead of a few seconds; the plots are the slow part (about 70 s for 740 files). `--rebuild` forgets the state.

## Looking at suspicious figures

`downloadstats --dir DIR --show 235 478` prints the figures of these books by month and source (this is what the debugging list `suspicious_IDs` of the old script was for) and writes nothing.

## Differences from the old script (finding F60)

- A report is read once; the state file is new. The directory, the history file and all names are options, not constants in the code.
- OMP: the last line of the report is a book, not a trailer: the old `[6:-1]` dropped one book every month. Titles are read with the `csv` module (commas in titles).
- The cut-off for the newer sources: the old test `int(month[5:6]) < 12` looked at one digit of the month and so dropped 2023_12 from OMP and OAPEN 2023 too; now they start with 2023_12.
- Titles that are not in the title data were counted under book `-1` (and could crash the ranking); now they are listed and not counted.
- Zenodo: the totals (`zenodoID = -1`) are selected explicitly (the old script took whichever row came last); a missing day 28 is reported; rule 2 is not applied to books younger than 2024 (it spread over months before they existed).
- The month of the rankings was the current calendar month (for which nothing exists yet); now the latest month with figures. The "last 12 months" are calendar months, not the last 12 months in which the book has a figure.
- Plots: the colour and marker of a book no longer change from run to run (the old script used the randomised `hash()`); the plots of all books use the months of all books, not of book 16;
  a later edition gets a copy of the first edition's plot only if that exists; books are not drawn twice.
- Not changed, on purpose: OAPEN rows with the same book and month **replace** each other, they do not add up (confirmed by the maintainer); the figure taken from the Zenodo page
  is the *unique downloads of all versions*.

`titlemapping.py` of the old directory was an input file: its data are now `titles.csv` and `title_aliases.csv` (`langsci/catalog/data/`; the tiers are dropped); the editions come from `superseded_by` in `books.csv`
(`books.edition_chains()`; 109 -> 513 and 295 -> 549 are the two links that the old list did not have in common with `books.csv`, both are new editions, confirmed by the maintainer).
`langsci.catalog.titlemapping` loads them and gives the same `ID_to_title`, `reversematcher`, `secondeditions` and `title_to_ID` as before (checked equal to the old file, plus the two new editions; `ID_to_title` now has the prefixes "Superseded: " and "Forthcoming: " removed).
