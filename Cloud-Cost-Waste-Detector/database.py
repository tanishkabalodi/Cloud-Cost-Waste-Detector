"""SQLite snapshots of the latest observation for each regional resource."""

import sqlite3
from pathlib import Path


def save_findings(path: str | Path, findings: list[dict], scan_date: str) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS findings (
            resource_id TEXT NOT NULL, resource_type TEXT NOT NULL, region TEXT NOT NULL,
            status TEXT NOT NULL, estimated_monthly_usd REAL, basis TEXT NOT NULL,
            scan_date TEXT NOT NULL, PRIMARY KEY(resource_id, resource_type, region)
        )""")
        connection.executemany("""INSERT INTO findings VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(resource_id, resource_type, region) DO UPDATE SET
            status=excluded.status, estimated_monthly_usd=excluded.estimated_monthly_usd,
            basis=excluded.basis, scan_date=excluded.scan_date""", [
            (f["resource_id"], f["resource_type"], f["region"], f["status"],
             f["estimated_monthly_usd"], f["basis"], scan_date) for f in findings
        ])
