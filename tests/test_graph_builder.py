from __future__ import annotations

from code_graph.graph_builder import build_repo_graph

from .fakes import InMemoryGraphWriter


def test_build_repo_graph_is_idempotent_and_phase_one_only(tmp_path):
    repo_dir = tmp_path / "backend"
    repo_dir.mkdir()
    (repo_dir / "UserController.java").write_text(
        """
        @RestController
        @RequestMapping("/api/users")
        public class UserController {
            @GetMapping("/{id}")
            public User getUser(String id) { return null; }
        }
        """,
        encoding="utf-8",
    )

    writer = InMemoryGraphWriter()

    first = build_repo_graph("backend", repo_dir, "backend", writer=writer)
    second = build_repo_graph("backend", repo_dir, "backend", writer=writer)

    assert first["BackendApi"] == 1
    assert second["BackendApi"] == 1
    assert writer.count_nodes("BackendApi") == 1
    assert writer.count_nodes("File") == 1
    assert len(writer.defines_relations) == 1
    assert writer.match_relations == {}
