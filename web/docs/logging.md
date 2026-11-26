# Logging and reporting strategy for the web services

Status: **implemented** (event log, report, logrotate example, cron lines). Decided by the LangSci office: reports to `info@langsci-press.org`, no uptime
monitor, the retention periods below.

## What the logs are for

| Question | Answer from |
|---|---|
| Is it up? | `GET /health` (monitor from outside, or `curl -fsS .../health` in cron) |
| A user reports "reference a1b2c3d4" | event log → job → `worker.log` + Apache error log (below) |
| Which tools are used, how often, how long do they take, how often is the server busy? | `python -m langsci_web.report` |
| Do conversions crash or time out? Since when? | `report --alerts-only` (cron mail), `report --since 7d` |
| Abuse (floods, probing)? | Apache access log (no rate limiting is configured; see `webapp.md`) |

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
- **Never logged** (the one exception is below): manuscripts, pasted texts, file names, references, tokens, client addresses, the full job id (it opens the result
  page). `job` is its first four characters, enough to find the directory: `ls DATA_DIR/jobs | grep '^XAs7'`.
- `static` files and `/health` are not logged.

### Lines that txt2bib could not convert

The one exception to "no pasted texts": a line of `/txt2bib` for which no pattern of `langsci.bib.bibtools.Record` found any fields (the output then
contains the line itself, see `Record.converted`) is appended to `DATA_DIR/logs/txt2bib-unconverted.jsonl` (setting `UNCONVERTED_FILE`; `""` switches it off).
It is there to find the references that the patterns of `langsci.bib.bibpatterns` do not cover. The form says so. Lines that were converted, even with
errors in some fields, are not stored; nor is anything from `/normalizebib`.

```
{"ts": "2026-11-24T10:02:11Z", "event": "unconverted", "rid": "cf861469", "text": "Smith J (2001) a reference in no known format"}
```

- Per request at most 200 lines, each cut at 2000 characters; no client address, no file name. `rid` ties the line to the event log.
- The file is in `logs/` (mode 0700 directory, file 0600 after the first rotation), rotated monthly, 12 files kept (`deploy/logrotate.in`).
- Read it with `jq -r .text DATA_DIR/logs/txt2bib-unconverted.jsonl | sort | uniq -c | sort -rn`.
- Writing is append-per-line; a full disk or wrong permissions print one line to the Apache error log and never fail a request.

### From a user's report to the cause

1. The user sends the reference (`a1b2c3d4`) from the error page.
2. `grep a1b2c3d4 DATA_DIR/logs/events.jsonl` → the request (status, page) and the worker line (task, outcome, seconds, `job` prefix).
3. `grep a1b2c3d4 /var/log/apache2/error.log` → the traceback of an unexpected error in the application.
4. `cat DATA_DIR/jobs/<prefix…>/worker.log` → what the converter printed (within 24 h).

## Reporting

```sh
python -m langsci_web.report /var/lib/langsci-web/logs/events.jsonl --since 7d      # the summary
python -m langsci_web.report events.jsonl.2 events.jsonl.1 events.jsonl             # several files, oldest first
python -m langsci_web.report events.jsonl --since 1d --alerts-only                  # only problems, silent otherwise
```

The summary shows requests per page and status, worker outcomes per task with median/95%/maximum seconds, the most frequent
refusals, form submissions per day and the problems (crashes, time-outs) with their references. Cron lines (`langsci_web/deploy/cron.in`, installed to `/etc/cron.d/langsci-web`):

```
MAILTO=info@langsci-press.org
0 7 * * *  langsciweb  /opt/langsci-web/venv/bin/python -m langsci_web.report /var/lib/langsci-web/logs/events.jsonl --since 1d --alerts-only
0 7 * * 1  langsciweb  /opt/langsci-web/venv/bin/python -m langsci_web.report /var/lib/langsci-web/logs/events.jsonl --since 7d
```

cron mails output only when there is some: nothing arrives on quiet days.

## Operation

- logrotate: `langsci_web/deploy/logrotate.in` (written to `/etc/logrotate.d/langsci-web` by the installer; weekly, 52 rotations, `missingok`, no `copytruncate` needed because the file is reopened for every line).
- Disk: `DATA_DIR/repos` (checked repositories, six months unused) and `jobs` (24 h) are the only things that grow; `python -m langsci_web.cleanup` (cron) removes expired ones and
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
| 3 | **Dead-man's switch**: cron runs `curl -fsS https://…/services/health && curl -fsS https://hc-ping.com/<uuid>` every 10 minutes; healthchecks.io (or a self-hosted Healthchecks) mails when the pings *stop* | 10 min | covers "server or Apache down", the blind spot of 1 and 2 | uses an external service (only a ping, no data) or one more small service |
| 4 | Apache `mod_status` or logwatch on `error.log` | low | worker/Apache problems the application cannot see | more mail to read |
| 5 | Prometheus/Grafana, Sentry, ELK | high | dashboards, stack traces | far more than a dozen hits a day justify; the JSON event lines can feed them later |

**Decided (2026-11-05): options 1 + 2.** Option 3 is not wanted. Mails go to `info@langsci-press.org` for the time being (`MAILTO` in the cron file).
Retention as proposed: event log 52 weeks (no personal data), Apache access log 14 days (has addresses), Apache error log 30 days, job directories 24 h,
repository checkouts six months. The weekly numbers (uploads per tool) may be shared with the press team: the event log has no personal data.
Known blind spot of this choice: if Apache or the whole machine is down, no mail is sent; users will notice before the logs do.

## How the mails are sent

```
cron (/etc/cron.d/langsci-web, MAILTO=info@langsci-press.org)
  -> runs `python -m langsci_web.report ...` as the user langsciweb; whatever the command prints is the body of the mail
  -> /usr/sbin/sendmail (cron calls it itself)  -> exim4 on this machine  -> looks up the MX of langsci-press.org (mail.fu-berlin.de) -> SMTP on port 25
```

- **What is mailed.** Two cron lines: every day at 07:00 `report --since 1d --alerts-only` (it prints nothing on a quiet day, and cron mails only output: no mail then),
  and on Mondays at 07:00 `report --since 7d` (the weekly summary, always). Nothing else sends mail: the web application itself does not.
- **Who sends.** `install.sh` installs **exim4** (`exim4-daemon-light`) if the machine has no `sendmail`, as an "internet site": it delivers straight to the receiving server,
  so no relay account or password is needed; the machine only needs outbound port 25 (Hetzner Cloud allows it for this server; a provider that blocks it needs a relay: `dpkg-reconfigure exim4-config`,
  "mail sent by smarthost"). `--no-mta` leaves the mail system alone (then cron mails through whatever `sendmail` there is; without one the output is lost, silently).
- **From and To.** The sender is `langsciweb@<server name>` (the mailname is the `--server-name`, or the host name), the recipient `--mail` (default `info@langsci-press.org`).
  The receiving side checks the sender's domain: the SPF record of that domain should list this server (`ip4:<address>`), else the mails may be marked as spam or refused. The reports go to
  the office; the domain `langsci-press.org` is handled by FU Berlin (SPF `-all`), but the sender here is the server's own domain.
- **Not open to the world.** exim listens on `127.0.0.1` and `::1` only (`dc_local_interfaces`), accepts mail from this machine only and relays for nobody (`dc_relay_nets`, `dc_relay_domains` empty).
  Check on the server: `ss -ltn | grep ':25 '` shows only 127.0.0.1 and [::1]; from another machine `nc -vz <server address> 25` is refused (and `exim4 -bP local_interfaces` says the same).
- **Test.** `sudo /opt/langsci-web/install.sh --mail-test` sends a test mail to `--mail` the way cron does and shows the conversation with the receiving server (`250 OK` at the end = accepted);
  the log is `/var/log/exim4/mainlog`, the queue `exim4 -bp` (empty = nothing waits). To test cron itself put a line `* * * * * langsciweb echo test` into a file in `/etc/cron.d/` for a minute, with `MAILTO` set, and remove it.
- **If mails do not come.** `exim4 -bp` (queue: a message that waits has a reason in `/var/log/exim4/mainlog` or `exim4 -Mvl <id>`: greylisting is retried by itself, a `550`/`SPF` refusal needs the DNS entry above),
  `grep CRON /var/log/syslog` (or `journalctl -u cron`) for "No MTA installed, discarding output" (no `sendmail`: install without `--no-mta`), and the spam folder of the office.
- **Blind spot** (as decided above): if the server or Apache is down no mail is sent, and a mail that is refused by the receiving server is only visible in `mainlog`.
