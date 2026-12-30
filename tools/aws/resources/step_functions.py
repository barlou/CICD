from __future__ import annotations 
from .base import ResourceAdapter

class StepFunctionsAdapter(ResourceAdapter):
    name = "step_functions"
    def run(self, config: dict, reporter) -> None:
        arn = config.get("state_machine_arn")
        if not arn: 
            reporter.add(self.name, "error", "state_machine_arn is required")
            return 
        client = self.session.client("stepfunctions", region_name=self.region)
        try:
            result = client.describe_state_machine(stateMachineArn=arn)
            expected = config.get("type", "STANDARD")
            actual = result.get("type")
            if actual != expected:
                reporter.add(self.name, "drift", f"State machine type differs: expected {expected}, got {actual}")
            else:
                reporter.add(self.name, "ok", f"Step Functions state machine exists ({actual})", {"status": result.get("status")})
        except Exception as e:
            reporter.add(self.name, "error", f"Step Functions check failed: {e}")