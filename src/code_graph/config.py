from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Set

ALLOWED_REPOS: Set[str] = {"backend", "gateway", "frontend"}
IGNORED_DIRS = {".git", "node_modules", "dist", "build", "target", "coverage", "__pycache__"}
GROUP_REGISTRY_FILENAME = ".repo_groups.json"
ENV_FILENAME = ".env"


def _strip_wrapping_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def parse_dotenv(dotenv_path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        values[key] = _strip_wrapping_quotes(value.strip())
    return values


def find_dotenv(start_dir: Optional[Path] = None) -> Optional[Path]:
    current = (start_dir or Path.cwd()).resolve()
    for candidate_dir in [current, *current.parents]:
        candidate = candidate_dir / ENV_FILENAME
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def load_runtime_env(env_file: Optional[Path] = None, override: bool = False) -> Optional[Path]:
    dotenv_path = env_file or find_dotenv()
    if dotenv_path is None:
        return None
    for key, value in parse_dotenv(dotenv_path).items():
        if override or key not in os.environ:
            os.environ[key] = value
    return dotenv_path


@dataclass(frozen=True)
class Neo4jConfig:
    uri: str
    user: str
    password: str
    database: str = "neo4j"

    @classmethod
    def from_env(cls, env_file: Optional[Path] = None) -> "Neo4jConfig":
        load_runtime_env(env_file=env_file)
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
