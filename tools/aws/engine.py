from __future__ import annotations 
from typing import Any 
import boto3, os

from .identity import validate_identity
from .reporter import Reporter
from .dependencies import DependencyGraph, DependencyError
from .resources.ec2 import EC2Adapter
from .resources.ebs import EBSAdapter
from .resources.rds import RDSAdapter
from .resources.s3 import S3Adapter
from .resources.security_group import SecurityGroupAdapter
from .resources.networking import NetworkingAdapter
from .resources.iam import IAMAdapter
from .resources.eventbridge import EventBridgeAdapter
from .resources.step_functions import StepFunctionsAdapter
from .resources.cloudwatch import CloudWatchAdapter

ADAPTERS = {
    "ec2": EC2Adapter,
    "ebs": EBSAdapter,
    "rds": RDSAdapter,
    "s3": S3Adapter,
    "security_groups": SecurityGroupAdapter,
    "networking": NetworkingAdapter,
    "iam": IAMAdapter,
    "eventbridge": EventBridgeAdapter,
    "step_functions": StepFunctionsAdapter,
    "cloudwatch": CloudWatchAdapter
}

class InfrastructureEngine:
    def __init__(self, config: dict[str, Any], mode: str, session: boto3.Session | None = None):
        if mode not in {"check", "apply"}:
            raise ValueError("mode must be check or apply")
        self.config, self.mode = config, mode
        self.region = config["aws"]["region"]
        runtime_region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
        if runtime_region and runtime_region != self.region:
            raise RuntimeError(f"AWS region mismatch: config={self.region}, runtime={runtime_region}")
        self.session = session or boto3.Session(region_name=self.region)
        self.reporter = Reporter()
    
    def run(self) -> Reporter:
        aws_cfg = self.config["aws"]
        expected_account = aws_cfg.get("account_id")
        if not expected_account:
            raise RuntimeError("infrastructure.aws.account_id is required to protect against wrong-account operations")
        identity = validate_identity(str(expected_account), aws_cfg.get("expected_role_arn"), self.session)
        self.reporter.add("identity", "ok", "AWS identity validated", identity)
        tags = {str(k): str(v) for k, v in self.config.get("tags", {}).items()}
        mandatory = {"Project": str(self.config["project"]), "Environment": str(self.config["environment"]), "ManagedBy": "CICD"}
        for key, value in mandatory.items():
            if key in tags and tags[key] != value:
                raise RuntimeError(f"Mandatory tag {key} must be {value}")
            tags[key] = value
        
        resources = self.config.get("resources", {})
        if not resources:
            self.reporter.add("infrastructure", "ok", "No AWS resources declared; no changes requested")
            return self.reporter
        
        unknown = sorted(set(resources) - set(ADAPTERS))
        for resource_type in unknown:
            self.reporter.add(resource_type, "error", "Resource type is not supported by this framework version; no action was taken")
        
        try:
            graph = DependencyGraph(resources)
            ordered_nodes = graph.ordered()
            self.reporter.add("dependency_graph", "ok", f"Dependency graph validated: {len(ordered_nodes)} resource(s) in execution order", graph.describe())
        except DependencyError as e:
            self.reporter.add("dependency_graph", "error", str(e))
            return self.reporter
        
        for node in ordered_nodes:
            resource_type = node.resource_type
            resource_name = node.name
            adapter = ADAPTERS.get(resource_type)
            if adapter is None:
                self.reporter.add(resource_type, "error", "Resource type is not supported by this framework version; no action was taken")
                continue
            try:
                adapter(self.session, self.region, tags, self.mode).run(node.config, self.reporter)
            except Exception as e:
                self.reporter.add(str(resource_name), "error", str(e))
                
        return self.reporter