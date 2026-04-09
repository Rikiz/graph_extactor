from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Sequence, Tuple

from code_graph.models import DefinesRelation, MatchRelation, NodeRecord


class InMemoryGraphWriter:
    def __init__(self) -> None:
        self.nodes: Dict[str, Dict[Tuple[Tuple[str, object], ...], NodeRecord]] = defaultdict(dict)
        self.defines_relations = set()
        self.match_relations: Dict[Tuple, MatchRelation] = {}
        self.constraints_ensured = 0

    def ensure_constraints(self) -> None:
        self.constraints_ensured += 1

    def upsert_nodes(self, records: Sequence[NodeRecord]) -> None:
        for record in records:
            self.nodes[record.LABEL][tuple(sorted(record.unique_key().items()))] = record

    def write_defines_relations(self, relations: Sequence[DefinesRelation]) -> None:
        for relation in relations:
            self.defines_relations.add(
                (
                    tuple(sorted(relation.file_record.unique_key().items())),
                    relation.target_record.LABEL,
                    tuple(sorted(relation.target_record.unique_key().items())),
                )
            )

    def write_match_relations(self, relations: Sequence[MatchRelation]) -> None:
        for relation in relations:
            key = relation.identity()
            current = self.match_relations.get(key)
            if current is None or relation.confidence > current.confidence:
                self.match_relations[key] = relation

    def load_nodes(self, label: str, repo: str) -> List[NodeRecord]:
        return [record for record in self.nodes.get(label, {}).values() if getattr(record, "repo", None) == repo]

    def count_nodes(self, label: str) -> int:
        return len(self.nodes.get(label, {}))
