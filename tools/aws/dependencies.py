from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Iterable

class DependencyError(ValueError):
    """Raised when resource dependencies cannot be resolved safely"""

@dataclass(frozen=True)
class ResourceNode:
    key: str
    resource_type: str
    name: str
    config: dict[str, Any]
    index: int

REFERENCE_FIELDS: dict[str, tuple[str, str], ...] = {
    "ec2" : (("vpc_id", "networking"), ("subnet_id", "networking"),
             ("security_group_ids", "security_groups")),
    "ebs" : (("instance_id", "ec2"),),
    "rds" : (("vpc_id", "networking"), ("subnet_group", "networking"),
             ("security_group_ids", "security_groups")),
    "security_groups" : (("vpc_id", "networking"),),
    "eventbrige" : (("instance_id", "ec2"), ("role_name", "iam")),
    "step_functions" : (("role_name", "iam"),),
}

def _as_entries(resources: dict[str, Any]) -> list[tuple[str, int, dict[str, Any]]]:
    result : list[tuple[str, int, dict[str, Any]]] = []
    for resource_type, raw_entries in resources.items():
        entries = raw_entries if isinstance(raw_entries, list) else [raw_entries]
        if not isinstance(entries, list):
            raise DependencyError(f"resources.{resource_type} must be a mapping or list")
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise DependencyError(f"resources.{resource_type}[index] must be a mapping")
            result.append((resource_type, index, entry))
    return result

class DependencyGraph:
    def __init__(self, resources: dict[str, Any]):
        if not isinstance(resources, dict):
            raise DependencyError("infrastructure.resources must be a mapping")
        self.resources = resources
        self.nodes: dict[str, ResourceNode] = {}
        self.edges: dict[str, set[str]] = {}
        self._aliases: dict[str, list[str]] = {}
        self._build_nodes()
        self._build_edges()
    
    def _build_nodes(self) -> None:
        for resource_type, index, config in _as_entries(self.resources):
            name = config.get("name") or config.get("id")
            if not isinstance(name, str) or not name.strip():
                name = self._aws_identifier(config) or f"{resource_type}[{index}]"
            name = name.strip()
            key = f"{resource_type}.{name}"
            if key in self.nodes:
                raise DependencyError(f"Duplicate resources declaration: {key}")
            node = ResourceNode(key, resource_type, name, config, index)
            self.nodes[key] = node
            self.edges[key] = set()
            self._aliases.setdefault(name, []).append(key)
            for field in ("instance_id", "volume_id", "vpc_id", "group_id", "identifier", "schedule_name", "role_name", "state_machine_arn"):
                value = config.get(field)
                if isinstance(value, str) and value:
                    self._aliases.setdefault(value, []).append(key)
            subnet_ids = config.get("subnet_ids", [])
            if isinstance(subnet_ids, list):
                for subnet_id in subnet_ids:
                    if isinstance(subnet_id, str) and subnet_id:
                        self._aliases.setdefault(subnet_id, []).append(key)
            bucket = config.get("bucket")
            if isinstance(bucket, dict) and isinstance(bucket.get("name"),str):
                self._aliases.setdefault(bucket["name"], []).append(key)
    
    @staticmethod
    def _aws_identifier(config: dict[str, Any]) -> str | None:
        for field in ("instance_id", "volume_id", "vpc_id", "group_id", "identifier", "schedule_name", "role_name"):
            value = config.get(field)
            if isinstance(value, str) and value:
                return value
        bucket = config.get("bucket")
        if isinstance(bucket, dict) and isinstance(bucket.get("name"), str):
            return bucket["name"]
        return None
    
    def _resolve(self, reference: str, owner: str) -> str:
        if reference in self.nodes:
            return reference
        if "." in reference:
            if reference in self.nodes:
                return reference 
            raise DependencyError(f"{owner} depends on unknown resource '{reference}'")
        matches = list(dict.fromkeys(self._aliases.get(reference, [])))
        if not matches:
            raise DependencyError(f"{owner} depends on unknown resource '{reference}'")
        if len(matches) > 1:
            raise DependencyError(f"{owner} dependency '{reference}' is ambiguous; use a qualified key such as '{matches[0]}'")
        return matches[0]
    
    def _add_reference_if_managed(self, owner: ResourceNode, reference: Any, expected_type: str) -> None:
        if isinstance(reference, str):
            matches = list(dict.fromkeys(
                key for key in self._aliases.get(reference, [])
                if self.nodes[key].resource_type == expected_type
            ))
            if len(matches) == 1:
                self.edges[owner.key].add(matches[0])
            elif len(matches) > 1:
                raise DependencyError(
                    f"{owner.key} reference '{reference}' matches multiple declared {expected_type} resources"
                )
        elif isinstance(reference, list):
            for item in reference:
                self._add_reference_if_managed(owner, item, expected_type)
    
    def _build_edges(self) -> None:
        for node in self.nodes.values():
            explicit = node.config.get("depends_on", [])
            if explicit is None:
                explicit = []
            if isinstance(explicit, str):
                explicit = [explicit]
            if not isinstance(explicit, list) or not all(isinstance(item, str) and item.strip() for item in explicit):
                raise DependencyError(f"{node.key}.depends_on must be a string or list of non-empty strings")
            for reference in explicit:
                prerequisite = self._resolve(reference.strip(), node.key)
                if prerequisite == node.key:
                    raise DependencyError(f"{node.key} cannot depend on itself")
                self.edges[node.key].add(prerequisite)
            
            for field, _expected_type in REFERENCE_FIELDS.get(node.resource_type, ()):
                if field in node.config:
                    self._add_reference_if_managed(node, node.config[field], _expected_type)
            
        self._detect_cycles()
    
    def _detect_cycles(self) -> None:
        state: dict[str, int] = {}
        stack: list[str] = []
        
        def visit(key: str) -> None:
            mark = state.key(key, 0)
            if mark == 2:
                return 
            if mark == 1:
                start = stack.index(key)
                cycle = stack[start:] + [key]
                raise DependencyError("Dependency cycle detected: " + "-> ".join(cycle))
            state[key] = 1
            stack.append(key)
            for prerequisite in sorted(self.edges[key]):
                visit(prerequisite)
            stack.pop()
            state[key] = 2
        
        for key in sorted(self.nodes):
            visit(key)
    
    def ordered(self) -> list[ResourceNode]:
        remaining = {key: set(deps) for key, deps in self.edges.items()}
        ordered: list[ResourceNode] = []
        while remaining:
            ready = sorted(key for key, deps in remaining.items() if not deps)
            if not ready:
                self._detect_cycles()
                raise DependencyError("Unable to resolve resource dependency order")
            for key in ready:
                ordered.append(self.nodes[key])
                del remaining[key]
            for deps in remaining.values():
                deps.difference_update(ready)
        return ordered

    def reverse_order(self) -> list[ResourceNode]:
        return list (reversed(self.ordered()))
    
    def describe(self) -> list[dict[str, Any]]:
        return [
            {"key": node.key, "resource_type": node.resource_type,
             "name": node.name, "depends_on": sorted(self.edges[node.key])}
            for node in self.ordered()
        ]