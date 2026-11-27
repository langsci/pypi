"""The event log of the web application (the report over it is `langsci_web.report`).

One JSON object per line, appended to `LOG_FILE` (default `DATA_DIR/logs/events.jsonl`):

    {"ts": "2026-11-05T14:30:02Z", "event": "request", "rid": "a1b2c3d4", "endpoint": "main.doc2tex", "method": "POST",
     "status": 303, "ms": 5120, "bytes_in": 183204, "job": "xkpI"}
    {"ts": ..., "event": "worker", "rid": "a1b2c3d4", "task": "doc2tex", "outcome": "ok", "seconds": 4.9, "job": "xkpI"}
    {"ts": ..., "event": "cleanup", "jobs": 12, "repos": 0}

What is NOT logged: manuscripts, pasted texts, file names, references, tokens, client addresses (Apache's access log has those, with
its own retention) and the full job id (it is the key to the result page; `job` is its first four characters, enough to find the
directory). `rid` is the reference that the error page shows to the user. `error` (refused requests) is the user-visible message,
at most 100 characters.

The file is opened for every line (append mode), so that logrotate can move it without a signal and several Apache processes can
write to it. A failure to log never fails a request.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


class EventLog:
    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None

    def write(self, event: str, **fields) -> None:
        if not self.path:
            return
        record = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event, **fields}
        line = json.dumps(record, ensure_ascii=False, separators=(", ", ": ")) + "\n"
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)  # at the first line: a log that stays empty leaves no directory
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError as error:
            print(f"langsci_web: cannot write the event log {self.path}: {error}", file=sys.stderr)
