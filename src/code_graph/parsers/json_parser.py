from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ..models import MappingRuleRecord
from ..utils import clean_path, normalize_method


def _walk_json(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_json(item)


def parse_mapping_json_source(payload: Any, file_path: str, repo: str) -> List[MappingRuleRecord]:
    records: List[MappingRuleRecord] = []
    for obj in _walk_json(payload):
        if not isinstance(obj, dict) or "uri" not in obj:
            continue
        uri = obj.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            continue
        method = normalize_method(obj.get("method")) or "ANY"
        target_uri = obj.get("targetUri")
        target_service = obj.get("targetService")
        records.append(
            MappingRuleRecord(
                repo=repo,
                uri=clean_path(uri),
                method=method,
                target_uri=clean_path(target_uri) if isinstance(target_uri, str) and target_uri.strip() else None,
                target_service=target_service if isinstance(target_service, str) else None,
                file_path=file_path,
                source_line=None,
            )
        )
    return records


def parse_mapping_json_file(path: Path, repo: str) -> List[MappingRuleRecord]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return parse_mapping_json_source(payload, str(path), repo)
