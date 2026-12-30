from __future__ import annotations

import os, yaml 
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

    required = {"apiVersion", "project", "environment", "aws", "tags", "resources"}
    missing = [key for key in required if key not in data]
    if missing:
        raise ConfigError(f"Missing required top-level keys: {', '.join(missing)}")
    if data["apiVersion"] != "cicd.aws/v1":
        raise ConfigError("Unsupported apiVersion: expected cicd.aws/v1")
    if not isinstance(data["aws"], dict) or not data["aws"].get("region"):
        raise ConfigError("aws.region required")
    if not isinstance(data["tags"], dict):
        raise ConfigError("tags must be a mapping")
    if not isinstance(data["resources"], dict):
        raise ConfigError("resource must be a mapping")
    
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "aws-project.schema.json"
    if schema_path.is_file():
        import json
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda error: list(error.path))
        if errors:
            first = errors[0]
            location = ".".join(str(part) for part in first.path) or "<root>"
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
    return data

def resolve_project_config(config_arg: str | None) -> Path:
    candidate = config_arg or os.getenv("CICD_AWS_CONFIG")
    if not candidate:
        raise ConfigError("Provide --config or CICD_AWS_CONFIG")
    return Path(candidate)