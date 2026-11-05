# Logging and reporting strategy for the web services

Status: **implemented** (event log, report, logrotate example, cron lines); the retention periods and the recipient of the reports are
proposals for the LangSci office to confirm.

## What the logs are for

| Question | Answer from |
|---|---|
| Is it up? | `GET /health` (monitor from outside, or `curl -fsS .../health` in cron) |
| A user reports "reference a1b2c3d4" | event log → job → `worker.log` + Apache error log (below) |
| Which tools are used, how often, how long do they take, how often is the server busy? | `python -m langsci.web.report` |
| Do conversions crash or time out? Since when? | `report --alerts-only` (cron mail), `report --since 7d` |
| Abuse (floods, probing)? | Apache access log (fail2ban / mod_qos work from it) |

## Four streams, each with one job

| Stream | Where | Contains | Personal data | Retention (proposal) |
|---|---|---|---|---|
| Apache access log | `/var/log/apache2/access.log` | client address, URL, status, size | **yes** (address) | 14 days (`logrotate daily, rotate 14`) |
| Apache error log | `/var/log/apache2/error.log` | tracebacks of unexpected errors (`request <rid> failed`), mod_wsgi messages | no (paths, exception text) | 30 days |
| **Event log** | `DATA_DIR/logs/events.jsonl` (`LOG_FILE`) | one JSON line per request and per worker run; cleanup runs | **no** | weekly rotation, 52 files |
| Job directory | `DATA_DIR/jobs/<id>/worker.log` | output and traceback of a **crashed** worker (no manuscript: `input/` is deleted) | possibly fragments of the manuscript in a traceback | `JOB_TTL_SECONDS` (24 h), then deleted with the job |

Why not one log: the access log needs the address and therefore a short retention; the event log has none and can be kept
long enough for yearly statistics. A traceback may contain an excerpt of the input, so it stays only as long as the job.

### Event log format

```
{"ts": "2026-11-05T13:37:12Z", "event": "worker", "rid": "cf861469", "task": "sanity_repo", "outcome": "ok", "seconds": 2.3, "job": "XAs7"}
{"ts": "2026-11-05T13:37:12Z", "event": "request", "rid": "cf861469", "endpoint": "main.sanity_github", "method": "POST", "status": 303, "ms": 2276, "bytes_in": 29, "job": "XAs7"}
{"ts": "...", "event": "cleanup", "jobs": 12, "repos": 0}
```

- `rid` is the reference the error page shows; it ties the request, the worker and the Apache error log line together.
- `task`: `doc2tex`, `txt2bib`, `normalizebib`, `sanity`, `sanity_repo`; `outcome`: `ok`, `user_error:<status>` (refused or stopped: 422 limits or
  bad input, 503 busy, 504 time-out), `crash` (the worker died without a result: this is a bug or a broken installation).
- `error` (on refused requests): the message the user saw, at most 100 characters (for example "The upload is too large").
- **Never logged**: manuscripts, pasted texts, file names, references, tokens, client addresses, the full job id (it opens the result
  page). `job` is its first four characters, enough to find the directory: `ls DATA_DIR/jobs | grep '^XAs7'`.
- `static` files and `/health` are not logged.
- Writing is append-per-line; a full disk or wrong permissions print one line to the Apache error log and never fail a request.

### From a user's report to the cause

1. The user sends the reference (`a1b2c3d4`) from the error page.
2. `grep a1b2c3d4 DATA_DIR/logs/events.jsonl` → the request (status, page) and the worker line (task, outcome, seconds, `job` prefix).
3. `grep a1b2c3d4 /var/log/apache2/error.log` → the traceback of an unexpected error in the application.
4. `cat DATA_DIR/jobs/<prefix…>/worker.log` → what the converter printed (within 24 h).

## Reporting

```sh
python -m langsci.web.report /var/lib/langsci-web/logs/events.jsonl --since 7d      # the summary
python -m langsci.web.report events.jsonl.2 events.jsonl.1 events.jsonl             # several files, oldest first
python -m langsci.web.report events.jsonl --since 1d --alerts-only                  # only problems, silent otherwise
```

The summary shows requests per page and status, worker outcomes per task with median/95%/maximum seconds, the most frequent
refusals, form submissions per day and the problems (crashes, time-outs) with their references. Cron lines (`new/deploy/cron/langsci-web`):

```
MAILTO=office@example.org
0 7 * * *  langsciweb  /opt/langsci-web/venv/bin/python -m langsci.web.report /var/lib/langsci-web/logs/events.jsonl --since 1d --alerts-only
0 7 * * 1  langsciweb  /opt/langsci-web/venv/bin/python -m langsci.web.report /var/lib/langsci-web/logs/events.jsonl --since 7d
```

cron mails output only when there is some: nothing arrives on quiet days.

## Operation

- logrotate: `new/deploy/logrotate/langsci-web` (weekly, 52 rotations, `missingok`, no `copytruncate` needed because the file is reopened for every line).
- Disk: `DATA_DIR/repos` (checked repositories, six months unused) and `jobs` (24 h) are the only things that grow; `python -m langsci.web.cleanup` (cron) removes expired ones and
  logs a `cleanup` event.
- Capacity signals to watch in the report: many `user_error:503` (raise `MAX_JOBS` or `SLOT_WAIT_SECONDS`, or add cores), median seconds of `doc2tex` rising
  (large files, slow machine), `user_error:504` (time-outs: raise `TIMEOUTS` or find the document that causes them via the reference and the worker log).

## Deliberately not done

- No log aggregation or metrics server (Prometheus, ELK): for one small service the event log plus `report` is enough; the JSON lines can be loaded into
  such a system later without changes.
- No client address in the event log, no user accounts or tracking. If you want per-organisation statistics, put authentication in Apache; the user name then appears in
  Apache's access log only.
- No logging of manuscript content for debugging. To reproduce a problem ask the author for the file.

## Reporting and monitoring: options, and a proposal

Expected load is about a dozen requests a day, so the aim is *noticing breakage*, not capacity planning. Options, cheapest first:

| # | Option | Effort | Gives | Cost / downside |
|---|---|---|---|---|
| 1 | **Weekly report mail** (`report --since 7d`, cron, already provided) | none | who used what, how long it took, refusals | nothing arrives if the whole server is down |
| 2 | **Daily alert mail only on problems** (`report --alerts-only`, provided) | none | crashes and time-outs with the reference to look up | same blind spot |
| 3 | **Dead-man's switch**: cron runs `curl -fsS https://…/doc2tex/health && curl -fsS https://hc-ping.com/<uuid>` every 10 minutes; healthchecks.io (or a self-hosted Healthchecks) mails when the pings *stop* | 10 min | covers "server or Apache down", the blind spot of 1 and 2 | uses an external service (only a ping, no data) or one more small service |
| 4 | Apache `mod_status` or logwatch on `error.log` | low | worker/Apache problems the application cannot see | more mail to read |
| 5 | Prometheus/Grafana, Sentry, ELK | high | dashboards, stack traces | far more than a dozen hits a day justify; the JSON event lines can feed them later |

**Proposal: 1 + 2 + 3.** The first two are implemented; 3 is one cron line once somebody chooses the recipient (and either an external ping service or a
second machine that polls `/health`). Keep the event log long (52 weeks, no personal data) and the Apache access log short (14 days, has addresses).
Also worth deciding: whether the weekly numbers (uploads per tool) should be shared with the press team, since the event log has no personal data and can be quoted.

## Decisions for the office

1. Retention: 14 days for the Apache access log is a proposal (data-protection default); the event log may be kept as long as you want statistics.
2. Who receives the cron mails (`MAILTO`).
3. Option 3 (an external ping or a polling machine) or only mails from the server itself.
