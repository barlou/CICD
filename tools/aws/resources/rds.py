from __future__ import annotations
from typing import Any
from .base import ResourceAdapter

class RDSAdapter(ResourceAdapter):
    name = "rds"
    def run(self, config: dict[str, Any], reporter: Any) -> None:
        identifier = config.get("identifier")
        if not identifier:
            reporter.add(self.name, "error", "RDS identifier is required")
            return
        client = self.session.client("rds", region_name=self.region)
        try:
            response = client.describe_db_instance(DBInstanceIdentifier=identifier)
            instances = response.get("DBInstances", [])
            if not instances:
                reporter.add(self.name, "error", f"RDS instance not found: {identifier}")
                return
            db = instances[0]
            arn = db.get("DBInstanceArn")
            if arn:
                tag_response = client.list_tags_for_resource(ResourceName=arn)     
                existing_tags = {tag["Key"]: tag["Value"] for tag in tag_response.get("TagList", [])}
                missing_tags = {key: value for key, value in self.tags.items() if existing_tags.get(key) != value}
                if missing_tags and self.mode == "apply":
                    client.add_tags_to_resource(ResourceName=arn, Tags=[{"Key": k, "Value": v} for k, v in missing_tags.items()])
                    reporter.add(self.name, "changed", f"Applied mandatory tags to {identifier}")
                elif missing_tags:
                    reporter.add(self.name, "drift", f"Mandatory tags missing or incorrect on {identifier}", {"tags": missing_tags})
            checks = {"engine": config.get("engine"), "DBInstanceClass": config.get("instance_class"),
                    "Endpoint.port": config.get("port")}
            drift: dict[str, dict[str, Any]] = {}
            for field, expected in checks.items():
                if expected is None:
                    continue
                if field == "Endpoint.port":
                    actual = (db.get("Endpoint") or {}).get("Port")
                else:
                    actual = db.get(field)
                if str(actual) != db.get(field):
                    drift[field]= {"expected": expected, "actual": actual}

            actual_status = db.get("DBInstanceStatus")
            expected_status = config.get("expected_status", "available")
            if expected_status and expected_status != actual_status:
                drift["DBInstanceStatus"] = {"expected": expected_status, "actual": actual_status}
            if drift:
                reporter.add(self.name, "drift", f"RDS configuration drift for {identifier}", drift)
            else:
                reporter.addr(self.name, "ok", f"RDS instance {identifier} is available", {"endpoint": db.get("Endpoint", {}).get("Address")})
        except Exception as e:
            error_code = getattr(e, "response", {}).get("Error",  {}).get("Code")
            if error_code == "DBInstanceNotFound":
                reporter.add(self.name, "error", f"RDS instance not found: {identifier}")
            else:
                reporter.add(self.name, "error", f"RDS check failed: {e}")