"""Fixtures for tests against the Neo4j container.

These tests wipe the graph. It is derived from seed/ only, so `make seed` rebuilds it.
"""

import pytest

from cruise.kg.driver import get_driver


@pytest.fixture(scope="session")
def driver():
    drv = get_driver()
    yield drv
    drv.close()


@pytest.fixture
def clean_db(driver):
    driver.execute_query("MATCH (n) DETACH DELETE n")
    return driver
