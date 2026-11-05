"""ProQuest: one ONIX file per book, ONIX 3.0 (default) or ONIX 2.1.

The earlier generator wrote ONIX 3.0 with hand-made templates; its "ONIX 2.1" variant was in fact the 3.0 structure
under the 2.1 namespace and is replaced by a real 2.1 message.
"""

from datetime import date
from pathlib import Path

from langsci.catalog.export.onix import build_onix21, build_onix30, write_onix_files
from langsci.catalog.record import BookRecord

ADDRESSEE = "ProQuest"
BUILDERS = {"3.0": build_onix30, "2.1": build_onix21}


def write_proquest(records, directory: str | Path, version: str = "3.0", sent: date | None = None) -> list[BookRecord]:
    """Write `<digital ISBN>.xml` per book into `directory`; returns the books written"""
    build = BUILDERS[version]
    return write_onix_files(records, directory, lambda record: build(record, ADDRESSEE, sent))
