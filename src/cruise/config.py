"""Project settings: non-secret config from conf/config.yaml, Neo4j credentials from the env."""

import os
from dataclasses import dataclass
from pathlib import Path

import yaml


def load_config(path: Path = Path("conf/config.yaml")) -> dict:
    """Read the YAML config file and return it as a dict."""
    with Path(path).open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@dataclass(frozen=True)
class Neo4jSettings:
    """Connection settings for the Neo4j service."""

    uri: str
    user: str
    password: str


def neo4j_settings() -> Neo4jSettings:
    """Build Neo4j settings from NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD.

    NEO4J_USERNAME, the name used in the credentials file of Neo4j Aura, wins over NEO4J_USER.

    Raises:
        RuntimeError: if NEO4J_PASSWORD is not set.
    """
    password = os.environ.get("NEO4J_PASSWORD")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD is not set: copy .env.example to .env and fill it in.")
    return Neo4jSettings(
        uri=os.environ.get("NEO4J_URI", "bolt://neo4j:7687"),
        user=os.environ.get("NEO4J_USERNAME") or os.environ.get("NEO4J_USER", "neo4j"),
        password=password,
    )
