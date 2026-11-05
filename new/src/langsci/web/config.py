"""Settings of the web application.

The defaults below can be overridden by a Python file (`app.config.from_pyfile`): its path is given in the environment variable
`LANGSCI_WEB_CONFIG`, or passed to `create_app(config_file=...)`. See `new/deploy/langsci_web.cfg.example`.
"""

import sys
from pathlib import Path

ENV_CONFIG_FILE = "LANGSCI_WEB_CONFIG"

DEFAULTS = {
    # --- where things are -------------------------------------------------------------------------------------------
    # Jobs (uploads, results, zips) live below this directory; it must be writable by the user of the web server and
    # must NOT be inside the document root.
    "DATA_DIR": "/var/lib/langsci-web",
    # The LangSci LaTeX skeleton (langscibook.cls, ...) that ziptex copies into the zip for Overleaf; None: no zip.
    "SKELETON_DIR": None,
    # Scheme and host under which the site is reached from outside, e.g. "https://tools.example.org" (no path: the application
    # adds its own); used for the Overleaf link, because Overleaf fetches the zip. Empty: taken from the request.
    "PUBLIC_BASE_URL": "",
    # The Python that starts the workers. Under mod_wsgi `sys.executable` is the Apache binary, so the interpreter of the
    # virtual environment is looked for first.
    "WORKER_PYTHON": None,
    # --- limits ------------------------------------------------------------------------------------------------------
    "MAX_CONTENT_LENGTH": 25 * 1024 * 1024,  # bytes per request (an odt file)
    "MAX_TEXT_BYTES": 512 * 1024,  # bytes per pasted text or uploaded tex/bib file
    "MAX_ODT_UNCOMPRESSED_BYTES": 400 * 1024 * 1024,  # sum over the entries of the odt (zip bomb guard)
    "MAX_ODT_ENTRIES": 5000,
    "MAX_ODT_RATIO": 200,  # uncompressed / compressed, per entry
    "MAX_REPO_BYTES": 300 * 1024 * 1024,  # size of a cloned repository
    "MAX_JOBS": 2,  # jobs running at the same time; more requests get "busy, try again" (503)
    "JOB_TTL_SECONDS": 24 * 3600,  # jobs older than this are deleted
    "TIMEOUTS": {"doc2tex": 300, "sanity": 120, "txt2bib": 60, "normalizebib": 60, "repo": 240},  # seconds, wall clock
    "CPU_SECONDS": 600,  # RLIMIT_CPU of a worker (the Java converter counts)
    "MAX_FILE_BYTES": 1024 * 1024 * 1024,  # RLIMIT_FSIZE of a worker
    # --- isolation ---------------------------------------------------------------------------------------------------
    # Command words put in front of the worker command (a sandbox: bwrap, systemd-run, firejail ...). The first is for
    # tasks that need no network (conversion, checks), the second for tasks that clone repositories.
    "WORKER_PREFIX": [],
    "WORKER_PREFIX_NET": [],
    # --- what is offered ---------------------------------------------------------------------------------------------
    "UPLOAD_SUFFIXES": [".odt"],  # accepted for doc2tex ("odt" only, as before; docx/doc need soffice)
    "GITHUB_ORGANISATION": "langsci",
    "OVERLEAF_TOKEN_FILE": None,  # file with the Overleaf git token; None switches the Overleaf check off
}


def default_worker_python() -> str:
    candidate = Path(sys.prefix) / "bin" / "python3"
    return str(candidate if candidate.exists() else sys.executable)


# A ready-made sandbox for the workers, to be put into the configuration file:
#
#     from langsci.web.config import BWRAP_PREFIX, BWRAP_PREFIX_NET
#     WORKER_PREFIX = BWRAP_PREFIX
#     WORKER_PREFIX_NET = BWRAP_PREFIX_NET
#
# bubblewrap (`apt install bubblewrap`) shows the worker the whole file system read-only, hides the other jobs (the job directory
# is the only writable path, DATA_DIR itself is an empty tmpfs around it), gives it private /tmp and /var/tmp, and cuts the
# network (BWRAP_PREFIX) or leaves it (BWRAP_PREFIX_NET, for the repository checks). If the virtual environment or the converters
# live below /home, add `--tmpfs /home` only together with `--ro-bind` lines for them. The wrapper is a shell snippet because the
# job directory is the current directory of the worker.
_BWRAP = (
    'D="$(dirname "$(dirname "$PWD")")"; exec bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /var/tmp --tmpfs /tmp '
    '--tmpfs "$D" --bind "$PWD" "$PWD" --chdir "$PWD" --unshare-all {net}--die-with-parent --new-session -- "$@"'
)
BWRAP_PREFIX = ["/bin/sh", "-c", _BWRAP.format(net=""), "sh"]
BWRAP_PREFIX_NET = ["/bin/sh", "-c", _BWRAP.format(net="--share-net "), "sh"]
