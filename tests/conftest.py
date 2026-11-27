"""Shared pytest fixtures. Tests run from the repo root (/app in the dev container)."""

from pathlib import Path

import pytest


@pytest.fixture
def seed_dir() -> Path:
    """The committed reference data folder."""
    return Path("seed")
