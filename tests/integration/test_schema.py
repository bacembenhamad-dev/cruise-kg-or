import pytest

from cruise.kg.driver import apply_schema


@pytest.mark.integration
def test_schema_creates_all_constraints(driver):
    apply_schema(driver)
    rows, _, _ = driver.execute_query("SHOW CONSTRAINTS YIELD labelsOrTypes RETURN labelsOrTypes")
    labels = {r["labelsOrTypes"][0] for r in rows}
    assert {"Ship", "Port", "Regulation", "Route", "Leg", "Source"} <= labels


@pytest.mark.integration
def test_schema_creates_point_indexes(driver):
    apply_schema(driver)
    rows, _, _ = driver.execute_query(
        "SHOW INDEXES YIELD type, labelsOrTypes WHERE type = 'POINT' RETURN labelsOrTypes"
    )
    assert {r["labelsOrTypes"][0] for r in rows} >= {"Port", "Waypoint"}


@pytest.mark.integration
def test_apply_schema_is_repeatable(driver):
    apply_schema(driver)
    apply_schema(driver)  # IF NOT EXISTS → no error
