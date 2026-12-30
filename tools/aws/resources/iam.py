from __future__ import annotations
from .base import ResourceAdapter


class IAMAdapter(ResourceAdapter):
    name = "iam"
    def run(self, config: dict, reporter) -> None:
        client = self.session.client("iam")
        role_name = config.get("role_name")
        if not role_name:
            reporter.add(self.name, "error", "role_name is required")
            return
        try:
            role = client.get_role(RoleName=role_name)["Role"]
            attached = {item["PolicyArn"] for item in client.list_attached_role_policies(RoleName=role_name).get("AttachedPolicies", [])}
            missing = sorted(set(config.get("managed_policy_arns", [])) - attached)
            if missing:
                reporter.add(self.name, "drift", f"Missing declared managed policies on {role_name}", {"missing": missing})
            else:
                reporter.add(self.name, "ok", f"IAM role exists: {role_name}", {"arn": role.get("Arn")})
        except Exception as exc:
            reporter.add(self.name, "error", f"IAM role check failed: {exc}")
