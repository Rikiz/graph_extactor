from __future__ import annotations

from code_graph.parsers.java_parser import parse_java_source
from code_graph.parsers.json_parser import parse_mapping_json_source
from code_graph.parsers.ts_parser import parse_typescript_source
from code_graph.parsers.yaml_parser import parse_gateway_spec_source


def test_java_parser_extracts_controller_paths_and_methods():
    source = """
    @RestController
    @RequestMapping("/api/users")
    public class UserController {
        @GetMapping("/{id}")
        public User getUser(String id) { return null; }

        @RequestMapping(path={"/bulk", "/mass"}, method={RequestMethod.POST, RequestMethod.PUT})
        public void bulkUpsert() {}
    }
    """

    records = parse_java_source(source, "/tmp/UserController.java", "backend")

    assert len(records) == 5
    full_paths = sorted((record.method, record.full_path) for record in records)
    assert ("GET", "/api/users/{id}") in full_paths
    assert ("POST", "/api/users/bulk") in full_paths
    assert ("PUT", "/api/users/mass") in full_paths


def test_gateway_yaml_parser_extracts_server_base_path():
    doc = {
        "openapi": "3.0.1",
        "servers": [{"url": "https://example.com/gateway"}],
        "paths": {
            "/orders/{id}": {"get": {}, "delete": {}},
        },
        "info": {"title": "Gateway"},
    }

    records = parse_gateway_spec_source(doc, "/tmp/gateway.yaml", "gateway")

    assert len(records) == 2
    assert {record.full_path for record in records} == {"/gateway/orders/{id}"}
    assert {record.method for record in records} == {"GET", "DELETE"}


def test_gateway_yaml_parser_ignores_host_when_server_has_no_path():
    doc = {
        "openapi": "3.0.1",
        "servers": [{"url": "https://example.com"}],
        "paths": {
            "/orders/{id}": {"get": {}},
        },
    }

    records = parse_gateway_spec_source(doc, "/tmp/gateway.yaml", "gateway")

    assert len(records) == 1
    assert records[0].full_path == "/orders/{id}"


def test_typescript_parser_extracts_literal_template_and_function_urls():
    source = """
    const BASE = "/api";
    function buildUserUrl(id) { return `${BASE}/users/${id}`; }

    axios.get(buildUserUrl(userId));
    fetch("/health", { method: "POST" });
    request({ url: `/orders/${orderId}`, method: "DELETE" });
    """

    records = parse_typescript_source(source, "/tmp/app.ts", "frontend")

    assert len(records) == 3
    by_method = {(record.http_method, record.normalized_url) for record in records}
    assert ("GET", "/api/users/{var}") in by_method
    assert ("POST", "/health") in by_method
    assert ("DELETE", "/orders/{var}") in by_method


def test_typescript_parser_extracts_config_variable_calls():
    source = """
    const method = "PATCH";
    const cfg = { url: "/users/profile", method };

    axios(cfg);
    """

    records = parse_typescript_source(source, "/tmp/app.ts", "frontend")

    assert len(records) == 1
    assert records[0].raw_url == "/users/profile"
    assert records[0].http_method == "PATCH"


def test_json_parser_extracts_mapping_rules_and_defaults_method():
    payload = {
        "routes": [
            {"uri": "/client/orders", "targetUri": "/gateway/orders", "method": "get", "targetService": "gateway"},
            {"uri": "/client/users"},
        ]
    }

    records = parse_mapping_json_source(payload, "/tmp/mapping.json", "frontend")

    assert len(records) == 2
    assert records[0].method == "GET"
    assert records[0].target_uri == "/gateway/orders"
    assert records[1].method == "ANY"
