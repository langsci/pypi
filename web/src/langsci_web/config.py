"""Settings of the web application.

The defaults below can be overridden by a Python file (`app.config.from_pyfile`): its path is given in the environment variable
`LANGSCI_WEB_CONFIG`, or passed to `create_app(config_file=...)`. The installer writes the file (template: `deploy/cfg.in`); see web/docs/install.md.
"""

import sys
from importlib.resources import files
from pathlib import Path

ENV_CONFIG_FILE = "LANGSCI_WEB_CONFIG"

DEFAULTS = {
    # --- where things are -------------------------------------------------------------------------------------------
    # Jobs (uploads, results, zips) live below this directory; it must be writable by the user of the web server and
    # must NOT be inside the document root.
    "DATA_DIR": "/var/lib/langsci-web",
    # The LangSci LaTeX skeleton (langscibook.cls, ...) that ziptex copies into the zip for Overleaf. Default: the one in the package
    # (`langsci/conversion/skeleton`, without the fonts: it uses the standard fonts of the TeX installation). "" switches the zip off.
    "SKELETON_DIR": str(files("langsci.conversion").joinpath("skeleton")),
    # Scheme and host under which the site is reached from outside, e.g. "https://tools.example.org" (no path: the application
    # adds its own); used for the Overleaf link, because Overleaf fetches the zip. Empty: taken from the request.
    "PUBLIC_BASE_URL": "",
    # The pages of /eaf2cldf and /flex2cldf: "langsci" (a form for each kind of file) or "otc" (the page of the Open Text Collections
    # site, with its header, menu and footer: one form at both addresses, the converter is picked by the suffix of the file). The
    # addresses are the same in every deployment; the mount point (/doc2tex, /otcapp) and this setting are what differs.
    "EXAMPLES_LAYOUT": "langsci",
    # The "otc" pages link to the stylesheet, the images and the menu of that site with addresses that start with "/". If the
    # application is not served from the same host, put the scheme and host of the site here (no trailing slash), e.g.
    # "http://otc.example.org". Empty: the same host.
    "OTC_SITE_URL": "",
    # The Python that starts the workers. Under mod_wsgi `sys.executable` is the Apache binary, so the interpreter of the
    # virtual environment is looked for first.
    "WORKER_PYTHON": None,
    # --- limits ------------------------------------------------------------------------------------------------------
    "MAX_CONTENT_LENGTH": 25 * 1024 * 1024,  # bytes per request (an odt file)
    "MAX_TEXT_BYTES": 8 * 1024 * 1024,  # bytes per pasted text or uploaded tex/bib file (a long bibliography is several MB)
    "MAX_ODT_UNCOMPRESSED_BYTES": 400 * 1024 * 1024,  # sum over the entries of the odt (zip bomb guard)
    "MAX_ODT_ENTRIES": 5000,
    "MAX_ODT_RATIO": 200,  # uncompressed / compressed, per entry
    "MAX_REPO_BYTES": 2 * 1024**3,  # the files of a checked-out repository that the checker reads (tex, bib, png, jpg), without .git
    "MAX_JOBS": 2,  # jobs running at the same time
    "SLOT_WAIT_SECONDS": 15,  # a request waits this long for a free slot before it gets "busy, try again" (503)
    "JOB_TTL_SECONDS": 24 * 3600,  # jobs (results, zips) older than this are deleted
    # Repositories that were checked stay on the server, so that a repeated check only fetches what changed. Unused ones are deleted
    # after this time (six months). Overleaf projects may be private manuscripts: keep it short if that matters.
    "REPO_TTL_SECONDS": 183 * 24 * 3600,
    # All checked repositories together may not exceed this (anybody on the internet can ask for any langsci/<number>): when a new one
    # is fetched, the least recently used are deleted first.
    "REPO_CACHE_MAX_BYTES": 20 * 1024**3,  # a cache is about twice its files (git keeps the blobs as well)
    "TIMEOUTS": {"doc2tex": 180, "eaf2cldf": 120, "flex2cldf": 120, "sanity": 120, "txt2bib": 60, "normalizebib": 60, "repo": 900},  # seconds, wall clock (doc2tex: authors do not wait longer; a file that needs more is converted by the support)
    # The examples of eaf2cldf and flex2cldf are also compiled to a PDF on the server: this LaTeX (xelatex, one run: no cross references,
    # no bibliography; shell escape off; a name on the PATH or a full path; "" means no PDF), at most LATEX_TIMEOUT seconds (inside the
    # timeout of the task).
    # A server without LaTeX gives no PDF and no message; the Overleaf project is made in any case.
    "LATEX_COMMAND": "xelatex",
    "LATEX_TIMEOUT": 60,
    "CPU_SECONDS": 600,  # RLIMIT_CPU of a worker (the Java converter counts)
    # The memory that one doc2tex job may use for LibreOffice (all its processes) and for pandoc (its heap), in MB. A converter above the
    # limit is stopped and the user gets a message; some documents make LibreOffice grow without end. MAX_JOBS jobs run at once, so the
    # server needs about MAX_JOBS * (SOFFICE_MAX_MB + a few hundred MB). The Java heap of w2l is limited by Java itself.
    "SOFFICE_MAX_MB": 1500,
    "PANDOC_MAX_MB": 2000,
    "MAX_FILE_BYTES": 4 * 1024**3,  # RLIMIT_FSIZE of a worker (git writes the downloaded files of a repository as one pack)
    # --- isolation ---------------------------------------------------------------------------------------------------
    # Command words put in front of the worker command (a sandbox: bwrap, systemd-run, firejail ...). The first is for
    # tasks that need no network (conversion, checks), the second for tasks that clone repositories.
    "WORKER_PREFIX": [],
    "WORKER_PREFIX_NET": [],
    # --- what is offered ---------------------------------------------------------------------------------------------
    # accepted for doc2tex: ".odt" and ".docx" (".doc", the binary format of old Word, is possible if LibreOffice is installed, but it
    # is a larger attack surface and has no structure check: not offered by default). The pandoc converter reads both; w2l reads
    # odt directly and docx through LibreOffice.
    "UPLOAD_SUFFIXES": [".odt", ".docx"],
    # The converters of doc2tex that the form offers as radio buttons (the first is the default of the form unless DOC2TEX_CONVERTER says otherwise) and the
    # default one. "pandoc" is the converter that is developed further (pandoc and, for odt, LibreOffice); "w2l" is Writer2LaTeX (Java), the former
    # converter, offered for odt files only (a docx is converted by pandoc). A server without Java sets ["pandoc"].
    "DOC2TEX_CONVERTERS": ["pandoc", "w2l"],
    "DOC2TEX_CONVERTER": "pandoc",
    "GITHUB_ORGANISATION": "langsci",
    "OVERLEAF_TOKEN_FILE": None,  # file with the Overleaf git token; None switches the Overleaf check off
    # --- logging (see web/docs/webapp.md) ----------------------------------------------------------------------------
    # The lines that /txt2bib could not convert, as pasted (JSON lines: time, request reference, text; no client address). They are kept for
    # inspection and for improving the patterns of langsci.bib. None: DATA_DIR/logs/txt2bib-unconverted.jsonl; "" switches it off.
    "UNCONVERTED_FILE": None,
    "LOG_FILE": None,  # the event log (JSON lines); None: DATA_DIR/logs/events.jsonl; "" switches it off
}


def default_worker_python() -> str:
    candidate = Path(sys.prefix) / "bin" / "python3"
    return str(candidate if candidate.exists() else sys.executable)


# A ready-made sandbox for the workers, to be put into the configuration file:
#
#     from langsci_web.config import BWRAP_PREFIX, BWRAP_PREFIX_NET
#     WORKER_PREFIX = BWRAP_PREFIX
#     WORKER_PREFIX_NET = BWRAP_PREFIX_NET
#
# bubblewrap (`apt install bubblewrap`) shows the worker the whole file system read-only, hides the other jobs (the job directory
# is the only writable path, DATA_DIR itself is an empty tmpfs around it), gives it private /tmp and /var/tmp, and cuts the
# network (BWRAP_PREFIX) or leaves it (BWRAP_PREFIX_NET, for the repository checks). If the virtual environment or the converters
# live below /home, add `--tmpfs /home` only together with `--ro-bind` lines for them. The wrapper is a shell snippet because the
# job directory is the current directory of the worker. A repository check also gets its own cache directory (the variable
# LANGSCI_REPO_DIR, set by the application) writable; the caches of other repositories stay invisible. An Overleaf check also sees the
# directory of the GIT_ASKPASS helper (LANGSCI_ASKPASS_DIR, read-only): it lives in DATA_DIR, which is otherwise an empty tmpfs.
_BWRAP = (
    'D="$(dirname "$(dirname "$PWD")")"; exec bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /var/tmp --tmpfs /tmp '
    '--tmpfs "$D" --bind "$PWD" "$PWD" ${{LANGSCI_REPO_DIR:+--bind "$LANGSCI_REPO_DIR" "$LANGSCI_REPO_DIR"}} '
    '${{LANGSCI_ASKPASS_DIR:+--ro-bind "$LANGSCI_ASKPASS_DIR" "$LANGSCI_ASKPASS_DIR"}} '
    '--chdir "$PWD" --unshare-all {net}--die-with-parent --new-session -- "$@"'
)
BWRAP_PREFIX = ["/bin/sh", "-c", _BWRAP.format(net=""), "sh"]
BWRAP_PREFIX_NET = ["/bin/sh", "-c", _BWRAP.format(net="--share-net "), "sh"]
