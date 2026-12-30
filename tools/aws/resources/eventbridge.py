from __future__ import annotations
from .base import ResourceAdapter

class EventBridgeAdapter(ResourceAdapter):
    name = "eventbridge"
    def run(self, config: dict, reporter) -> None:
        name = config.get("schedule_name")
        if not name:
            reporter.add(self.name, "error", "schedule_name is required")
            return
        client = self.session.client("scheduler", region_name=self.region)
        try:
            actual = client.get_schedule(Name=name, GroupName=config.get("group_name", "default"))
            drift = {}
            for key in ("ScheduleExpression", "ScheduleExpressionTimezone", "State"):
                expected = config.get({"ScheduleExpression": "expression", "ScheduleExpressionTimezone": "timezone", "State": "state"}[key])
                if expected is not None and actual.get(key) != expected:
                    drift[key] = {"expected": expected, "actual": actual.get(key)}
            if drift:
                reporter.add(self.name, "drift", f"Schedule {name} differs; v0.1 does not mutate Scheduler targets", drift)
            else:
                reporter.add(self.name, "ok", f"EventBridge schedule exists: {name}")
        except client.exceptions.ResourceNotFoundException:
            reporter.add(self.name, "drift", f"EventBridge schedule missing: {name}; creation is not implemented in v0.1")
        except Exception as e:
            reporter.add(self.name, "error", f"EventBridge check failed: {e}")