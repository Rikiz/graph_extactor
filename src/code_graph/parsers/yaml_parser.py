from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlsplit

import yaml

from ..models import GatewayRouteRecord
from ..utils import HTTP_METHODS_LOWER, join_paths, normalize_method


def _load_spec(path: Path) -> Dict:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return yaml.safe_load(text) or {}


def _extract_base_path(doc: Dict) -> str:
    if str(doc.get("swagger", "")).startswith("2"):
        return doc.get("basePath") or ""
    if str(doc.get("openapi", "")).startswith("3"):
        for server in doc.get("servers", []) or []:
            url = server.get("url")
            if not url:
                continue
            split = urlsplit(url)
            return split.path or url
    return ""


def parse_gateway_spec_source(doc: Dict, file_path: str, repo: str) -> List[GatewayRouteRecord]:
    base_path = _extract_base_path(doc)
    spec_title = ((doc.get("info") or {}).get("title")) if isinstance(doc.get("info"), dict) else None
    records: List[GatewayRouteRecord] = []
    for path_key, path_item in (doc.get("paths") or {}).items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS_LOWER:
                continue
            records.append(
                GatewayRouteRecord(
                    repo=repo,
                    method=normalize_method(method) or method.upper(),
                    full_path=join_paths(base_path, path_key),
                    base_path=base_path or None,
                    spec_title=spec_title,
                    file_path=file_path,
                    source_line=None,
                )
            )
    return records


def parse_gateway_spec_file(path: Path, repo: str) -> List[GatewayRouteRecord]:
    return parse_gateway_spec_source(_load_spec(path), str(path), repo)
