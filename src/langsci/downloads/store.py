"""What has been read from the report files is kept in a SQLite file ("the state"), so that every file is read once.

A file is identified by its name and the SHA-256 of its content: a file that has been read and has not changed is skipped; a changed
file replaces what was kept of it; a file that has disappeared from the directory **keeps** its figures (so old reports can be archived).
The figures are kept as they stand in the reports, with the **title** (not the book ID): titles are matched with the title data
(`langsci.catalog.titlemapping`) every time the figures are added up, so a new alias in `title_aliases.csv` takes effect at once, also
for reports that are no longer there.

    state = Store("downloadstats_state.db")
    outcome = state.update(Path("."))          # reads the new and the changed files
    for name, reported in state.figures():     # per file, in name order
        ...
"""

import hashlib
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from langsci.downloads.sources import DEFAULT_HISTORY, READERS, SOURCE_FILES, Reported, source_of

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (name TEXT PRIMARY KEY, source TEXT NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS figures (
    name TEXT NOT NULL REFERENCES files(name), month TEXT NOT NULL, title TEXT, book INTEGER, downloads INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS figures_name ON figures (name);
"""


@dataclass
class Outcome:
    read: list[str] = field(default_factory=list)  # new or changed files that were read
    unchanged: list[str] = field(default_factory=list)  # read before, not changed: skipped
    kept: list[str] = field(default_factory=list)  # no longer in the directory: their figures are kept
    unreadable: dict[str, str] = field(default_factory=dict)  # file -> why it could not be read (nothing of it is kept)


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def input_files(self, directory: Path, history: str = DEFAULT_HISTORY) -> list[Path]:
        """The report files in a directory, by name: the history file, `statistics-*.csv`, the OAPEN exports"""
        found = {p for patterns in SOURCE_FILES.values() for pattern in ((patterns,) if isinstance(patterns, str) else patterns) for p in Path(directory).glob(pattern)}
        if (Path(directory) / history).is_file():
            found.add(Path(directory) / history)
        return sorted(found, key=lambda p: p.name)

    def update(self, directory: Path, rebuild: bool = False, history: str = DEFAULT_HISTORY) -> Outcome:
        """Read the new and the changed report files of `directory`; `rebuild` forgets everything first and reads all again"""
        outcome = Outcome()
        if rebuild:
            self.conn.executescript("DELETE FROM figures; DELETE FROM files;")
        known = dict(self.conn.execute("SELECT name, sha256 FROM files"))
        present = self.input_files(directory, history)
        for path in present:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if known.get(path.name) == digest:
                outcome.unchanged.append(path.name)
                continue
            source = source_of(path.name, history)
            try:
                reported = READERS[source](path)
            except (ValueError, KeyError, OSError, UnicodeDecodeError) as error:
                outcome.unreadable[path.name] = str(error)
                continue
            with self.conn:  # one transaction per file: a file is either kept completely or not at all
                self.conn.execute("DELETE FROM figures WHERE name = ?", (path.name,))
                self.conn.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?)", (path.name, source, digest))
                self.conn.executemany(
                    "INSERT INTO figures VALUES (?, ?, ?, ?, ?)", [(path.name, r.month, r.title, r.book, r.downloads) for r in reported]
                )
            outcome.read.append(path.name)
        names = {p.name for p in present}
        outcome.kept = sorted(set(known) - names)
        return outcome

    def figures(self) -> Iterator[tuple[str, str, list[Reported]]]:
        """(file name, source, figures in the order of the file) for every file kept, in the order of the names"""
        for name, source in self.conn.execute("SELECT name, source FROM files ORDER BY name").fetchall():
            rows = self.conn.execute("SELECT month, downloads, title, book FROM figures WHERE name = ? ORDER BY rowid", (name,)).fetchall()
            yield name, source, [Reported(month, downloads, title, book) for month, downloads, title, book in rows]
