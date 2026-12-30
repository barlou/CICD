from __future__ import annotations
from .base import ResourceAdapter


class SecurityGroupAdapter(ResourceAdapter):
    name = "security_groups"
    def run(self, config: dict, reporter) -> None:
        client = self.session.client("ec2", region_name=self.region)
        group_id = config.get("group_id")
        if not group_id:
            reporter.add(self.name, "error", "group_id is required")
            return
        try:
            group = client.describe_security_groups(GroupIds=[group_id])["SecurityGroups"][0]
            existing_tags = {tag["Key"]: tag["Value"] for tag in group.get("Tags", [])}
            missing_tags = {key: value for key, value in self.tags.items() if existing_tags.get(key) != value}
            if missing_tags and self.mode == "apply":
                client.create_tags(Resources=[group_id], Tags=[{"Key": k, "Value": v} for k, v in self.tags.items()])
                reporter.add(self.name, "changed", f"Applied mandatory tags to {group_id}")
            elif missing_tags:
                reporter.add(self.name, "drift", f"Mandatory tags missing or incorrect on {group_id}", {"tags": missing_tags})
            desired = config.get("managed_ingress", [])
            existing = group.get("IpPermissions", [])
            for rule in desired:
                # Rule ownership is explicit in the consumer config. First release is additive:
                # it never revokes a rule, because AWS does not provide safe ownership inference.
                permission = {key: rule[key] for key in ("IpProtocol", "FromPort", "ToPort", "IpRanges", "Ipv6Ranges", "UserIdGroupPairs", "PrefixListIds") if key in rule}
                if permission in existing:
                    continue
                if self.mode == "apply":
                    client.authorize_security_group_ingress(GroupId=group_id, IpPermissions=[permission])
                    reporter.add(self.name, "changed", f"Added declared ingress rule to {group_id}")
                else:
                    reporter.add(self.name, "drift", f"Declared ingress rule missing from {group_id}", {"rule": rule})
            reporter.add(self.name, "ok", f"Security Group inspected: {group_id}")
        except Exception as exc:
            reporter.add(self.name, "error", f"Security Group check failed: {exc}")
