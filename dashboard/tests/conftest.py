"""
Pytest configuration — initialises the in-memory SQLite database once
per test session so query_engine and queries tests have real data.
Run from the dashboard/ directory: pytest tests/
"""
import sys
from pathlib import Path

# Ensure the dashboard package is importable regardless of where pytest is invoked.
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from app.database import get_connection


@pytest.fixture(scope="session", autouse=True)
def init_db():
    get_connection()
