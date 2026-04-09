from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Set

ALLOWED_REPOS: Set[str] = {"backend", "gateway", "frontend"}
IGNORED_DIRS = {".git", "node_modules", "dist", "build", "target", "coverage", "__pycache__"}
GROUP_REGISTRY_FILENAME = ".repo_groups.json"


@dataclass(frozen=True)
class Neo4jConfig:
    uri: str
    user: str
    password: str
    database: str = "neo4j"

    @classmethod
    def from_env(cls) -> "Neo4jConfig":
        uri = os.getenv("NEO4J_URI")
        user = os.getenv("NEO4J_USER")
        password = os.getenv("NEO4J_PASSWORD")
        database = os.getenv("NEO4J_DATABASE", "neo4j")
        missing = [name for name, value in [("NEO4J_URI", uri), ("NEO4J_USER", user), ("NEO4J_PASSWORD", password)] if not value]
        if missing:
            raise ValueError("Missing Neo4j settings: %s" % ", ".join(missing))
        return cls(uri=uri, user=user, password=password, database=database)


def default_group_registry_path(base_dir: Optional[Path] = None) -> Path:
    root = base_dir or Path.cwd()
    return root / GROUP_REGISTRY_FILENAME
