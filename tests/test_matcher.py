from __future__ import annotations

from code_graph.matcher import (
    derive_frontend_to_gateway,
    match_frontend_to_gateway,
    match_frontend_to_mapping,
    match_gateway_to_backend,
    match_mapping_to_gateway,
    merge_relations,
)
from code_graph.models import BackendApiRecord, FrontendUrlRecord, GatewayRouteRecord, MappingRuleRecord


def test_matcher_handles_exact_and_prefix_normalized_matches():
    frontend_exact = FrontendUrlRecord(
        repo="frontend",
        raw_url="/api/users",
        normalized_url="/api/users",
        http_method="GET",
        call_name="axios.get",
        file_path="/tmp/app.ts",
        function_name=None,
    )
    frontend_prefixed = FrontendUrlRecord(
        repo="frontend",
        raw_url="/proxy/api/users/${id}",
        normalized_url="/proxy/api/users/{var}",
        http_method="GET",
        call_name="fetch",
        file_path="/tmp/app.ts",
        function_name=None,
    )
    gateway_exact = GatewayRouteRecord(
        repo="gateway",
        method="GET",
        full_path="/api/users",
        base_path=None,
        spec_title=None,
        file_path="/tmp/gateway.yaml",
    )
    gateway_prefixed = GatewayRouteRecord(
        repo="gateway",
        method="GET",
        full_path="/api/users/{id}",
        base_path=None,
        spec_title=None,
        file_path="/tmp/gateway.yaml",
    )

    relations = match_frontend_to_gateway([frontend_exact, frontend_prefixed], [gateway_exact, gateway_prefixed])
    result = {(relation.src_key["raw_url"], relation.dst_key["full_path"]): relation for relation in relations}

    assert result[("/api/users", "/api/users")].match_type == "exact"
    assert result[("/proxy/api/users/${id}", "/api/users/{id}")].match_type == "normalized_prefix_stripped"


def test_unknown_frontend_method_falls_back_to_candidate():
    frontend = FrontendUrlRecord(
        repo="frontend",
        raw_url="/api/users",
        normalized_url="/api/users",
        http_method=None,
        call_name="fetch",
        file_path="/tmp/app.ts",
        function_name=None,
    )
    gateway = GatewayRouteRecord(
        repo="gateway",
        method="GET",
        full_path="/api/users",
        base_path=None,
        spec_title=None,
        file_path="/tmp/gateway.yaml",
    )

    relations = match_frontend_to_gateway([frontend], [gateway])

    assert len(relations) == 1
    assert relations[0].match_type == "candidate"
    assert relations[0].confidence == 0.50


def test_mapping_priority_and_derived_calls():
    frontend = FrontendUrlRecord(
        repo="frontend",
        raw_url="/client/orders",
        normalized_url="/client/orders",
        http_method="GET",
        call_name="fetch",
        file_path="/tmp/app.ts",
        function_name=None,
    )
    mapping = MappingRuleRecord(
        repo="frontend",
        uri="/client/orders",
        method="GET",
        target_uri="/gateway/orders",
        target_service="gateway",
        file_path="/tmp/mapping.json",
    )
    gateway = GatewayRouteRecord(
        repo="gateway",
        method="GET",
        full_path="/gateway/orders",
        base_path=None,
        spec_title=None,
        file_path="/tmp/gateway.yaml",
    )
    backend = BackendApiRecord(
        repo="backend",
        method="GET",
        full_path="/gateway/orders",
        class_path="/gateway",
        method_path="/orders",
        controller_class="OrderController",
        handler_method="listOrders",
        file_path="/tmp/OrderController.java",
    )

    uses = match_frontend_to_mapping([frontend], [mapping])
    maps_to = match_mapping_to_gateway([mapping], [gateway])
    derived = derive_frontend_to_gateway(uses, maps_to)
    routes_to = match_gateway_to_backend([gateway], [backend])
    merged = merge_relations(uses, maps_to, derived, routes_to)

    rel_types = {(rel.rel_type, rel.match_type): rel for rel in merged}
    assert ("USES_MAPPING", "mapping_uri_exact") in rel_types
    assert ("MAPS_TO", "mapping_target_exact") in rel_types
    assert ("CALLS", "mapping_derived") in rel_types
    assert ("ROUTES_TO", "exact") in rel_types
    assert rel_types[("CALLS", "mapping_derived")].confidence == 0.95


def test_target_service_candidate_does_not_override_explicit_method_conflict():
    mapping = MappingRuleRecord(
        repo="frontend",
        uri="/client/orders/{id}",
        method="POST",
        target_uri="/gateway/orders/{id}",
        target_service="gateway",
        file_path="/tmp/mapping.json",
    )
    gateway = GatewayRouteRecord(
        repo="gateway",
        method="GET",
        full_path="/gateway/orders/{id}",
        base_path=None,
        spec_title=None,
        file_path="/tmp/gateway.yaml",
    )

    relations = match_mapping_to_gateway([mapping], [gateway])

    assert relations == []
