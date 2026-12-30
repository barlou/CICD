from __future__ import annotations
from .base import ResourceAdapter

class RDSAdapter(ResourceAdapter):
    name = "rds"
    def run(self, config: dict, reporter) -> None:
        identifier = config.get("identifier")
        if not identifier:
            reporter.add(self.name, "error", "RDS identifier is required")
            return
        client = self.session.client("rds", region_name=self.region)
        try:
            db = client.describe_db_instance(DBInstanceIdentifier=identifier)["DBInstance"][0]
            existing_tags = {tag["Key"]: tag["Value"] for tag in client.list_tags_for_resource(ResourceName=db["DBInstanceArn"]).get("TagList", [])}
            missing_tags = {key: value for key, value in self.tags.items() if existing_tags.get(key) != value}
            if missing_tags and self.mode == "apply":
                client.add_tags_to_resource(ResourceName=db["DBInstanceArn"], Tags=[{"Key": k, "Value": v} for k, v in self.tags.items()])
                reporter.add(self.name, "changed", f"Applied mandatory tags to {identifier}")
            elif missing_tags:
                reporter.add(self.name, "drift", f"Mandatory tags missing or incorrect on {identifier}", {"tags": missing_tags})
            checks = {"engine": config.get("engine"), "db_instance_class": config.get("instance_class"),
                    "port": config.get("port"), "vpc_id": config.get("vpc_id")}
            drift = {key: {"expected": value, "actual": db.get(key)} for key, value in checks.items()
                    if value is not None and str(db.get(key)) != str(value)}
            actual_state = db.get("DBInstanceStatus")
            if config.get("expected_status", "available") != actual_state:
                drift["status"] = {"expected": config.get("expected_status", "available"), "actual": actual_state}
            if drift:
                reporter.add(self.name, "drift", f"RDS configuration drift for {identifier}", drift)
            else:
                reporter.addr(self.name, "ok", f"RDS instance {identifier} is available", {"endpoint": db.get("Endpoint", {}).get("Address")})
        except client.exceptions.DBInstanceNotFoundFault:
            reporter.add(self.name, "error", f"RDS instance not found: {identifier}")
        except Exception as e:
            reporter.add(self.name, "error", f"RDS check failed: {e}")