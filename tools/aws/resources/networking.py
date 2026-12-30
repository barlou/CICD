from __future__ import annotations
from .base import ResourceAdapter


class NetworkingAdapter(ResourceAdapter):
    name = "networking"
    def run(self, config: dict, reporter) -> None:
        client = self.session.client("ec2", region_name=self.region)
        vpc_id = config.get("vpc_id")
        if not vpc_id:
            reporter.add(self.name, "error", "vpc_id is required")
            return
        try:
            vpc = client.describe_vpcs(VpcIds=[vpc_id])["Vpcs"][0]
            expected_cidr = config.get("cidr_block")
            if expected_cidr and vpc.get("CidrBlock") != expected_cidr:
                reporter.add(self.name, "drift", "VPC CIDR differs", {"expected": expected_cidr, "actual": vpc.get("CidrBlock")})
            else:
                reporter.add(self.name, "ok", f"VPC {vpc_id} exists", {"state": vpc.get("State"), "cidr": vpc.get("CidrBlock")})
            for subnet_id in config.get("subnet_ids", []):
                subnet = client.describe_subnets(SubnetIds=[subnet_id])["Subnets"][0]
                if subnet.get("VpcId") != vpc_id:
                    reporter.add(self.name, "error", f"Subnet {subnet_id} belongs to another VPC")
                else:
                    reporter.add(self.name, "ok", f"Subnet {subnet_id} belongs to {vpc_id}", {"availability_zone": subnet.get("AvailabilityZone")})
        except Exception as exc:
            reporter.add(self.name, "error", f"VPC/subnet check failed: {exc}")
