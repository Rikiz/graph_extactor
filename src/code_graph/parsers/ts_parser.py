from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..models import FrontendUrlRecord
from ..utils import clean_path, maybe_url, normalize_method, normalize_path

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
STRING_ASSIGN_RE = re.compile(r"\b(?:const|let|var)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<expr>`[^`]*`|\"[^\"]*\"|'[^']*')\s*;", re.MULTILINE)
OBJECT_ASSIGN_RE = re.compile(r"\b(?:const|let|var)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{(?P<body>.*?)\}\s*;", re.MULTILINE | re.DOTALL)
FUNCTION_RETURN_RE = re.compile(
    r"\bfunction\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\([^)]*\)\s*\{\s*return\s+(?P<expr>.+?)\s*;\s*\}",
    re.MULTILINE | re.DOTALL,
)
ARROW_BLOCK_RETURN_RE = re.compile(
    r"\b(?:const|let|var)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*\([^)]*\)\s*=>\s*\{\s*return\s+(?P<expr>.+?)\s*;\s*\}",
    re.MULTILINE | re.DOTALL,
)
ARROW_EXPR_RETURN_RE = re.compile(
    r"\b(?:const|let|var)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*\([^)]*\)\s*=>\s*(?P<expr>[^;]+);",
    re.MULTILINE | re.DOTALL,
)
METHOD_CALL_RE = re.compile(
    r"(?P<callee>[A-Za-z_$][A-Za-z0-9_$.]*)\.(?P<method>get|post|put|delete|patch|options|head)\(\s*(?P<arg>`[^`]*`|\"[^\"]*\"|'[^']*'|[A-Za-z_][A-Za-z0-9_]*\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)
FETCH_CALL_RE = re.compile(
    r"\bfetch\(\s*(?P<arg>`[^`]*`|\"[^\"]*\"|'[^']*'|[A-Za-z_][A-Za-z0-9_]*\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)\s*(?:,\s*(?P<config>\{.*?\}))?\s*\)",
    re.MULTILINE | re.DOTALL,
)
OBJECT_CALL_RE = re.compile(r"(?P<callee>axios|request)\(\s*\{(?P<body>.*?)\}\s*\)", re.MULTILINE | re.DOTALL)
CONFIG_CALL_RE = re.compile(r"(?P<callee>axios|request)\(\s*(?P<arg>[A-Za-z_][A-Za-z0-9_]*)\s*\)", re.MULTILINE)


def _strip_wrapping_quotes(expr: str) -> str:
    expr = expr.strip()
    if len(expr) >= 2 and expr[0] == expr[-1] and expr[0] in {'"', "'", "`"}:
        return expr[1:-1]
    return expr


def _extract_object_props(body: str) -> Dict[str, str]:
    props: Dict[str, str] = {}
    for match in re.finditer(r"\b(?P<key>url|method)\s*:\s*(?P<value>`[^`]*`|\"[^\"]*\"|'[^']*'|[A-Za-z_][A-Za-z0-9_]*\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)", body):
        props[match.group("key")] = match.group("value").strip()
    for match in re.finditer(r"(?<!:)\b(?P<key>url|method)\b(?=\s*(?:,|$))", body):
        props.setdefault(match.group("key"), match.group("key"))
    return props


def _collect_symbols(source: str) -> Tuple[Dict[str, str], Dict[str, Dict[str, str]], Dict[str, str]]:
    string_symbols = {match.group("name"): match.group("expr") for match in STRING_ASSIGN_RE.finditer(source)}
    object_symbols = {match.group("name"): _extract_object_props(match.group("body")) for match in OBJECT_ASSIGN_RE.finditer(source)}
    function_symbols: Dict[str, str] = {}

    for match in FUNCTION_RETURN_RE.finditer(source):
        function_symbols[match.group("name")] = match.group("expr").strip()

    for match in ARROW_BLOCK_RETURN_RE.finditer(source):
        function_symbols[match.group("name")] = match.group("expr").strip()

    for match in ARROW_EXPR_RETURN_RE.finditer(source):
        function_symbols[match.group("name")] = match.group("expr").strip()

    return string_symbols, object_symbols, function_symbols


def _resolve_object_url_and_method(
    props: Dict[str, str],
    string_symbols: Dict[str, str],
    function_symbols: Dict[str, str],
) -> Tuple[Optional[str], Optional[str]]:
    url_expr = props.get("url")
    method_expr = props.get("method")
    resolved_url = _resolve_expr(url_expr, string_symbols, function_symbols) if url_expr else None
    resolved_method = _resolve_expr(method_expr, string_symbols, function_symbols) if method_expr else None
    if resolved_method is None and method_expr:
        resolved_method = _strip_wrapping_quotes(method_expr)
    return resolved_url, resolved_method


def _resolve_template(expr: str, string_symbols: Dict[str, str], function_symbols: Dict[str, str], depth: int) -> Optional[str]:
    inner = _strip_wrapping_quotes(expr)

    def replacer(match: re.Match) -> str:
        token = match.group(1).strip()
        resolved = _resolve_expr(token, string_symbols, function_symbols, depth + 1)
        if resolved and maybe_url(resolved):
            return clean_path(resolved)
        return "{var}"

    return re.sub(r"\$\{([^}]+)\}", replacer, inner)


def _resolve_concat(expr: str, string_symbols: Dict[str, str], function_symbols: Dict[str, str], depth: int) -> Optional[str]:
    parts = [item.strip() for item in re.split(r"\s*\+\s*", expr)]
    if len(parts) <= 1:
        return None
    resolved_parts: List[str] = []
    for part in parts:
        resolved = _resolve_expr(part, string_symbols, function_symbols, depth + 1)
        if resolved is None:
            resolved_parts.append("{var}")
        else:
            resolved_parts.append(_strip_wrapping_quotes(resolved))
    return "".join(resolved_parts)


def _resolve_expr(expr: str, string_symbols: Dict[str, str], function_symbols: Dict[str, str], depth: int = 0) -> Optional[str]:
    if depth > 4:
        return None
    expr = expr.strip()
    if not expr:
        return None
    if expr.startswith(("'", '"')):
        return _strip_wrapping_quotes(expr)
    if expr.startswith("`") and expr.endswith("`"):
        return _resolve_template(expr, string_symbols, function_symbols, depth)
    concat = _resolve_concat(expr, string_symbols, function_symbols, depth)
    if concat is not None:
        return concat
    call_match = re.match(r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)\([^)]*\)$", expr)
    if call_match and call_match.group("name") in function_symbols:
        return _resolve_expr(function_symbols[call_match.group("name")], string_symbols, function_symbols, depth + 1)
    if IDENTIFIER_RE.match(expr):
        if expr in string_symbols:
            return _resolve_expr(string_symbols[expr], string_symbols, function_symbols, depth + 1)
        return None
    return None


def _current_function_name(source: str, index: int) -> Optional[str]:
    snippet = source[:index]
    function_matches = list(re.finditer(r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", snippet))
    arrow_matches = list(re.finditer(r"\b(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\([^)]*\)\s*=>", snippet))
    last_match = None
    for match in function_matches + arrow_matches:
        if last_match is None or match.start() > last_match.start():
            last_match = match
    return last_match.group(1) if last_match else None


def _make_record(
    repo: str,
    file_path: str,
    raw_url: str,
    http_method: Optional[str],
    call_name: str,
    source: str,
    match_index: int,
) -> Optional[FrontendUrlRecord]:
    if not raw_url:
        return None
    cleaned_raw = clean_path(raw_url)
    if not cleaned_raw.startswith("/"):
        return None
    return FrontendUrlRecord(
        repo=repo,
        raw_url=raw_url,
        normalized_url=normalize_path(raw_url),
        http_method=normalize_method(http_method),
        call_name=call_name,
        file_path=file_path,
        function_name=_current_function_name(source, match_index),
        source_line=source[:match_index].count("\n") + 1,
    )


def parse_typescript_source(source: str, file_path: str, repo: str) -> List[FrontendUrlRecord]:
    string_symbols, object_symbols, function_symbols = _collect_symbols(source)
    records: List[FrontendUrlRecord] = []

    for match in METHOD_CALL_RE.finditer(source):
        resolved = _resolve_expr(match.group("arg"), string_symbols, function_symbols)
        if not maybe_url(resolved):
            continue
        record = _make_record(repo, file_path, resolved or "", match.group("method"), match.group("callee"), source, match.start())
        if record:
            records.append(record)

    for match in FETCH_CALL_RE.finditer(source):
        resolved = _resolve_expr(match.group("arg"), string_symbols, function_symbols)
        if not maybe_url(resolved):
            continue
        method = None
        config = match.group("config") or ""
        method_match = re.search(r"\bmethod\s*:\s*('|\")(?P<method>[A-Za-z]+)\1", config)
        if method_match:
            method = method_match.group("method")
        record = _make_record(repo, file_path, resolved or "", method, "fetch", source, match.start())
        if record:
            records.append(record)

    for match in OBJECT_CALL_RE.finditer(source):
        props = _extract_object_props(match.group("body"))
        resolved, method = _resolve_object_url_and_method(props, string_symbols, function_symbols)
        if not maybe_url(resolved):
            continue
        record = _make_record(repo, file_path, resolved or "", method, match.group("callee"), source, match.start())
        if record:
            records.append(record)

    for match in CONFIG_CALL_RE.finditer(source):
        props = object_symbols.get(match.group("arg"))
        if not props:
            continue
        resolved, method = _resolve_object_url_and_method(props, string_symbols, function_symbols)
        if not maybe_url(resolved):
            continue
        record = _make_record(repo, file_path, resolved or "", method, match.group("callee"), source, match.start())
        if record:
            records.append(record)

    deduped = {(record.raw_url, record.file_path, record.repo): record for record in records}
    return list(deduped.values())


def parse_typescript_file(path: Path, repo: str) -> List[FrontendUrlRecord]:
    return parse_typescript_source(path.read_text(encoding="utf-8"), str(path), repo)
