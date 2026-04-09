from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .config import ALLOWED_REPOS, default_group_registry_path
from .matcher import (
    derive_frontend_to_gateway,
    match_frontend_to_gateway,
    match_frontend_to_mapping,
    match_gateway_to_backend,
    match_mapping_to_gateway,
    merge_relations,
)
from .neo4j_writer import Neo4jWriter


class RepoManager:
    def __init__(self, writer=None, registry_path: Optional[Path] = None) -> None:
        self.writer = writer
        self.registry_path = registry_path or default_group_registry_path()

    def _load_registry(self) -> Dict[str, Dict[str, List[str]]]:
        if not self.registry_path.exists():
            return {}
        return json.loads(self.registry_path.read_text(encoding="utf-8"))

    def _save_registry(self, payload: Dict[str, Dict[str, List[str]]]) -> None:
        self.registry_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def create_group(self, name: str, repos: List[str]) -> None:
        invalid = [repo for repo in repos if repo not in ALLOWED_REPOS]
        if invalid:
            raise ValueError(f"Unsupported repos in group: {', '.join(invalid)}")
        registry = self._load_registry()
        registry[name] = {"repos": repos}
        self._save_registry(registry)

    def analyze_group(self, name: str):
        writer = self.writer or Neo4jWriter.from_env()
        owns_writer = self.writer is None
        try:
            registry = self._load_registry()
            if name not in registry:
                raise KeyError(f"Unknown group: {name}")
            repos = registry[name]["repos"]
            invalid = [repo for repo in repos if repo not in ALLOWED_REPOS]
            if invalid:
                raise ValueError(f"Group {name} contains unsupported repos: {', '.join(invalid)}")

            frontend_urls = writer.load_nodes("FrontendUrl", "frontend") if "frontend" in repos else []
            mapping_rules = writer.load_nodes("MappingRule", "frontend") if "frontend" in repos else []
            gateway_routes = writer.load_nodes("GatewayRoute", "gateway") if "gateway" in repos else []
            backend_apis = writer.load_nodes("BackendApi", "backend") if "backend" in repos else []

            uses_mapping = match_frontend_to_mapping(frontend_urls, mapping_rules)
            mapping_to_gateway = match_mapping_to_gateway(mapping_rules, gateway_routes)
            direct_calls = match_frontend_to_gateway(frontend_urls, gateway_routes)
            derived_calls = derive_frontend_to_gateway(uses_mapping, mapping_to_gateway)
            routes_to = match_gateway_to_backend(gateway_routes, backend_apis)
            all_relations = merge_relations(uses_mapping, mapping_to_gateway, direct_calls, derived_calls, routes_to)

            writer.write_match_relations(all_relations)
            return {
                "group": name,
                "repos": repos,
                "relations_created": len(all_relations),
                "uses_mapping": len(uses_mapping),
                "maps_to": len(mapping_to_gateway),
                "calls": len(merge_relations(direct_calls, derived_calls)),
                "routes_to": len(routes_to),
            }
        finally:
            if owns_writer:
                close = getattr(writer, "close", None)
                if callable(close):
                    close()


def create_group(name: str, repos: List[str], registry_path: Optional[Path] = None) -> None:
    RepoManager(registry_path=registry_path).create_group(name, repos)


def analyze_group(name: str, writer=None, registry_path: Optional[Path] = None):
    return RepoManager(writer=writer, registry_path=registry_path).analyze_group(name)
