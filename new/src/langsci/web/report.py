"""Report over the event log: `python -m langsci.web.report [LOGFILE ...] [--since 7d] [--alerts-only]`

Without options: counts per page and status, outcomes and durations per task, the most frequent refusals, uploads per day and the
problems (crashes and time-outs, each with the reference `rid` the user was shown, so that the Apache error log and the `worker.log`
of the job can be found). `--alerts-only` prints only the problems and nothing at all if there are none: for a cron job, whose
output is mailed.
"""

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


def read_events(paths: list[Path], since: datetime | None = None):
    """The events of the files in the order of the files (give the rotated ones first); lines that are not JSON are skipped"""
    for path in paths:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    event = json.loads(line)
                    stamp = datetime.strptime(event["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                except (ValueError, KeyError, TypeError):
                    continue
                if since is None or stamp >= since:
                    yield event


def parse_since(text: str, now: datetime | None = None) -> datetime:
    """`12h`, `7d` or `2026-11-01`"""
    now = now or datetime.now(timezone.utc)
    if text and text[-1] in "hd" and text[:-1].isdigit():
        return now - timedelta(**{"hours" if text[-1] == "h" else "days": int(text[:-1])})
    return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def summarize(events) -> dict:
    """Counts and durations of what happened; `problems` are the crashes (outcome `crash`, status 500) and the time-outs"""
    requests, outcomes, durations = Counter(), defaultdict(Counter), defaultdict(list)
    reasons, days, problems = Counter(), Counter(), []
    first = last = None
    for event in events:
        first, last = first or event["ts"], event["ts"]
        if event["event"] == "request":
            requests[(event.get("endpoint", "?").removeprefix("main."), event.get("method", "?"), event.get("status"))] += 1
            if event.get("method") == "POST":
                days[event["ts"][:10]] += 1
            if event.get("error"):
                reasons[(event["status"], event["error"])] += 1
            if event.get("status") == 500:
                problems.append((event["ts"], "500", event.get("rid"), event.get("endpoint", "")))
        elif event["event"] == "worker":
            outcomes[event["task"]][event["outcome"]] += 1
            if event["outcome"] == "ok":
                durations[event["task"]].append(float(event["seconds"]))
            if event["outcome"] == "crash" or event["outcome"].endswith(":504"):
                problems.append((event["ts"], event["outcome"], event.get("rid"), event["task"]))
    return {
        "first": first, "last": last, "requests": requests, "outcomes": outcomes, "durations": durations,
        "reasons": reasons, "posts_per_day": days, "problems": problems,
    }  # fmt: skip


def format_summary(summary: dict) -> str:
    lines = [f"Period: {summary['first']} to {summary['last']}", "", "Requests (page, method, status: number)"]
    for (page, method, status), number in sorted(summary["requests"].items(), key=lambda item: tuple(map(str, item[0]))):
        lines.append(f"  {page:<22} {method:<5} {status}: {number}")
    lines += ["", "Worker jobs (task: outcome count ...; seconds of the successful ones: median / 95% / maximum)"]
    for task, counter in sorted(summary["outcomes"].items()):
        text = ", ".join(f"{name} {number}" for name, number in sorted(counter.items()))
        times = summary["durations"].get(task)
        if times:
            text += f"; {statistics.median(times):.1f} / {_percentile(times, 0.95):.1f} / {max(times):.1f} s"
        lines.append(f"  {task:<14} {text}")
    if summary["reasons"]:
        lines += ["", "Refusals (status, message: number)"]
        lines += [f"  {status} {message}: {number}" for (status, message), number in summary["reasons"].most_common(10)]
    if summary["posts_per_day"]:
        lines += ["", "Uploads and form submissions per day"]
        lines += [f"  {day}: {number}" for day, number in sorted(summary["posts_per_day"].items())]
    lines += ["", f"Problems (crashes, time-outs): {len(summary['problems'])}"]
    lines += [f"  {when} {what} reference {rid} {where}" for when, what, rid, where in summary["problems"][-20:]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Summary of the event log of the LangSci web services")
    parser.add_argument("logfiles", nargs="*", type=Path, help="oldest first (default: ./events.jsonl)")
    parser.add_argument("--since", help="12h, 7d or a date YYYY-MM-DD")
    parser.add_argument("--alerts-only", action="store_true", help="only the problems; nothing if there are none (for cron mail)")
    args = parser.parse_args(argv)
    summary = summarize(read_events(args.logfiles or [Path("events.jsonl")], parse_since(args.since) if args.since else None))
    if args.alerts_only:
        if summary["problems"]:
            print(f"{len(summary['problems'])} problem(s) in the LangSci web services:")
            for when, what, rid, where in summary["problems"]:
                print(f"  {when} {what} reference {rid} {where}")
        return 0
    print(format_summary(summary), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
