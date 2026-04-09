from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

from .models import BackendApiRecord, FrontendUrlRecord, GatewayRouteRecord, MappingRuleRecord, MatchRelation
from .utils import (
    candidate_path_match,
    clean_path,
    method_compatible,
    normalize_method,
    normalize_path,
    prefix_stripped_candidates,
)


def _relation_key(rel: MatchRelation) -> Tuple:
    return rel.identity()


def _add_best_relation(store: Dict[Tuple, MatchRelation], relation: MatchRelation) -> None:
    key = _relation_key(relation)
    current = store.get(key)
    if current is None or relation.confidence > current.confidence:
        store[key] = relation


def _path_match(
    source_path: Optional[str],
    target_path: Optional[str],
    left_method: Optional[str],
    right_method: Optional[str],
    allow_any: bool = False,
    unknown_method_as_candidate: bool = False,
) -> Optional[Tuple[str, float]]:
    left_normalized_method = normalize_method(left_method)
    right_normalized_method = normalize_method(right_method)
    if not method_compatible(left_method, right_method, allow_any=allow_any):
        return None
    missing_method = unknown_method_as_candidate and (
        left_normalized_method is None or right_normalized_method is None
    )
    if clean_path(source_path) == clean_path(target_path):
        if missing_method:
            return ("candidate", 0.50)
        return ("exact", 1.0)
    source_norm = normalize_path(source_path)
    target_norm = normalize_path(target_path)
    if source_norm == target_norm:
        if missing_method:
            return ("candidate", 0.50)
        return ("normalized", 0.85)
    source_candidates = prefix_stripped_candidates(source_path)
    target_candidates = prefix_stripped_candidates(target_path)
    if source_candidates.intersection(target_candidates):
        if missing_method:
            return ("candidate", 0.50)
        return ("normalized_prefix_stripped", 0.70)
    if candidate_path_match(source_path, target_path):
        confidence = 0.50 if left_normalized_method in {None, "ANY"} or right_normalized_method in {None, "ANY"} else 0.40
        return ("candidate", confidence)
    return None


def match_frontend_to_gateway(frontend_urls: Iterable[FrontendUrlRecord], gateway_routes: Iterable[GatewayRouteRecord]) -> List[MatchRelation]:
    relations: Dict[Tuple, MatchRelation] = {}
    for frontend in frontend_urls:
        for gateway in gateway_routes:
            matched = _path_match(
                frontend.raw_url,
                gateway.full_path,
                frontend.http_method,
                gateway.method,
                allow_any=True,
                unknown_method_as_candidate=True,
            )
            if not matched:
                matched = _path_match(
                    frontend.normalized_url,
                    gateway.full_path,
                    frontend.http_method,
                    gateway.method,
                    allow_any=True,
                    unknown_method_as_candidate=True,
                )
            if not matched:
                continue
            match_type, confidence = matched
            _add_best_relation(
                relations,
                MatchRelation(
                    src_label=frontend.LABEL,
                    dst_label=gateway.LABEL,
                    rel_type="CALLS",
                    src_key=frontend.unique_key(),
                    dst_key=gateway.unique_key(),
                    match_type=match_type,
                    confidence=confidence,
                ),
            )
    return list(relations.values())


def match_gateway_to_backend(gateway_routes: Iterable[GatewayRouteRecord], backend_apis: Iterable[BackendApiRecord]) -> List[MatchRelation]:
    relations: Dict[Tuple, MatchRelation] = {}
    for gateway in gateway_routes:
        for backend in backend_apis:
            matched = _path_match(gateway.full_path, backend.full_path, gateway.method, backend.method, allow_any=False)
            if not matched:
                continue
            match_type, confidence = matched
            _add_best_relation(
                relations,
                MatchRelation(
                    src_label=gateway.LABEL,
                    dst_label=backend.LABEL,
                    rel_type="ROUTES_TO",
                    src_key=gateway.unique_key(),
                    dst_key=backend.unique_key(),
                    match_type=match_type,
                    confidence=confidence,
                ),
            )
    return list(relations.values())


def match_frontend_to_mapping(frontend_urls: Iterable[FrontendUrlRecord], mapping_rules: Iterable[MappingRuleRecord]) -> List[MatchRelation]:
    relations: Dict[Tuple, MatchRelation] = {}
    for frontend in frontend_urls:
        for mapping in mapping_rules:
            if clean_path(frontend.raw_url) == clean_path(mapping.uri) and method_compatible(frontend.http_method, mapping.method, allow_any=True):
                match_type, confidence = "mapping_uri_exact", 0.95
            elif normalize_path(frontend.raw_url) == normalize_path(mapping.uri) and method_compatible(frontend.http_method, mapping.method, allow_any=True):
                match_type, confidence = "mapping_uri_normalized", 0.80
            elif normalize_path(frontend.normalized_url) == normalize_path(mapping.uri) and method_compatible(frontend.http_method, mapping.method, allow_any=True):
                match_type, confidence = "mapping_uri_normalized", 0.80
            else:
                continue
            _add_best_relation(
                relations,
                MatchRelation(
                    src_label=frontend.LABEL,
                    dst_label=mapping.LABEL,
                    rel_type="USES_MAPPING",
                    src_key=frontend.unique_key(),
                    dst_key=mapping.unique_key(),
                    match_type=match_type,
                    confidence=confidence,
                ),
            )
    return list(relations.values())


def match_mapping_to_gateway(mapping_rules: Iterable[MappingRuleRecord], gateway_routes: Iterable[GatewayRouteRecord]) -> List[MatchRelation]:
    relations: Dict[Tuple, MatchRelation] = {}
    for mapping in mapping_rules:
        mapping_path = mapping.target_uri or mapping.uri
        for gateway in gateway_routes:
            if clean_path(mapping_path) == clean_path(gateway.full_path) and method_compatible(mapping.method, gateway.method, allow_any=True):
                if mapping.target_uri:
                    match_type, confidence = "mapping_target_exact", 0.98
                else:
                    match_type, confidence = "mapping_uri_fallback_exact", 0.90
            elif normalize_path(mapping_path) == normalize_path(gateway.full_path) and method_compatible(mapping.method, gateway.method, allow_any=True):
                if mapping.target_uri:
                    match_type, confidence = "mapping_target_normalized", 0.85
                else:
                    match_type, confidence = "mapping_uri_fallback_normalized", 0.75
            elif (
                mapping.target_service
                and candidate_path_match(mapping_path, gateway.full_path)
                and method_compatible(mapping.method, gateway.method, allow_any=True)
            ):
                match_type, confidence = "candidate", 0.55
            elif candidate_path_match(mapping_path, gateway.full_path) and method_compatible(mapping.method, gateway.method, allow_any=True):
                match_type, confidence = "candidate", 0.50
            else:
                continue

            _add_best_relation(
                relations,
                MatchRelation(
                    src_label=mapping.LABEL,
                    dst_label=gateway.LABEL,
                    rel_type="MAPS_TO",
                    src_key=mapping.unique_key(),
                    dst_key=gateway.unique_key(),
                    match_type=match_type,
                    confidence=confidence,
                ),
            )
    return list(relations.values())


def derive_frontend_to_gateway(uses_mapping: Iterable[MatchRelation], maps_to: Iterable[MatchRelation]) -> List[MatchRelation]:
    relations: Dict[Tuple, MatchRelation] = {}
    uses_by_mapping: Dict[Tuple[Tuple[str, object], ...], List[MatchRelation]] = {}
    for relation in uses_mapping:
        uses_by_mapping.setdefault(tuple(sorted(relation.dst_key.items())), []).append(relation)

    for relation in maps_to:
        mapping_key = tuple(sorted(relation.src_key.items()))
        for uses in uses_by_mapping.get(mapping_key, []):
            derived = MatchRelation(
                src_label="FrontendUrl",
                dst_label="GatewayRoute",
                rel_type="CALLS",
                src_key=uses.src_key,
                dst_key=relation.dst_key,
                match_type="mapping_derived",
                confidence=min(uses.confidence, relation.confidence),
            )
            _add_best_relation(relations, derived)
    return list(relations.values())


def merge_relations(*relation_sets: Iterable[MatchRelation]) -> List[MatchRelation]:
    relations: Dict[Tuple, MatchRelation] = {}
    for relation_set in relation_sets:
        for relation in relation_set:
            _add_best_relation(relations, relation)
    return list(relations.values())
