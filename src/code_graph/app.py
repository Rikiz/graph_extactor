from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from .config import load_runtime_env
from .graph_builder import build_repo_graph
from .neo4j_writer import Neo4jWriter
from .repo_manager import RepoManager


class CodeGraphApplication:
    """High-level application service for multi-repo graph construction."""

    def __init__(self, writer=None, registry_path: Optional[Path] = None, env_file: Optional[Path] = None) -> None:
        self._owns_writer = writer is None
        self.env_file = env_file
        load_runtime_env(env_file=env_file)
        self.writer = writer or Neo4jWriter.from_env(env_file=env_file)
        self.registry_path = registry_path

    def close(self) -> None:
        close = getattr(self.writer, "close", None)
        if self._owns_writer and callable(close):
            close()

    def __enter__(self) -> "CodeGraphApplication":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def build_repo(self, repo_name: str, repo_path: str | Path, repo_type: str) -> Dict[str, int]:
        return build_repo_graph(repo_name, repo_path, repo_type, writer=self.writer)

    def create_group(self, name: str, repos: list[str]) -> None:
        RepoManager(writer=self.writer, registry_path=self.registry_path).create_group(name, repos)

    def analyze_group(self, name: str) -> Dict[str, object]:
        return RepoManager(writer=self.writer, registry_path=self.registry_path).analyze_group(name)

    def build_and_analyze(
        self,
        backend_repo_path: str | Path,
        gateway_repo_path: str | Path,
        frontend_repo_path: str | Path,
        group_name: str = "default_group",
    ) -> Dict[str, object]:
        results = {
            "backend": self.build_repo("backend", backend_repo_path, "backend"),
            "gateway": self.build_repo("gateway", gateway_repo_path, "gateway"),
            "frontend": self.build_repo("frontend", frontend_repo_path, "frontend"),
        }
        self.create_group(group_name, ["frontend", "gateway", "backend"])
        results["analysis"] = self.analyze_group(group_name)
        return results
