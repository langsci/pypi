"""Download statistics of the LangSci books: read the reports, add them up, plot them. See `langsci.downloads.cli` (or --help) and new/docs/downloadstats.md."""

import sys

from langsci.downloads.cli import main

if __name__ == "__main__":
    sys.exit(main())
