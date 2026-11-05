"""Scopus: one ONIX 3.0 file per book (the same message as for ProQuest, addressed to Scopus)."""

from datetime import date
from pathlib import Path

from langsci.catalog.export.onix import build_onix30, write_onix_files
from langsci.catalog.record import BookRecord

ADDRESSEE = "Scopus"


def write_scopus(records, directory: str | Path, sent: date | None = None) -> list[BookRecord]:
    """Write `<digital ISBN>.xml` per book into `directory`; returns the books written"""
    return write_onix_files(records, directory, lambda record: build_onix30(record, ADDRESSEE, sent))
