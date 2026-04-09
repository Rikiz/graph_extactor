from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Sequence, Set
from urllib.parse import urlsplit

from .config import IGNORED_DIRS

HTTP_METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"}
HTTP_METHODS_LOWER = {method.lower() for method in HTTP_METHODS}
VARIABLE_PATTERNS = [
    re.compile(r"\$\{[^}]+\}"),
    re.compile(r"\{[^}]+\}"),
    re.compile(r":[A-Za-z_][A-Za-z0-9_]*"),
]


def scan_files(root: Path, suffixes: Sequence[str]) -> List[Path]:
    results: List[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in suffixes:
            results.append(path)
    return sorted(results)


def normalize_method(method: Optional[str]) -> Optional[str]:
    if method is None:
        return None
    method = str(method).strip().upper()
    return method or None


def clean_path(path: Optional[str], replace_variables: bool = False) -> str:
    if not path:
        return "/"
    value = str(path).strip()
    if not value:
        return "/"
    if value.startswith(("http://", "https://")):
        split = urlsplit(value)
        value = split.path or "/"
    else:
        split = urlsplit(value)
        value = split.path or value
    value = value.split("?", 1)[0].split("#", 1)[0]
    value = value.strip()
    if not value.startswith("/"):
        value = "/" + value.lstrip("/")
    value = re.sub(r"/{2,}", "/", value)
    if replace_variables:
        for pattern in VARIABLE_PATTERNS:
            value = pattern.sub("{var}", value)
        value = re.sub(r"\{[^}:]+:[^}]+\}", "{var}", value)
    if value != "/" and value.endswith("/"):
        value = value[:-1]
    return value.lower() or "/"


def normalize_path(path: Optional[str]) -> str:
    return clean_path(path, replace_variables=True)


def join_paths(*parts: Optional[str]) -> str:
    cleaned = []
    for part in parts:
        if not part or part == "/":
            continue
        cleaned.append(str(part).strip("/"))
    if not cleaned:
        return "/"
    return clean_path("/" + "/".join(cleaned))


def prefix_stripped_candidates(path: Optional[str], max_prefix_segments: int = 2) -> Set[str]:
    normalized = normalize_path(path)
    segments = [segment for segment in normalized.split("/") if segment]
    variants = {normalized}
    for prefix_count in range(1, min(max_prefix_segments, len(segments)) + 1):
        variant = "/" + "/".join(segments[prefix_count:])
        variants.add(variant if variant != "" else "/")
    return {clean_path(item, replace_variables=False) for item in variants}


def static_segments(path: Optional[str]) -> List[str]:
    normalized = normalize_path(path)
    return [segment for segment in normalized.split("/") if segment and segment != "{var}"]


def candidate_path_match(source_path: Optional[str], target_path: Optional[str]) -> bool:
    source_segments = static_segments(source_path)
    target_segments = static_segments(target_path)
    if source_segments != target_segments:
        return False
    source_len = len([segment for segment in normalize_path(source_path).split("/") if segment])
    target_len = len([segment for segment in normalize_path(target_path).split("/") if segment])
    return abs(source_len - target_len) <= 1


def extract_string_literals(value: str) -> List[str]:
    literals = []
    for match in re.finditer(r'"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\'\\]*(?:\\.[^\'\\]*)*)\'', value, re.DOTALL):
        literals.append(next(group for group in match.groups() if group is not None))
    return literals


def maybe_url(value: Optional[str]) -> bool:
    if not value:
        return False
    value = value.strip()
    return value.startswith(("/", "http://", "https://", "`/", "`http://", "`https://", "\"/", "'/"))


def repository_suffixes(repo_type: str) -> Sequence[str]:
    if repo_type == "backend":
        return (".java",)
    if repo_type == "gateway":
        return (".yaml", ".yml", ".json")
    if repo_type == "frontend":
        return (".ts", ".tsx", ".json")
    raise ValueError(f"Unsupported repo_type: {repo_type}")


def method_compatible(left: Optional[str], right: Optional[str], allow_any: bool = True) -> bool:
    left_norm = normalize_method(left)
    right_norm = normalize_method(right)
    if left_norm == right_norm and left_norm is not None:
        return True
    if allow_any and (left_norm in {None, "ANY"} or right_norm in {None, "ANY"}):
        return True
    return False
