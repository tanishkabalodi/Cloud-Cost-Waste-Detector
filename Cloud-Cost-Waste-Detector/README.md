# Cloud Cost Waste Detector

Find AWS resources that may be contributing avoidable monthly costs. The tool produces approximate USD estimates, stores observations in SQLite and exports a CSV and readable summary. Review every finding before taking action. The tool never changes AWS resources.

## Features

- Detect stopped EC2 instances, available EBS volumes and unassociated Elastic IPs.
- Flag application and network load balancers with 14 days of observed zero activity when CloudWatch provides sufficient daily data.
- Estimate costs using illustrative rates, with a clear pricing basis and unpriced entries when inputs are unavailable.
- Save the latest observation per resource and region in SQLite. Reports contain only the current scan.
- Run a self-contained demo without AWS credentials or an AWS account.
- Optionally display account-level Cost Explorer billing context separately from estimates.

## Architecture

The CLI selects demo data or read-only AWS API calls. The scanner passes findings to the estimator, SQLite storage and pandas-based reporting. AWS API failures are reported as warnings and other resource types can still be scanned.

## Project structure

```text
Cloud-Cost-Waste-Detector/
├── main.py
├── aws_scanner.py
├── cost_estimator.py
├── database.py
├── report_generator.py
├── requirements.txt
├── README.md
├── .gitignore
├── .dockerignore
├── Dockerfile
├── docker-compose.yml
├── tests/
│   └── test_detector.py
└── .github/
    └── workflows/
        └── ci.yml
```

## Installation and demo

Install Python 3.12 and ensure its python command is on PATH. Check with python --version. If Windows opens the Store or cannot find Python, install Python 3.12 and enable its PATH option, or substitute the full path to python.exe below. From the project directory on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
```

On macOS or Linux use `.venv/bin/python` after creating the environment. The demo writes `findings.sqlite`, `reports/findings.csv` and `reports/summary.txt`. Override paths with `--database` and `--report-dir`.

Example demo summary

```text
Cloud Cost Waste Detector
Approximate USD estimates only; not AWS billing data.
Estimated monthly total: $28.08 (0 unpriced)
```

## Live AWS scans

Configure credentials using the AWS CLI credential provider chain, an SSO profile, an instance role or environment variables. Keep credentials out of source control. For example, configure an existing profile with `aws configure sso`, sign in with `aws sso login --profile my-profile` and set `$env:AWS_PROFILE = "my-profile"` in PowerShell.

```powershell
.\.venv\Scripts\python.exe main.py --region us-east-1 --region us-west-2
.\.venv\Scripts\python.exe main.py --region us-east-1 --cost-explorer
```

The scanner uses EC2 describe operations, ELBv2 DescribeLoadBalancers and CloudWatch GetMetricStatistics. Optional Cost Explorer uses GetCostAndUsage and may incur API charges. AWS permissions and available metrics vary. Specify regions explicitly or configure a default region. Exit code 0 indicates completion, 1 indicates a setup or output error, and 2 indicates a partial scan or unavailable optional billing context.

## Tests and code quality

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
```

Tests use mocked AWS responses and local temporary files. GitHub Actions runs linting, tests and the demo on pushes and pull requests.

## Docker

With Docker and Compose installed, run

```sh
docker compose up --build
```

The container runs the demo and writes results under `reports-data/` on the host. No AWS credentials are required.

## Estimation limitations

Rates are illustrative US East USD rates using 730 hours per month. They do not account for region differences, discounts, taxes, provisioned IOPS, throughput, load balancer capacity units or data transfer. A stopped instance has no compute charge in this model, although associated storage may still cost money. The total sums known estimates and excludes unpriced findings. Missing or sparse CloudWatch metrics prevent an idle finding. A zero-activity balancer may still be required for future traffic. Cost Explorer context is historical account billing data and is never substituted for resource estimates.

SQLite retains the latest observation of each resource across scans, including resources absent from later scans. Use the current CSV for the current scan. Demo and live observations share the default database, so use separate `--database` paths when switching modes.

## Future improvements

Add regional pricing lookup, resource tags, additional resource types and historical scan comparisons.
