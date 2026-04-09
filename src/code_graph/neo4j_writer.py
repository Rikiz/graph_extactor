from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Sequence, Tuple

from .config import Neo4jConfig
from .models import DefinesRelation, MatchRelation, NodeRecord, build_record


class Neo4jWriter:
    def __init__(self, uri: str, user: str, password: str, database: str = "neo4j") -> None:
        try:
            from neo4j import GraphDatabase
        except ImportError as exc:
            raise ImportError("neo4j driver is required. Install project dependencies first.") from exc
        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        self.database = database

    @classmethod
    def from_env(cls) -> "Neo4jWriter":
        config = Neo4jConfig.from_env()
        return cls(config.uri, config.user, config.password, database=config.database)

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> "Neo4jWriter":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def ensure_constraints(self) -> None:
        statements = [
            (
                "file_unique",
                "File",
                ("file_path", "repo"),
            ),
            (
                "backend_api_unique",
                "BackendApi",
                ("method", "full_path", "repo"),
            ),
            (
                "gateway_route_unique",
                "GatewayRoute",
                ("method", "full_path", "repo"),
            ),
            (
                "frontend_url_unique",
                "FrontendUrl",
                ("raw_url", "file_path", "repo"),
            ),
            (
                "mapping_rule_unique",
                "MappingRule",
                ("uri", "method", "repo"),
            ),
        ]
        with self._driver.session(database=self.database) as session:
            for name, label, fields in statements:
                field_expr = ", ".join(f"n.{field}" for field in fields)
                cypher = f"CREATE CONSTRAINT {name} IF NOT EXISTS FOR (n:{label}) REQUIRE ({field_expr}) IS UNIQUE"
                session.run(cypher).consume()

    def upsert_nodes(self, records: Sequence[NodeRecord]) -> None:
        grouped: Dict[str, List[NodeRecord]] = defaultdict(list)
        for record in records:
            grouped[record.LABEL].append(record)

        with self._driver.session(database=self.database) as session:
            for label, label_records in grouped.items():
                sample = label_records[0]
                unique_fields = sample.UNIQUE_FIELDS
                merge_clause = ", ".join(f"{field}: row.{field}" for field in unique_fields)
                query = f"""
                UNWIND $rows AS row
                MERGE (n:{label} {{{merge_clause}}})
                ON CREATE SET n.created_at = datetime()
                SET n += row.props, n.updated_at = datetime()
                """
                rows = []
                for record in label_records:
                    props = record.properties()
                    row = {field: props[field] for field in unique_fields}
                    row["props"] = props
                    rows.append(row)
                session.run(query, rows=rows).consume()

    def write_defines_relations(self, relations: Sequence[DefinesRelation]) -> None:
        grouped: Dict[str, List[DefinesRelation]] = defaultdict(list)
        for relation in relations:
            grouped[relation.target_record.LABEL].append(relation)

        with self._driver.session(database=self.database) as session:
            for label, label_relations in grouped.items():
                sample = label_relations[0].target_record
                match_clause = ", ".join(f"{field}: row.target_key.{field}" for field in sample.UNIQUE_FIELDS)
                query = f"""
                UNWIND $rows AS row
                MATCH (f:File {{file_path: row.file.file_path, repo: row.file.repo}})
                MATCH (t:{label} {{{match_clause}}})
                MERGE (f)-[:DEFINES]->(t)
                """
                rows = [
                    {
                        "file": relation.file_record.unique_key(),
                        "target_key": relation.target_record.unique_key(),
                    }
                    for relation in label_relations
                ]
                session.run(query, rows=rows).consume()

    def write_match_relations(self, relations: Sequence[MatchRelation]) -> None:
        grouped: Dict[Tuple[str, str, str], List[MatchRelation]] = defaultdict(list)
        for relation in relations:
            grouped[(relation.rel_type, relation.src_label, relation.dst_label)].append(relation)

        with self._driver.session(database=self.database) as session:
            for (rel_type, src_label, dst_label), group in grouped.items():
                src_sample = group[0]
                src_fields = tuple(src_sample.src_key.keys())
                dst_fields = tuple(src_sample.dst_key.keys())
                src_match = ", ".join(f"{field}: row.src_key.{field}" for field in src_fields)
                dst_match = ", ".join(f"{field}: row.dst_key.{field}" for field in dst_fields)
                query = f"""
                UNWIND $rows AS row
                MATCH (src:{src_label} {{{src_match}}})
                MATCH (dst:{dst_label} {{{dst_match}}})
                MERGE (src)-[r:{rel_type}]->(dst)
                ON CREATE SET r.match_type = row.match_type, r.confidence = row.confidence, r.created_at = datetime()
                ON MATCH SET
                  r.match_type = CASE WHEN row.confidence > coalesce(r.confidence, 0.0) THEN row.match_type ELSE r.match_type END,
                  r.confidence = CASE WHEN row.confidence > coalesce(r.confidence, 0.0) THEN row.confidence ELSE r.confidence END,
                  r.updated_at = datetime()
                """
                rows = [
                    {
                        "src_key": relation.src_key,
                        "dst_key": relation.dst_key,
                        "match_type": relation.match_type,
                        "confidence": relation.confidence,
                    }
                    for relation in group
                ]
                session.run(query, rows=rows).consume()

    def load_nodes(self, label: str, repo: str) -> List[NodeRecord]:
        query = f"MATCH (n:{label} {{repo: $repo}}) RETURN properties(n) AS props"
        with self._driver.session(database=self.database) as session:
            rows = session.run(query, repo=repo)
            return [build_record(label, record["props"]) for record in rows]
