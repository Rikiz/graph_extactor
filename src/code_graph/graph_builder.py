from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Protocol, Sequence, Union

from .config import ALLOWED_REPOS
from .models import DefinesRelation, EntityRecord, FileRecord, NodeRecord, dedupe_records
from .neo4j_writer import Neo4jWriter
from .parsers import parse_gateway_spec_file, parse_java_file, parse_mapping_json_file, parse_typescript_file
from .utils import repository_suffixes, scan_files


class GraphWriter(Protocol):
    def ensure_constraints(self) -> None:
        ...

    def upsert_nodes(self, records: Sequence[NodeRecord]) -> None:
        ...

    def write_defines_relations(self, relations: Sequence[DefinesRelation]) -> None:
        ...


def _validate_repo(repo_name: str, repo_type: str) -> None:
    if repo_name not in ALLOWED_REPOS:
        raise ValueError(f"Unsupported repo_name: {repo_name}")
    if repo_type not in ALLOWED_REPOS:
        raise ValueError(f"Unsupported repo_type: {repo_type}")
    if repo_name != repo_type:
        raise ValueError("repo_name and repo_type must match to keep repo isolation unambiguous")


def _parse_file(repo_type: str, path: Path, repo_name: str) -> List[EntityRecord]:
    suffix = path.suffix.lower()
    if repo_type == "backend" and suffix == ".java":
        return parse_java_file(path, repo_name)
    if repo_type == "gateway" and suffix in {".yaml", ".yml", ".json"}:
        return parse_gateway_spec_file(path, repo_name)
    if repo_type == "frontend" and suffix in {".ts", ".tsx"}:
        return parse_typescript_file(path, repo_name)
    if repo_type == "frontend" and suffix == ".json":
        return parse_mapping_json_file(path, repo_name)
    return []


def build_repo_graph(
    repo_name: str,
    repo_path: Union[str, Path],
    repo_type: str,
    writer: Optional[GraphWriter] = None,
) -> Dict[str, int]:
    _validate_repo(repo_name, repo_type)
    repo_root = Path(repo_path)
    if not repo_root.exists():
        raise FileNotFoundError(f"Repository path does not exist: {repo_root}")

    graph_writer = writer or Neo4jWriter.from_env()
    owns_writer = writer is None
    try:
        graph_writer.ensure_constraints()

        files = scan_files(repo_root, repository_suffixes(repo_type))
        file_records = [
            FileRecord(repo=repo_name, file_path=str(path), file_type=path.suffix.lower().lstrip(".")) for path in files
        ]
        entity_records: List[EntityRecord] = []
        defines_relations: List[DefinesRelation] = []

        for path, file_record in zip(files, file_records):
            parsed = _parse_file(repo_type, path, repo_name)
            entity_records.extend(parsed)
            defines_relations.extend(DefinesRelation(file_record=file_record, target_record=record) for record in parsed)

        deduped_nodes = dedupe_records([*file_records, *entity_records])
        graph_writer.upsert_nodes(deduped_nodes)
        graph_writer.write_defines_relations(defines_relations)

        deduped_entity_records = [record for record in deduped_nodes if record.LABEL != "File"]
        summary = {
            "files_scanned": len(files),
            "file_nodes": len(file_records),
            "entity_nodes": len(deduped_entity_records),
            "defines_relations": len(defines_relations),
        }
        for label in ("BackendApi", "GatewayRoute", "FrontendUrl", "MappingRule"):
            summary[label] = sum(1 for record in deduped_entity_records if record.LABEL == label)
        return summary
    finally:
        if owns_writer:
            close = getattr(graph_writer, "close", None)
            if callable(close):
                close()
