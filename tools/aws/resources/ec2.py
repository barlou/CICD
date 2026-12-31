from __future__ import annotations
from typing import Any 
from .base import ResourceAdapter

class EC2Adapter(ResourceAdapter):
    name = "ec2"
    def run(self, config: dict[str, Any], reporter: Any) -> None:
        client = self.session.client("ec2", region_name=self.region)
        instance_id = config.get("instance_id")
        if not instance_id:
            reporter.add(self.name, "error", "instance_id is required for an existing EC2 instance")
            return
        try:
            response = client.describe_instances(InstanceIds=[instance_id])
            instances = [i for reservation in response.get("Reservations", []) for i in reservation.get("Instances", [])]
            if not instances:
                reporter.add(self.name, "error", f"Instance not found: {instance_id}")
                return
            instance = instances[0]
            state = instance.get("State", {}).get("Name", "unknown")
            existing_tags = {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
            missing_tags = {key: value for key, value in self.tags.items() if existing_tags.get(key) != value}
            if missing_tags:
                client.create_tags(Resources=[instance_id], Tags=[{"Key": k, "Value": v} for k, v in missing_tags.items()])
                reporter.add(self.name, "changed", f"Applied mandatory tags to {instance_id}")
            elif missing_tags:
                reporter.add(self.name, "drift", f"Mandatory tags missing or incorrect on {instance_id}", {"tags": missing_tags})
            expected_state = config.get("expected_state")
            if expected_state and state != expected_state:
                reporter.add(self.name, "drift", f"EC2 state is {state}; expected {expected_state}", {"instance_id": instance_id})
            else:
                reporter.add(self.name, "ok", f"EC2 instance found ({state})", {"instance_id": instance_id, "state": state,
                                                                                "availability_zone": instance.get("Placement", {}).get("AvailabilityZone")})
        except Exception as e:
            reporter.add(self.name, "error", f"EC2 check failed: {e}")