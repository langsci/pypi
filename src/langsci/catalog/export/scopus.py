"""Scopus: one ONIX 3.0 file per book (the same message as for ProQuest, addressed to Scopus)."""

from datetime import date
from pathlib import Path

from langsci.catalog.export.common import PUBLISHER_ISBN_PREFIX
from langsci.catalog.export.onix import write_onix
from langsci.catalog.export.onixparts import Profile
from langsci.catalog.record import BookRecord

SCOPUS = Profile(addressee="Scopus", sender_id=("05", PUBLISHER_ISBN_PREFIX), record_source=True)


def write_scopus(records, directory: str | Path, sent: date | None = None) -> list[BookRecord]:
    """Write `<digital ISBN>.xml` per book into `directory`; returns the books written"""
    return write_onix(records, directory, SCOPUS, sent)
