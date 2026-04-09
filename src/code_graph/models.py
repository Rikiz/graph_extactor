from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, ClassVar, Dict, Iterable, Optional, Tuple, Type, TypeVar, Union


@dataclass(frozen=True)
class NodeRecord:
    LABEL: ClassVar[str] = ""
    UNIQUE_FIELDS: ClassVar[Tuple[str, ...]] = tuple()

    def unique_key(self) -> Dict[str, Any]:
        return {name: getattr(self, name) for name in self.UNIQUE_FIELDS}

    def properties(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, props: Dict[str, Any]) -> "NodeRecord":
        allowed = {f.name for f in fields(cls)}
        filtered = {key: value for key, value in props.items() if key in allowed}
        return cls(**filtered)  # type: ignore[arg-type]


@dataclass(frozen=True)
class FileRecord(NodeRecord):
    LABEL: ClassVar[str] = "File"
    UNIQUE_FIELDS: ClassVar[Tuple[str, ...]] = ("file_path", "repo")

    repo: str
    file_path: str
    file_type: str


@dataclass(frozen=True)
class BackendApiRecord(NodeRecord):
    LABEL: ClassVar[str] = "BackendApi"
    UNIQUE_FIELDS: ClassVar[Tuple[str, ...]] = ("method", "full_path", "repo")

    repo: str
    method: str
    full_path: str
    class_path: Optional[str]
    method_path: Optional[str]
    controller_class: str
    handler_method: str
    file_path: str
    source_line: Optional[int] = None


@dataclass(frozen=True)
class GatewayRouteRecord(NodeRecord):
    LABEL: ClassVar[str] = "GatewayRoute"
    UNIQUE_FIELDS: ClassVar[Tuple[str, ...]] = ("method", "full_path", "repo")

    repo: str
    method: str
    full_path: str
    base_path: Optional[str]
    spec_title: Optional[str]
    file_path: str
    source_line: Optional[int] = None


@dataclass(frozen=True)
class FrontendUrlRecord(NodeRecord):
    LABEL: ClassVar[str] = "FrontendUrl"
    UNIQUE_FIELDS: ClassVar[Tuple[str, ...]] = ("raw_url", "file_path", "repo")

    repo: str
    raw_url: str
    normalized_url: str
    http_method: Optional[str]
    call_name: Optional[str]
    file_path: str
    function_name: Optional[str]
    source_line: Optional[int] = None


@dataclass(frozen=True)
class MappingRuleRecord(NodeRecord):
    LABEL: ClassVar[str] = "MappingRule"
    UNIQUE_FIELDS: ClassVar[Tuple[str, ...]] = ("uri", "method", "repo")

    repo: str
    uri: str
    method: str
    target_uri: Optional[str]
    target_service: Optional[str]
    file_path: str
    source_line: Optional[int] = None


@dataclass(frozen=True)
class DefinesRelation:
    file_record: FileRecord
    target_record: NodeRecord


@dataclass(frozen=True)
class MatchRelation:
    src_label: str
    dst_label: str
    rel_type: str
    src_key: Dict[str, Any]
    dst_key: Dict[str, Any]
    match_type: str
    confidence: float

    def identity(self) -> Tuple[str, str, str, Tuple[Tuple[str, Any], ...], Tuple[Tuple[str, Any], ...]]:
        return (
            self.rel_type,
            self.src_label,
            self.dst_label,
            tuple(sorted(self.src_key.items())),
            tuple(sorted(self.dst_key.items())),
        )


NodeLike = Union[FileRecord, BackendApiRecord, GatewayRouteRecord, FrontendUrlRecord, MappingRuleRecord]
EntityRecord = Union[BackendApiRecord, GatewayRouteRecord, FrontendUrlRecord, MappingRuleRecord]

NODE_CLASS_BY_LABEL: Dict[str, Type[NodeRecord]] = {
    FileRecord.LABEL: FileRecord,
    BackendApiRecord.LABEL: BackendApiRecord,
    GatewayRouteRecord.LABEL: GatewayRouteRecord,
    FrontendUrlRecord.LABEL: FrontendUrlRecord,
    MappingRuleRecord.LABEL: MappingRuleRecord,
}

T = TypeVar("T", bound=NodeRecord)


def build_record(label: str, props: Dict[str, Any]) -> NodeRecord:
    record_cls = NODE_CLASS_BY_LABEL[label]
    return record_cls.from_dict(props)


def dedupe_records(records: Iterable[T]) -> list[T]:
    seen: Dict[Tuple[str, Tuple[Tuple[str, Any], ...]], T] = {}
    for record in records:
        key = (record.LABEL, tuple(sorted(record.unique_key().items())))
        seen[key] = record
    return list(seen.values())
