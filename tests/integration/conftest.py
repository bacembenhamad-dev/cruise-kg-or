"""Fixtures for tests against the Neo4j container.

These tests wipe the graph. It is derived from seed/ only, so `make seed` rebuilds it.
"""

import pytest

from cruise.kg.driver import get_driver
from cruise.kg.seed import seed_graph


@pytest.fixture(scope="session")
def driver():
    drv = get_driver()
    yield drv
    drv.close()


@pytest.fixture
def clean_db(driver):
    driver.execute_query("MATCH (n) DETACH DELETE n")
    return driver


@pytest.fixture(scope="module")
def seeded(driver):
    """A graph freshly seeded from seed/, shared by the read-only tests of one module."""
    driver.execute_query("MATCH (n) DETACH DELETE n")
    seed_graph(driver)
    return driver
