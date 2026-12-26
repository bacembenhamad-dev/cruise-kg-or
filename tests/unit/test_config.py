from pathlib import Path

import pytest

from cruise.config import load_config, neo4j_settings


@pytest.mark.unit
def test_load_config_reads_ship_imo():
    cfg = load_config(Path("conf/config.yaml"))
    assert cfg["ship"]["imo"] == 9760512


@pytest.mark.unit
def test_neo4j_settings_requires_password(monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match=".env"):
        neo4j_settings()


@pytest.mark.unit
def test_neo4j_settings_defaults(monkeypatch):
    monkeypatch.setenv("NEO4J_PASSWORD", "secret123")
    monkeypatch.delenv("NEO4J_URI", raising=False)
    monkeypatch.delenv("NEO4J_USER", raising=False)
    monkeypatch.delenv("NEO4J_USERNAME", raising=False)
    s = neo4j_settings()
    assert (s.uri, s.user, s.password) == ("bolt://neo4j:7687", "neo4j", "secret123")


@pytest.mark.unit
def test_neo4j_settings_reads_the_aura_user_name(monkeypatch):
    monkeypatch.setenv("NEO4J_PASSWORD", "secret123")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_USERNAME", "abcd1234")
    assert neo4j_settings().user == "abcd1234"
