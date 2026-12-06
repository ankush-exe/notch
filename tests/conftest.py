from pathlib import Path

import pytest

from shiori.db.database import get_database


@pytest.fixture
def db(tmp_path: Path):
    return get_database(tmp_path / "test.db")
