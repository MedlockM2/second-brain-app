#!/usr/bin/env python3
"""Collect the links the API refused and the imports that failed, for the daily triage.

Task-648. On 2026-11-24 a tester shared a Facebook ``/share/<code>/`` link the
server refused although the Apify post actor reads it; it surfaced a week later,
by chance, while writing a usage report. The tester never said a word. A refused
link or a failed import shows the user one card -- "Import failed" -- and nothing
else, so the owner has to hear about it from here, the same day.

Two sources, both in the testers' environment (``dev``: ``prod`` never served
traffic):

- **Refused links.** ``media.ingest.unsupported_url`` events of the API's log group
  ``/aws/lambda/media-summarizer-api-<env>`` (14-day retention), read through Logs
  Insights: the Lambda prefixes each JSON line with its own fields, which defeats
  the JSON patterns of ``filter-log-events`` but not Insights' discovery. Each one
  is identified by the ``request_id`` its log line carries -- not by ``@ptr``,
  which Logs Insights re-issues on every query and so cannot anchor a dedup. The
  detail is one Insights query away: ``filter request_id = "<id>"``.
- **Failed imports.** ``processing_jobs-<env>`` rows with ``job_status = failed``,
  read through ``status-index`` rather than a scan. Identified by the job id,
  which is all it takes to find the detail in the table.

The output is a whitelist, not a filtered dump -- the repository is public and
the triage's "no tester identity" rule applies: an id, a date, a platform, a host,
the **shape** of the path (``/share/<code>/``, ``/wiki/<slug>``), a failure code
and a step. Never a user id, an email, a full URL, a title or a free-text error
message. The source URL is read only to derive the host and the shape, and is
not emitted; the attributes that hold identities are not even requested.

No grouping either: the triage agent groups by (platform or host, path shape,
failure code) and judges each group, as it does for feedbacks.

Usage:
    python3 scripts/triage_ingestion_failures.py [--env dev] [--profile second-brain-app]
        [--region eu-west-3] [--since-hours N] [--skip-ids-file FILE] [--indent N]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

import boto3

#: Logs Insights runs asynchronously; a 14-day window over the API group answers
#: in seconds. Past this, the run fails loudly rather than reporting nothing.
INSIGHTS_TIMEOUT_SECONDS = 90
#: The log group keeps 14 days: a longer window would only pretend to look further.
LOG_RETENTION_HOURS = 14 * 24

REFUSAL_EVENT = "media.ingest.unsupported_url"

#: A path segment kept as written: a short lowercase word names the *kind* of page
#: (``share``, ``watch``, ``reel``, ``status``). Anything else names one page in
#: particular -- an id, a code, a handle, a slug that is a title -- and is
#: replaced by its kind.
_STRUCTURAL_SEGMENT = re.compile(r"^[a-z]{1,12}$")
_SLUG_SEGMENT = re.compile(r"[-_.%~+]")


class CollectError(Exception):
    """The collection itself failed: a control failure, never an empty report."""


def path_shape(path: Optional[str]) -> Optional[str]:
    """The path with its variable segments replaced: ``/share/1AJX…/`` -> ``/share/<code>/``."""
    if not path:
        return None
    segments = path.split("/")
    shaped = []
    for segment in segments:
        if not segment or _STRUCTURAL_SEGMENT.match(segment):
            shaped.append(segment)
        elif segment.startswith("@"):
            shaped.append("<handle>")
        elif _SLUG_SEGMENT.search(segment):
            shaped.append("<slug>")
        else:
            shaped.append("<code>")
    return "/".join(shaped) or "/"


def url_parts(url: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """``(host, path shape)`` of an http(s) URL; ``(None, None)`` for anything else.

    A shared note or voice message carries a synthetic ``share://`` locator, which
    is not an address: its platform says everything there is to say.
    """
    if not url:
        return None, None
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None, None
    return parts.hostname.lower(), path_shape(parts.path)


def _run_insights(logs: Any, *, log_group: str, start: datetime, end: datetime, query: str) -> list[dict[str, str]]:
    query_id = logs.start_query(
        logGroupName=log_group,
        startTime=int(start.timestamp()),
        endTime=int(end.timestamp()),
        queryString=query,
        limit=10000,
    )["queryId"]
    deadline = time.monotonic() + INSIGHTS_TIMEOUT_SECONDS
    while True:
        response = logs.get_query_results(queryId=query_id)
        status = response.get("status")
        if status == "Complete":
            return [{cell["field"]: cell["value"] for cell in row} for row in response.get("results", [])]
        if status in ("Failed", "Cancelled", "Timeout", "Unknown"):
            raise CollectError(f"Logs Insights query ended with status {status}")
        if time.monotonic() > deadline:
            raise CollectError(f"Logs Insights query still {status} after {INSIGHTS_TIMEOUT_SECONDS} s")
        time.sleep(1)


def _log_event_id(row: dict[str, str]) -> str:
    """A stable id for one log event: its request id, else its stream and instant."""
    request_id = (row.get("request_id") or "").strip()
    if request_id:
        return f"req-{request_id}"
    anchor = f"{row.get('@logStream', '')}|{row.get('@timestamp', '')}"
    return "log-" + hashlib.sha256(anchor.encode("utf-8")).hexdigest()[:24]


def _insights_date(value: Optional[str]) -> Optional[str]:
    """``2026-11-26 20:14:10.623`` (UTC) as ISO 8601."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None


def collect_refused_links(session: Any, *, env: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
    rows = _run_insights(
        session.client("logs"),
        log_group=f"/aws/lambda/media-summarizer-api-{env}",
        start=start,
        end=end,
        query=(
            f'filter event = "{REFUSAL_EVENT}" '
            "| fields @timestamp, @logStream, request_id, url_host, url_path | sort @timestamp desc"
        ),
    )
    items = []
    for row in rows:
        host = (row.get("url_host") or "").lower() or None
        items.append(
            {
                "kind": "refused_link",
                "id": _log_event_id(row),
                "date": _insights_date(row.get("@timestamp")),
                "platform": None,
                "host": host,
                "path_shape": path_shape(row.get("url_path")),
                "error_code": "UNSUPPORTED_URL",
                "step": "api.ingest_url",
            }
        )
    return items


def _parse_iso(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def collect_failed_imports(session: Any, *, env: str, start: datetime) -> list[dict[str, Any]]:
    table = session.resource("dynamodb").Table(f"processing_jobs-{env}")
    kwargs: dict[str, Any] = {
        "IndexName": "status-index",
        "KeyConditionExpression": "job_status = :failed",
        "ExpressionAttributeValues": {":failed": "failed"},
        # Only what the whitelist is derived from. `source_url` is read for its host
        # and the shape of its path; the attributes holding identities (user id,
        # email, title, error message) are never requested.
        "ProjectionExpression": "id, created_at, source_platform, source_url, error_code, error_step",
    }
    items = []
    while True:
        response = table.query(**kwargs)
        for row in response.get("Items", []):
            created = _parse_iso(row.get("created_at"))
            if created is None or created < start:
                continue
            host, shape = url_parts(row.get("source_url"))
            items.append(
                {
                    "kind": "failed_import",
                    "id": str(row.get("id") or ""),
                    "date": created.astimezone(timezone.utc).isoformat(),
                    "platform": row.get("source_platform") or None,
                    "host": host,
                    "path_shape": shape,
                    "error_code": row.get("error_code") or None,
                    "step": row.get("error_step") or None,
                }
            )
        last = response.get("LastEvaluatedKey")
        if not last:
            return [item for item in items if item["id"]]
        kwargs["ExclusiveStartKey"] = last


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env", default="dev", help="Environment suffix of the resources (default: dev).")
    parser.add_argument("--profile", default="second-brain-app", help="AWS profile (default: second-brain-app).")
    parser.add_argument("--region", default="eu-west-3", help="AWS region (default: eu-west-3).")
    parser.add_argument(
        "--since-hours",
        type=int,
        default=168,
        help="Window in hours (default: 168). Bounds the cost only: dedup is by id.",
    )
    parser.add_argument(
        "--skip-ids-file",
        type=Path,
        help="File of ids already reported, one per line: job ids and log pointers.",
    )
    parser.add_argument("--indent", type=int, default=2, help="JSON indent (default: 2).")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()

    skip_ids: set[str] = set()
    if args.skip_ids_file and args.skip_ids_file.is_file():
        skip_ids = {
            line.strip()
            for line in args.skip_ids_file.read_text().splitlines()
            if line.strip() and not line.startswith("#")
        }

    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=args.since_hours)
    log_start = max(start, end - timedelta(hours=LOG_RETENTION_HOURS))

    try:
        session = boto3.Session(profile_name=args.profile, region_name=args.region)
        refused = collect_refused_links(session, env=args.env, start=log_start, end=end)
        failed = collect_failed_imports(session, env=args.env, start=start)
    except CollectError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - a broken control must exit non-zero, named
        print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    items = [item for item in refused + failed if item["id"] not in skip_ids]
    items.sort(key=lambda item: item.get("date") or "", reverse=True)

    json.dump(
        {
            "collected_at": end.isoformat(),
            "env": args.env,
            "window_hours": args.since_hours,
            "refused_link_count": sum(1 for item in items if item["kind"] == "refused_link"),
            "failed_import_count": sum(1 for item in items if item["kind"] == "failed_import"),
            "skipped_count": len(refused) + len(failed) - len(items),
            "items": items,
        },
        sys.stdout,
        indent=args.indent,
        ensure_ascii=False,
    )
    print()
    print(
        f"  {len(refused)} lien(s) refusé(s), {len(failed)} import(s) en échec, "
        f"{len(refused) + len(failed) - len(items)} déjà vu(s)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
