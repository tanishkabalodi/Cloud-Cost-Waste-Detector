from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

from aws_scanner import demo_findings, idle_metric, scan_region
from cost_estimator import estimate_cost
from database import save_findings
from report_generator import generate_report


def test_estimates():
    assert estimate_cost("ebs_unattached", {"volume_type": "gp3", "size_gib": 100}).monthly == 8
    assert estimate_cost("ebs_unattached", {"volume_type": "unknown"}).monthly is None
    assert estimate_cost("ec2_stopped", {}).monthly == 0


def test_scan_and_partial_failure():
    session = MagicMock()
    ec2 = session.client.return_value

    def paginator(name):
        mock = MagicMock()
        pages = {"describe_instances": [{"Reservations": [{"Instances": [{"InstanceId": "i-1"}]}]}],
                 "describe_volumes": [{"Volumes": [{"VolumeId": "vol-1", "VolumeType": "gp3", "Size": 10}]}],
                 "describe_load_balancers": [{"LoadBalancers": []}]}
        mock.paginate.return_value = pages[name]
        return mock

    ec2.get_paginator.side_effect = paginator
    ec2.describe_addresses.side_effect = ClientError(
        {"Error": {"Code": "UnauthorizedOperation", "Message": "denied"}}, "DescribeAddresses")
    found, warnings = scan_region(session, "us-east-1")
    assert {f["resource_id"] for f in found} == {"i-1", "vol-1"}
    assert len(warnings) == 1


def test_idle_requires_complete_zero_metrics():
    now = datetime.now(UTC)
    lb = {"Type": "application", "CreatedTime": now - timedelta(days=30),
          "LoadBalancerArn": "arn:aws:elasticloadbalancing:region:account:loadbalancer/app/test/123"}
    cw = MagicMock()
    cw.get_metric_statistics.return_value = {"Datapoints": [{"Sum": 0}] * 14}
    assert idle_metric(cw, lb, now)
    cw.get_metric_statistics.return_value = {"Datapoints": [{"Sum": 0}] * 13}
    assert not idle_metric(cw, lb, now)
    cw.get_metric_statistics.return_value = {"Datapoints": [{"Sum": 1}] * 14}
    assert not idle_metric(cw, lb, now)


def test_database_and_report(tmp_path):
    import sqlite3

    findings = demo_findings()
    db = tmp_path / "findings.sqlite"
    save_findings(db, findings, "first")
    save_findings(db, findings, "second")
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM findings").fetchone()[0] == 4
        assert connection.execute("SELECT DISTINCT scan_date FROM findings").fetchone()[0] == "second"
    csv, summary = generate_report(findings, tmp_path / "reports", "second")
    assert "resource_id" in csv.read_text(encoding="utf-8")
    assert "Estimated monthly total" in summary.read_text(encoding="utf-8")


def test_missing_credentials(monkeypatch):
    import main

    session = MagicMock()
    session.get_credentials.return_value = None
    monkeypatch.setattr(main.boto3, "Session", lambda: session)
    assert main.main([]) == 1

def test_scan_includes_unattached_ip_and_idle_balancer():
    session = MagicMock()
    ec2, elb, cw = MagicMock(), MagicMock(), MagicMock()
    session.client.side_effect = lambda service, **kwargs: {
        "ec2": ec2, "elbv2": elb, "cloudwatch": cw
    }[service]
    ec2.get_paginator.return_value.paginate.return_value = []
    ec2.describe_addresses.return_value = {"Addresses": [
        {"AllocationId": "eipalloc-free"},
        {"AllocationId": "eipalloc-used", "AssociationId": "eipassoc-used"},
    ]}
    elb.get_paginator.return_value.paginate.return_value = [{"LoadBalancers": [
        {"Type": "application", "CreatedTime": datetime.now(UTC) - timedelta(days=30),
         "LoadBalancerArn": "arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/test/123"}
    ]}]
    cw.get_metric_statistics.return_value = {"Datapoints": [{"Sum": 0}] * 14}
    found, warnings = scan_region(session, "us-east-1")
    assert not warnings
    assert {f["resource_type"] for f in found} == {"elastic_ip_unattached", "load_balancer_idle"}
    assert round(sum(f["estimated_monthly_usd"] for f in found), 2) == 20.08
    cw.get_metric_statistics.assert_called_once()
