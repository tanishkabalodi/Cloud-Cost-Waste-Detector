"""Illustrative USD estimates. These are not AWS billing amounts."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Estimate:
    monthly: float | None
    basis: str


def estimate_cost(kind: str, details: dict) -> Estimate:
    """Apply illustrative US East rates; unknown inputs remain unpriced."""
    if kind == "ec2_stopped":
        return Estimate(0.0, "Stopped compute only; storage billed separately")
    if kind == "ebs_unattached":
        rate = {"gp2": 0.10, "gp3": 0.08, "io1": 0.125, "io2": 0.125,
                "st1": 0.045, "sc1": 0.015}.get(details.get("volume_type"))
        size = details.get("size_gib")
        if rate is not None and isinstance(size, (int, float)) and size > 0:
            return Estimate(round(rate * size, 2), "Illustrative capacity rate; excludes IOPS and throughput")
    if kind == "elastic_ip_unattached":
        return Estimate(3.65, "Illustrative public IPv4 rate: $0.005/hour × 730 hours")
    if kind == "load_balancer_idle":
        rate = {"application": 0.0225, "network": 0.0225}.get(details.get("lb_type"))
        if rate is not None:
            return Estimate(round(rate * 730, 2), "Illustrative base hourly rate; excludes usage units")
    return Estimate(None, "Pricing unavailable")
