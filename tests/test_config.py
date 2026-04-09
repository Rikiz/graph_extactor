from __future__ import annotations

from pathlib import Path

from code_graph.config import Neo4jConfig, find_dotenv, load_runtime_env, parse_dotenv


def test_parse_dotenv_supports_quotes_and_export(tmp_path):
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        """
        # comment
        export NEO4J_URI=bolt://localhost:7687
        NEO4J_USER="neo4j"
        NEO4J_PASSWORD='secret'
        NEO4J_DATABASE=graph
        """,
        encoding="utf-8",
    )

    values = parse_dotenv(dotenv_file)

    assert values["NEO4J_URI"] == "bolt://localhost:7687"
    assert values["NEO4J_USER"] == "neo4j"
    assert values["NEO4J_PASSWORD"] == "secret"
    assert values["NEO4J_DATABASE"] == "graph"


def test_find_dotenv_walks_up_parent_directories(tmp_path, monkeypatch):
    root = tmp_path / "project"
    nested = root / "a" / "b"
    nested.mkdir(parents=True)
    dotenv_file = root / ".env"
    dotenv_file.write_text("NEO4J_URI=bolt://localhost:7687", encoding="utf-8")
    monkeypatch.chdir(nested)

    found = find_dotenv()

    assert found == dotenv_file


def test_neo4j_config_reads_from_dotenv_file(tmp_path, monkeypatch):
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        """
        NEO4J_URI=bolt://localhost:7687
        NEO4J_USER=neo4j
        NEO4J_PASSWORD=secret
        NEO4J_DATABASE=custom
        """,
        encoding="utf-8",
    )
    for key in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE"):
        monkeypatch.delenv(key, raising=False)

    config = Neo4jConfig.from_env(env_file=dotenv_file)

    assert config.uri == "bolt://localhost:7687"
    assert config.user == "neo4j"
    assert config.password == "secret"
    assert config.database == "custom"


def test_load_runtime_env_does_not_override_existing_env_by_default(tmp_path, monkeypatch):
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text("NEO4J_USER=from_file", encoding="utf-8")
    monkeypatch.setenv("NEO4J_USER", "from_env")

    load_runtime_env(env_file=dotenv_file)

    assert Path(dotenv_file).exists()
    assert Neo4jConfig.from_env(env_file=dotenv_file).user == "from_env"
