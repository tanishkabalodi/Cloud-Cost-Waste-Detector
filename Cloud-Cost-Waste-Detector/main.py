"""Command-line entry point for the Cloud Cost Waste Detector."""

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

from aws_scanner import cost_explorer_context, demo_findings, scan_region
from database import save_findings
from report_generator import generate_report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Find potential AWS cost waste using read-only APIs.")
    parser.add_argument("--demo", action="store_true", help="Use local sample findings; no AWS access")
    parser.add_argument("--region", action="append", help="AWS region; repeat to scan multiple regions")
    parser.add_argument("--database", default="findings.sqlite")
    parser.add_argument("--report-dir", default="reports")
    parser.add_argument("--cost-explorer", action="store_true", help="Include account billing context (API charges may apply)")
    args = parser.parse_args(argv)
    if args.demo and args.cost_explorer:
        parser.error("--cost-explorer requires a live AWS scan")
    now = datetime.now(UTC)
    warnings = []
    if args.demo:
        findings = demo_findings()
    else:
        try:
            session = boto3.Session()
            if session.get_credentials() is None:
                raise NoCredentialsError()
            regions = args.region or ([session.region_name] if session.region_name else [])
            if not regions:
                print("Set an AWS region or pass --region.", file=sys.stderr)
                return 1
            findings = []
            for region in dict.fromkeys(regions):
                found, issues = scan_region(session, region)
                findings.extend(found)
                warnings.extend(issues)
            if args.cost_explorer:
                try:
                    context = cost_explorer_context(session, now)
                    print("Account billing context (separate from estimates):", json.dumps(context, default=str))
                except (BotoCoreError, ClientError) as exc:
                    warnings.append(f"Cost Explorer unavailable: {exc}")
        except (BotoCoreError, ClientError) as exc:
            print(f"AWS setup failed: {exc}. Configure standard AWS credentials or use --demo.", file=sys.stderr)
            return 1
    try:
        Path(args.database).parent.mkdir(parents=True, exist_ok=True)
        save_findings(args.database, findings, now.isoformat())
        csv_path, summary_path = generate_report(findings, args.report_dir, now.isoformat())
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Could not save results: {exc}", file=sys.stderr)
        return 1
    print(summary_path.read_text(encoding="utf-8"))
    print(f"CSV: {csv_path} | Database: {args.database}")
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    return 2 if warnings else 0


if __name__ == "__main__":
    raise SystemExit(main())
