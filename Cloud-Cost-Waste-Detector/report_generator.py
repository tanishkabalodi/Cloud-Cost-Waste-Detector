"""Write a scan's findings and an approximate cost summary."""

from pathlib import Path

import pandas as pd

COLUMNS = ["resource_id", "resource_type", "region", "status", "estimated_monthly_usd", "basis"]


def generate_report(findings: list[dict], directory: str | Path, scan_date: str) -> tuple[Path, Path]:
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    csv_path = target / "findings.csv"
    summary_path = target / "summary.txt"
    frame = pd.DataFrame(findings, columns=COLUMNS)
    frame.to_csv(csv_path, index=False)
    total = sum(f["estimated_monthly_usd"] or 0 for f in findings)
    unknown = sum(f["estimated_monthly_usd"] is None for f in findings)
    lines = ["Cloud Cost Waste Detector", f"Scan: {scan_date}",
             "Approximate USD estimates only; not AWS billing data.",
             f"Estimated monthly total: ${total:.2f} ({unknown} unpriced)",
             "", "Resource breakdown"]
    for f in findings:
        cost = f"${f['estimated_monthly_usd']:.2f}" if f["estimated_monthly_usd"] is not None else "unpriced"
        lines.append(f"{f['region']} | {f['resource_type']} | {f['resource_id']} | {cost}")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, summary_path
