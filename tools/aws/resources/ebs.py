from __future__ import annotations
from typing import Any 
from .base import ResourceAdapter

class EBSAdapter(ResourceAdapter):
    name = "ebs"
    def run(self, config: dict[str, Any], reporter: Any) -> None:
        client = self.session.client("ec2", region_name=self.region)
        volume_id, instance_id = config.get("volume_id"), config.get("instance_id")
        if not volume_id or not instance_id:
            reporter.add(self.name, "error", "volume_id and instance_id are required")
            return
        try:
            responses = client.describe_volumes(VolumeIds=[volume_id])
            volumes = responses.get("Volumes", [])
            if not volumes:
                reporter.add(self.name, "error", f"EBS volume not found: {volume_id}")
                return
            volume = volumes[0]
            existing_tags = {tag["Key"]: tag["Value"] for tag in volume.get("Tags", [])}
            missing_tags = {key: value for key, value in self.tags.items() if existing_tags.get(key) != value}
            if missing_tags and self.mode == "apply":
                client.create_tags(Resources=[volume_id], Tags=[{"Key": k, "Value": v} for k, v in missing_tags.items()])
                reporter.add(self.name, "changed", f"Applied mandatory tags to {volume_id}")
            elif missing_tags:
                reporter.add(self.name, "drift", f"Mandatory tags missing or incorrect on {volume_id}", {"tags": missing_tags})
            attachments = volume.get("Attachments", [])
            attached_to  = attachments[0].get("InstanceId") if attachments else None
            if attached_to == instance_id:
                reporter.add(self.name, "ok", f"Volume {volume_id} is attached to {instance_id}")
                return 
            if attached_to:
                reporter.add(self.name, "error", f"Volume {volume_id} is attached to another instance: {attached_to}")
                return 
            
            if self.mode == "apply" and config.get("attach_if_missing", False):
                instance_response = client.describe_instances(InstanceIds=[instance_id])
                instances = [
                    instance for reservation in instance_response.get("Reservations", [])
                    for instance in reservation.get("Instances", [])
                ]
                if not instances:
                    reporter.add(self.name, "error", f"EC2 instance not found: {instance_id}")
                instance_az = instances[0].get("Placement", {}).get("AvailabilityZone")
                if volume.get("AvailabilityZone") != instance_az:
                    reporter.add(self.name, "error", "EBS and EC2 must be in the same Availability Zone")
                    return
                client.attach_volume(VolumeId=volume_id, InstanceID=instance_id, Device=config.get("device", "/dev/sdf"))
                reporter.add(self.name, "changed", f"Attached {volume_id} to {instance_id}; OS mount remain to be verified separately")
            else:
                reporter.add(self.name, "drift", f"Volume {volume_id} is not attached to {instance_id}")
        except Exception as e:
            reporter.add(self.name, "error", f"EBS check failed: {e}")
        