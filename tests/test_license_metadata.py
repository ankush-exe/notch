import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_project_uses_complete_apache_license_and_notice():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["license"] == "Apache-2.0"
    assert "Apache License" in (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert (ROOT / "NOTICE").read_text(encoding="utf-8").startswith("SHIORI (栞)\n")
