from __future__ import annotations

from code_graph.models import BackendApiRecord, FrontendUrlRecord, GatewayRouteRecord, MappingRuleRecord
from code_graph.repo_manager import RepoManager

from .fakes import InMemoryGraphWriter


def test_repo_manager_creates_group_and_analyzes_existing_nodes(tmp_path):
    registry_path = tmp_path / "groups.json"
    writer = InMemoryGraphWriter()
    writer.upsert_nodes(
        [
            FrontendUrlRecord(
                repo="frontend",
                raw_url="/client/orders",
                normalized_url="/client/orders",
                http_method="GET",
                call_name="fetch",
                file_path="/tmp/app.ts",
                function_name=None,
            ),
            MappingRuleRecord(
                repo="frontend",
                uri="/client/orders",
                method="GET",
                target_uri="/gateway/orders",
                target_service="gateway",
                file_path="/tmp/mapping.json",
            ),
            GatewayRouteRecord(
                repo="gateway",
                method="GET",
                full_path="/gateway/orders",
                base_path=None,
                spec_title=None,
                file_path="/tmp/gateway.yaml",
            ),
            BackendApiRecord(
                repo="backend",
                method="GET",
                full_path="/gateway/orders",
                class_path="/gateway",
                method_path="/orders",
                controller_class="OrderController",
                handler_method="listOrders",
                file_path="/tmp/OrderController.java",
            ),
        ]
    )

    manager = RepoManager(writer=writer, registry_path=registry_path)
    manager.create_group("default_group", ["frontend", "gateway", "backend"])
    result = manager.analyze_group("default_group")

    assert result["uses_mapping"] == 1
    assert result["maps_to"] == 1
    assert result["calls"] == 1
    assert result["routes_to"] == 1
    assert len(writer.match_relations) == 4
    assert writer.count_nodes("FrontendUrl") == 1
    assert writer.count_nodes("GatewayRoute") == 1
