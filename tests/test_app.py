from __future__ import annotations

from code_graph.app import CodeGraphApplication

from .fakes import InMemoryGraphWriter


def test_application_builds_three_repos_and_analyzes_links(tmp_path):
    backend_dir = tmp_path / "backend"
    gateway_dir = tmp_path / "gateway"
    frontend_dir = tmp_path / "frontend"
    backend_dir.mkdir()
    gateway_dir.mkdir()
    frontend_dir.mkdir()

    (backend_dir / "OrderController.java").write_text(
        """
        @RestController
        @RequestMapping("/gateway/orders")
        public class OrderController {
            @GetMapping("/{id}")
            public Object getOrder(String id) { return null; }
        }
        """,
        encoding="utf-8",
    )
    (gateway_dir / "openapi.yaml").write_text(
        """
        openapi: 3.0.1
        servers:
          - url: https://example.com
        paths:
          /gateway/orders/{id}:
            get: {}
        """,
        encoding="utf-8",
    )
    (frontend_dir / "app.ts").write_text(
        """
        fetch(`/client/orders/${orderId}`, { method: "GET" });
        """,
        encoding="utf-8",
    )
    (frontend_dir / "mapping.json").write_text(
        """
        {
          "uri": "/client/orders/{id}",
          "targetUri": "/gateway/orders/{id}",
          "method": "GET",
          "targetService": "gateway"
        }
        """,
        encoding="utf-8",
    )

    writer = InMemoryGraphWriter()
    app = CodeGraphApplication(writer=writer, registry_path=tmp_path / "groups.json")

    result = app.build_and_analyze(
        backend_repo_path=backend_dir,
        gateway_repo_path=gateway_dir,
        frontend_repo_path=frontend_dir,
    )

    assert result["backend"]["BackendApi"] == 1
    assert result["gateway"]["GatewayRoute"] == 1
    assert result["frontend"]["FrontendUrl"] == 1
    assert result["frontend"]["MappingRule"] == 1
    assert result["analysis"]["uses_mapping"] == 1
    assert result["analysis"]["maps_to"] == 1
    assert result["analysis"]["calls"] == 1
    assert result["analysis"]["routes_to"] == 1
