from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Iterable, Optional

from .app import CodeGraphApplication
from .config import load_runtime_env
from .graph_builder import build_repo_graph
from .repo_manager import RepoManager

LOGGER = logging.getLogger("code_graph")


def _json_print(payload: object) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def _split_repos(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build code graphs in Neo4j and analyze cross-repo links.")
    parser.add_argument("--registry-path", type=Path, default=None, help="Optional path for repo group registry JSON.")
    parser.add_argument("--env-file", type=Path, default=None, help="Optional .env file path. Defaults to searching current directory and parents.")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"], help="Logging level.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_repo_parser = subparsers.add_parser("build-repo", help="Build a single repository graph.")
    build_repo_parser.add_argument("--repo-name", required=True, choices=["backend", "gateway", "frontend"])
    build_repo_parser.add_argument("--repo-type", required=True, choices=["backend", "gateway", "frontend"])
    build_repo_parser.add_argument("--repo-path", required=True, type=Path)

    create_group_parser = subparsers.add_parser("create-group", help="Create or update a repo group.")
    create_group_parser.add_argument("--name", required=True)
    create_group_parser.add_argument("--repos", required=True, help="Comma-separated repo names, e.g. frontend,gateway,backend")

    analyze_group_parser = subparsers.add_parser("analyze-group", help="Analyze cross-repo relationships for a group.")
    analyze_group_parser.add_argument("--name", required=True)

    build_all_parser = subparsers.add_parser("build-all", help="Build all three repos and analyze them as one group.")
    build_all_parser.add_argument("--backend-repo-path", required=True, type=Path)
    build_all_parser.add_argument("--gateway-repo-path", required=True, type=Path)
    build_all_parser.add_argument("--frontend-repo-path", required=True, type=Path)
    build_all_parser.add_argument("--group-name", default="default_group")

    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(levelname)s %(name)s - %(message)s")
    load_runtime_env(env_file=args.env_file)

    if args.command == "build-repo":
        result = build_repo_graph(args.repo_name, args.repo_path, args.repo_type)
        _json_print(result)
        return 0

    manager = RepoManager(registry_path=args.registry_path)
    if args.command == "create-group":
        repos = _split_repos(args.repos)
        manager.create_group(args.name, repos)
        _json_print({"group": args.name, "repos": repos, "status": "created"})
        return 0

    if args.command == "analyze-group":
        result = manager.analyze_group(args.name)
        _json_print(result)
        return 0

    if args.command == "build-all":
        with CodeGraphApplication(registry_path=args.registry_path, env_file=args.env_file) as app:
            result = app.build_and_analyze(
                backend_repo_path=args.backend_repo_path,
                gateway_repo_path=args.gateway_repo_path,
                frontend_repo_path=args.frontend_repo_path,
                group_name=args.group_name,
            )
        _json_print(result)
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
