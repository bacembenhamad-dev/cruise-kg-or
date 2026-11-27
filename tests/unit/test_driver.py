import pytest

from cruise.config import Neo4jSettings
from cruise.kg.driver import get_driver, split_cypher


@pytest.mark.unit
def test_unreachable_neo4j_names_make_up():
    with pytest.raises(RuntimeError, match="make up"):
        get_driver(Neo4jSettings(uri="bolt://localhost:1", user="neo4j", password="x"))


@pytest.mark.unit
def test_split_cypher_skips_comments_and_blanks():
    text = "// header\nCREATE A;\n\n  // note\nCREATE B\n  ON x;\n;\n"
    assert split_cypher(text) == ["CREATE A", "CREATE B\n  ON x"]
