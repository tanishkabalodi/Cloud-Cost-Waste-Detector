"""Read-only AWS cost observations. No remediation operations are performed."""

from datetime import UTC, datetime, timedelta

from botocore.exceptions import BotoCoreError, ClientError

from cost_estimator import estimate_cost


def finding(resource_id: str, kind: str, region: str, status: str, **details) -> dict:
    estimate = estimate_cost(kind, details)
    return {"resource_id": resource_id, "resource_type": kind, "region": region,
            "status": status, "estimated_monthly_usd": estimate.monthly, "basis": estimate.basis}


def idle_metric(cloudwatch, lb: dict, now: datetime) -> bool:
    """Require 14 daily observations of zero activity and an older balancer."""
    if lb.get("Type") not in ("application", "network"):
        return False
    start = now - timedelta(days=14)
    if lb["CreatedTime"] > start:
        return False
    suffix = lb["LoadBalancerArn"].split(":loadbalancer/", 1)[-1]
    namespace, metric = (("AWS/ApplicationELB", "RequestCount") if lb["Type"] == "application"
                         else ("AWS/NetworkELB", "NewFlowCount"))
    response = cloudwatch.get_metric_statistics(
        Namespace=namespace, MetricName=metric,
        Dimensions=[{"Name": "LoadBalancer", "Value": suffix}],
        StartTime=start, EndTime=now, Period=86400, Statistics=["Sum"])
    points = response.get("Datapoints", [])
    return len(points) >= 14 and all(p["Sum"] == 0 for p in points)


def scan_region(session, region: str) -> tuple[list[dict], list[str]]:
    results, warnings = [], []
    now = datetime.now(UTC)

    def collect_ec2():
        ec2 = session.client("ec2", region_name=region)
        for page in ec2.get_paginator("describe_instances").paginate(
                Filters=[{"Name": "instance-state-name", "Values": ["stopped"]}]):
            for reservation in page.get("Reservations", []):
                for instance in reservation.get("Instances", []):
                    results.append(finding(instance["InstanceId"], "ec2_stopped", region, "stopped"))

    def collect_volumes():
        ec2 = session.client("ec2", region_name=region)
        for page in ec2.get_paginator("describe_volumes").paginate(
                Filters=[{"Name": "status", "Values": ["available"]}]):
            for volume in page.get("Volumes", []):
                results.append(finding(volume["VolumeId"], "ebs_unattached", region, "available",
                                       volume_type=volume.get("VolumeType"), size_gib=volume.get("Size")))

    def collect_addresses():
        ec2 = session.client("ec2", region_name=region)
        for address in ec2.describe_addresses().get("Addresses", []):
            if not address.get("AssociationId") and not address.get("NetworkInterfaceId") and not address.get("InstanceId"):
                results.append(finding(address.get("AllocationId", address.get("PublicIp", "unknown")),
                                       "elastic_ip_unattached", region, "unassociated"))

    def collect_balancers():
        elb = session.client("elbv2", region_name=region)
        cw = session.client("cloudwatch", region_name=region)
        for page in elb.get_paginator("describe_load_balancers").paginate():
            for lb in page.get("LoadBalancers", []):
                try:
                    if idle_metric(cw, lb, now):
                        results.append(finding(lb["LoadBalancerArn"], "load_balancer_idle", region,
                                               "zero observed activity for 14 days", lb_type=lb["Type"]))
                except (BotoCoreError, ClientError) as exc:
                    warnings.append(f"Load balancer metrics unavailable in {region}: {exc}")

    for label, operation in [("EC2", collect_ec2), ("EBS", collect_volumes),
                             ("Elastic IP", collect_addresses), ("load balancer", collect_balancers)]:
        try:
            operation()
        except (BotoCoreError, ClientError) as exc:
            warnings.append(f"{label} scan failed in {region}: {exc}")
    return results, warnings


def cost_explorer_context(session, now: datetime) -> dict:
    """Optional account-level historical billing context, separate from estimates."""
    end = now.date()
    start = end.replace(day=1)
    if start == end:
        start = (end - timedelta(days=1)).replace(day=1)
    client = session.client("ce", region_name="us-east-1")
    return client.get_cost_and_usage(TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
                                     Granularity="MONTHLY", Metrics=["UnblendedCost"])


def demo_findings() -> list[dict]:
    return [
        finding("i-demo-stopped", "ec2_stopped", "us-east-1", "stopped"),
        finding("vol-demo-001", "ebs_unattached", "us-east-1", "available", volume_type="gp3", size_gib=100),
        finding("eipalloc-demo-001", "elastic_ip_unattached", "us-east-1", "unassociated"),
        finding("arn:demo:loadbalancer/app/unused/001", "load_balancer_idle", "us-east-1",
                "zero observed activity for 14 days", lb_type="application"),
    ]
