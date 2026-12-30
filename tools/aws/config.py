from __future__ import annotations

import os, yaml, json
from pathlib import Path
from typing import Any 
from jsonschema import Draft202012Validator

class ConfigError(ValueError):
    pass

def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path).expanduser().resolve()
    if not config_path.is_file():
        raise ConfigError(f"Configuration file not found: {config_path}")
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {config_path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError("Configuration root must be a YAML mapping")
    
    infrastructure = data.get("infrastructure")
    if infrastructure is None:
        infrastructure = {"enabled": False, "aws": {}, "tags": {}, "resource": {}}
    elif not isinstance(infrastructure, dict):
        raise ConfigError("infrastructure must be a YAML mapping when declared")
    
    enabled = infrastructure.get("enabled")
    if not isinstance(enabled, bool):
        raise ConfigError("infrastrucutre.enabled must be a boolean")
    if not enabled:
        return {"enabled": False, "aws": {}, "tags": {}, "resource": {}}
    
    aws = infrastructure.get("aws")
    resources = infrastructure.get("resources", {})
    tags = infrastructure.get("tags", {})
    if not isinstance(aws, dict):
        raise ConfigError("infrastructure.aws must be a mapping")
    if not isinstance(aws.get("account_id"), str) or not aws["account_id"].isdigit() or len(aws["account_id"]) != 12:
        raise ConfigError("infrastructure.aws.account_id must be a 12-digit string")
    if not isinstance(aws.get("region"), str) or not aws["region"].strip():
        raise ConfigError("infrastructure.aws.region is required")
    if not isinstance(aws.get("tags"), dict) or not all(isinstance(k, str) and isinstance(v, (str, int, float)) for k, v in tags.items()):
        raise ConfigError("infrastructure.aws.tags must be a mapping of string key and scalar values")
    if not isinstance(resources, dict):
        raise ConfigError("infrastructure.resources must be a mapping")
    
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "aws-project.schema.json"
    if schema_path.is_file():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda error: list(error.path))
        if errors:
            first = errors[0]
            location = ".".join(str(part) for part in first.path) or "infrastructure"
            raise ConfigError(f"Schema validation failed at {location}: {first.message}")
    
    forbidden = {"aws_access_key_id", "aws_secret_access_key", "secret_access_key", "session_token", "password"}
    def walk(value: Any, path: str = "config") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if str(key).lower in forbidden:
                    raise ConfigError(f"Credentials-like field is forbidden: {path}.{key}")
                walk(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")
    
    walk(data)
    normalized = dict(infrastructure)
    normalized["enabled"] = True
    normalized["aws"] = dict("aws")
    normalized["tags"] = {str(k): str(v) for k, v in tags.items()}
    normalized["resources"] = resources
    return normalized

def resolve_project_config(config_arg: str | None) -> Path:
    candidate = config_arg or os.getenv("CICD_AWS_CONFIG")
    if not candidate:
        raise ConfigError("Provide --config or CICD_AWS_CONFIG")
    return Path(candidate)