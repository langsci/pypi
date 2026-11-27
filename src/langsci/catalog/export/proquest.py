"""ProQuest: one ONIX file per book, ONIX 3.0 (default) or ONIX 2.1.

The earlier generator wrote ONIX 3.0 with hand-made templates; its "ONIX 2.1" variant was in fact the 3.0 structure
under the 2.1 namespace and is replaced by a real 2.1 message.
"""

import dataclasses
from datetime import date
from pathlib import Path

from langsci.catalog.export.common import PUBLISHER_ISBN_PREFIX
from langsci.catalog.export.onix import write_onix
from langsci.catalog.export.onixparts import THEMA, Profile
from langsci.catalog.record import BookRecord

PROQUEST_30 = Profile(addressee="ProQuest", sender_id=("05", PUBLISHER_ISBN_PREFIX), record_source=True)
PROQUEST_21 = dataclasses.replace(PROQUEST_30, release="2.1", subjects=(*PROQUEST_30.subjects, THEMA))
PROFILES = {"3.0": PROQUEST_30, "2.1": PROQUEST_21}


def write_proquest(records, directory: str | Path, version: str = "3.0", sent: date | None = None) -> list[BookRecord]:
    """Write `<digital ISBN>.xml` per book into `directory`; returns the books written"""
    return write_onix(records, directory, PROFILES[version], sent)
