"""Neo4j connection, Cypher file runner and schema setup."""

from pathlib import Path

from neo4j import Driver, GraphDatabase

from cruise.config import Neo4jSettings, neo4j_settings

SCHEMA_FILE = Path(__file__).with_name("schema.cypher")


def get_driver(settings: Neo4jSettings | None = None) -> Driver:
    """Open a driver and check the server answers.

    Raises:
        RuntimeError: if Neo4j is unreachable or refuses the credentials.
    """
    s = settings or neo4j_settings()
    drv = GraphDatabase.driver(s.uri, auth=(s.user, s.password), connection_timeout=5.0)
    try:
        drv.verify_connectivity()
    except Exception as exc:
        drv.close()
        raise RuntimeError(
            f"cannot reach Neo4j at {s.uri} ({type(exc).__name__}): start it with `make up` "
            "and check NEO4J_PASSWORD in .env"
        ) from exc
    return drv


def split_cypher(text: str) -> list[str]:
    """Split a Cypher script on ';', dropping `//` comment lines and empty statements."""
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]


def run_cypher_file(driver: Driver, path: Path) -> int:
    """Run every statement of a .cypher file; return how many were executed."""
    statements = split_cypher(Path(path).read_text(encoding="utf-8"))
    for stmt in statements:
        driver.execute_query(stmt)
    return len(statements)


def apply_schema(driver: Driver) -> None:
    """Create the constraints and indexes of schema.cypher (idempotent)."""
    run_cypher_file(driver, SCHEMA_FILE)
