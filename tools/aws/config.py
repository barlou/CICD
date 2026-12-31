from __future__ import annotations

import os, yaml, json
from pathlib import Path
from typing import Any 
from jsonschema import Draft202012Validator

class ConfigError(ValueError):
    pass

def _rejected_embedded_credentials(value: Any, location: str = "config") -> None:
    forbidden = {
        "aws_access_key", "aws_secret_access_key", "secret_access_key",
        "session_token", "password", "client_secret"
    }
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in forbidden:
                raise ConfigError(f"Credentials-like field is forbidden: {location}.{key}")
            _rejected_embedded_credentials(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _rejected_embedded_credentials(child, f"{location}[{index}]")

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
    
    _rejected_embedded_credentials(data)
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "cicd-config.schema.json"
    if not schema_path.is_file():
        raise ConfigError(f"CICD configuration schema not found: {schema_path}")
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except(OSError, json.JSONDecodeError) as e:
        raise ConfigError(f"Unable to read CICD configuraiton schema: {e}") from e
    
    errors = sorted(
        Draft202012Validator(schema).iter_errors(data),
        key=lambda error: (list(map(str, error.absolute_path)), error.message)
    )
    if errors:
        first = errors[0]
        location = ".".join(str(part) for part in first.absolute_path) or "config"
        raise ConfigError(f"Schema validation failed at {location}: {first.message}")
    
    infrastructure = data.get("infrastructure") or {"enabled": False}
    if not infrastructure.get("enabled", False):
        return {
            "enabled": False,
            "aws": {},
            "tags": {},
            "resources": {},
            "project": data.get("module") or "unknown",
            "environment": "unknown"
        }
    
    aws = infrastructure.get("aws")
    resources = infrastructure.get("resources", {})
    tags = infrastructure.get("tags", {})
    return {
        "enabled": True,
        "aws": dict(aws),
        "tags": {str(key): str(value) for key, value in tags.items()},
        "resources": resources,
        "project": data.get("module") or "unknown",
        "environment": "unknown"
    }

def resolve_project_config(config_arg: str | None) -> Path:
    candidate = config_arg or os.getenv("CICD_AWS_CONFIG")
    if not candidate:
        raise ConfigError("Provide --config or CICD_AWS_CONFIG")
    return Path(candidate)