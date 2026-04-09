from __future__ import annotations

import re
from pathlib import Path
from typing import List, Sequence, Tuple

from ..models import BackendApiRecord
from ..utils import clean_path, extract_string_literals, join_paths, normalize_method

CLASS_RE = re.compile(r"\bclass\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)")
METHOD_RE = re.compile(
    r"(?:public|protected|private)\s+(?:static\s+)?(?:final\s+)?[\w<>\[\], ?]+\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\([^;{]*\)\s*(?:throws [^{]+)?\{?"
)
ANNOTATION_RE = re.compile(r"@(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:\((?P<args>.*?)\))?(?=\s*@|$)", re.DOTALL)
HTTP_ANNOTATION_MAP = {
    "GetMapping": ["GET"],
    "PostMapping": ["POST"],
    "PutMapping": ["PUT"],
    "DeleteMapping": ["DELETE"],
    "PatchMapping": ["PATCH"],
}


def _parse_annotations(block: Sequence[str]) -> List[Tuple[str, str]]:
    text = " ".join(line.strip() for line in block)
    return [(match.group("name"), (match.group("args") or "").strip()) for match in ANNOTATION_RE.finditer(text)]


def _annotation_paths(args: str) -> List[str]:
    if not args:
        return [""]
    for field_name in ("path", "value"):
        field_match = re.search(rf"\b{field_name}\s*=\s*(\{{.*?\}}|\".*?\"|\'.*?\')", args, re.DOTALL)
        if field_match:
            literals = extract_string_literals(field_match.group(1))
            return [clean_path(item) for item in literals] or [""]
    if args.lstrip().startswith(("{", '"', "'")):
        literals = extract_string_literals(args)
        return [clean_path(item) for item in literals] or [""]
    return [""]


def _annotation_methods(annotation_name: str, args: str) -> List[str]:
    inferred = HTTP_ANNOTATION_MAP.get(annotation_name)
    if inferred:
        return inferred
    if annotation_name != "RequestMapping":
        return []
    method_match = re.search(r"\bmethod\s*=\s*(\{.*?\}|[^,)]+)", args, re.DOTALL)
    if not method_match:
        return []
    methods = re.findall(r"RequestMethod\.([A-Z]+)", method_match.group(1))
    return [normalize_method(item) for item in methods if normalize_method(item)]


def _extract_class_request_paths(annotations: Sequence[Tuple[str, str]]) -> List[str]:
    for name, args in annotations:
        if name == "RequestMapping":
            return _annotation_paths(args)
    return [""]


def _extract_method_mappings(annotations: Sequence[Tuple[str, str]]) -> List[Tuple[str, str]]:
    mappings: List[Tuple[str, str]] = []
    for name, args in annotations:
        methods = _annotation_methods(name, args)
        if not methods:
            continue
        paths = _annotation_paths(args)
        for method in methods:
            for path in paths:
                mappings.append((method, path))
    return mappings


def parse_java_source(source: str, file_path: str, repo: str) -> List[BackendApiRecord]:
    records: List[BackendApiRecord] = []
    pending_annotations: List[str] = []
    brace_depth = 0
    controller_context = None

    for line_number, raw_line in enumerate(source.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("@") or (pending_annotations and pending_annotations[-1].count("(") > pending_annotations[-1].count(")")):
            pending_annotations.append(line)
        else:
            class_match = CLASS_RE.search(line)
            if class_match:
                annotations = _parse_annotations(pending_annotations)
                is_controller = any(name in {"RestController", "Controller"} for name, _ in annotations)
                if is_controller:
                    controller_context = {
                        "name": class_match.group("name"),
                        "class_paths": _extract_class_request_paths(annotations),
                        "depth": brace_depth + line.count("{") - line.count("}"),
                    }
                pending_annotations = []
            elif controller_context:
                method_match = METHOD_RE.search(line)
                if method_match and pending_annotations:
                    annotations = _parse_annotations(pending_annotations)
                    mappings = _extract_method_mappings(annotations)
                    for http_method, method_path in mappings:
                        for class_path in controller_context["class_paths"]:
                            records.append(
                                BackendApiRecord(
                                    repo=repo,
                                    method=http_method,
                                    full_path=join_paths(class_path, method_path),
                                    class_path=clean_path(class_path) if class_path else "/",
                                    method_path=clean_path(method_path) if method_path else "/",
                                    controller_class=controller_context["name"],
                                    handler_method=method_match.group("name"),
                                    file_path=file_path,
                                    source_line=line_number,
                                )
                            )
                    pending_annotations = []
                elif pending_annotations and not line.startswith("@"):
                    pending_annotations = []

        brace_depth += raw_line.count("{") - raw_line.count("}")
        if controller_context and brace_depth < controller_context["depth"]:
            controller_context = None
            pending_annotations = []

    return records


def parse_java_file(path: Path, repo: str) -> List[BackendApiRecord]:
    return parse_java_source(path.read_text(encoding="utf-8"), str(path), repo)
