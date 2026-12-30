from __future__ import annotations
from .base import ResourceAdapter


class CloudWatchAdapter(ResourceAdapter):
    name = "cloudwatch"
    def run(self, config: dict, reporter) -> None:
        client = self.session.client("logs", region_name=self.region)
        for group in config.get("log_groups", []):
            name = group.get("name")
            if not name:
                reporter.add(self.name, "error", "CloudWatch log group name is required")
                continue
            try:
                response = client.describe_log_groups(logGroupNamePrefix=name, limit=50)
                match = next((item for item in response.get("logGroups", []) if item.get("logGroupName") == name), None)
                if not match:
                    reporter.add(self.name, "drift", f"CloudWatch log group missing: {name}; creation is not implemented in v0.1")
                    continue
                expected = group.get("retention_days")
                actual = match.get("retentionInDays")
                if expected is not None and actual != expected:
                    reporter.add(self.name, "drift", f"Retention differs for {name}", {"expected": expected, "actual": actual})
                else:
                    reporter.add(self.name, "ok", f"CloudWatch log group exists: {name}")
            except Exception as exc:
                reporter.add(self.name, "error", f"CloudWatch check failed for {name}: {exc}")
