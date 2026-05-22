#!/usr/bin/env python3
"""Validate immutable image digest promotion against scan approval evidence."""

import argparse
import json
import re
import sys
from pathlib import Path


DIGEST_RE = re.compile(r"^(?:(?P<image>[^@\s]+)@)?(?P<digest>sha256:[0-9a-fA-F]{64})$")


def normalize_digest(value):
    match = DIGEST_RE.fullmatch(value or "")
    if not match:
        raise ValueError("image reference must use an immutable sha256 digest")
    image = match.group("image")
    digest = match.group("digest").lower()
    return f"{image}@{digest}" if image else digest


def load_scan_report(path):
    with Path(path).open(encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict):
        raise ValueError("scan report must be a JSON object")
    return report


def approved_digest(report):
    status = str(report.get("status", "")).lower()
    if status not in {"approved", "passed", "pass"}:
        raise ValueError("scan report does not approve promotion")
    digest = report.get("digest") or report.get("image_digest")
    if not isinstance(digest, str):
        raise ValueError("scan report is missing approved digest")
    return normalize_digest(digest)


def validate_promotion(digest, report):
    normalized = normalize_digest(digest)
    approved = approved_digest(report)
    if normalized != approved:
        raise ValueError("image digest does not match scan approval")
    return normalized


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--digest", required=True)
    parser.add_argument("--scan-report", required=True)
    args = parser.parse_args(argv)

    try:
        approved = validate_promotion(args.digest, load_scan_report(args.scan_report))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"promotion denied: {exc}", file=sys.stderr)
        return 1

    print(approved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
