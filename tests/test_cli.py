from typer.testing import CliRunner

from notch.cli.commands import app


def test_cli_capture_search_pin_open_export_and_delete(db, tmp_path):
    runner = CliRunner()
    option = ["--db", str(db.path)]
    created = runner.invoke(app, ["add", "Learn Docker", "--content", "networking basics", *option])
    assert created.exit_code == 0, created.output
    note_id = created.output.split()[1]
    assert runner.invoke(app, ["search", "networking", *option]).exit_code == 0
    assert runner.invoke(app, ["pin", note_id, *option]).exit_code == 0
    assert "Learn Docker" in runner.invoke(app, ["open", note_id, *option]).output
    destination = tmp_path / "export.md"
    exported = runner.invoke(app, ["export", note_id, "--output", str(destination), *option])
    assert exported.exit_code == 0, exported.output
    assert destination.exists()
    assert runner.invoke(app, ["delete", note_id, "--yes", *option]).exit_code == 0


def test_cli_noninteractive_validation(db):
    runner = CliRunner()
    result = runner.invoke(app, ["add", "--db", str(db.path)])
    assert result.exit_code != 0
    assert "Provide text" in result.output


def test_cli_organization_filters_edit_and_bulk_export(db, tmp_path):
    runner = CliRunner()
    option = ["--db", str(db.path)]
    created = runner.invoke(app, ["add", "--title", "CLI note", "--content", "a body", *option])
    assert created.exit_code == 0, created.output
    note_id = created.output.split()[1]
    assert runner.invoke(app, ["tag", note_id, "work", *option]).exit_code == 0
    assert runner.invoke(app, ["collect", note_id, "projects", *option]).exit_code == 0
    listed = runner.invoke(app, ["list", "--tag", "WORK", *option])
    assert listed.exit_code == 0 and "CLI note" in listed.output
    assert runner.invoke(app, ["collections", *option]).exit_code == 0
    assert runner.invoke(app, ["edit", note_id, "--content", "changed", *option]).exit_code == 0
    assert "changed" in runner.invoke(app, ["open", note_id, *option]).output
    exported = runner.invoke(app, ["export", "--all", "--output", str(tmp_path / "bulk"), *option])
    assert exported.exit_code == 0, exported.output
    assert list((tmp_path / "bulk").glob("*.md"))


def test_cli_version():
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "notch 0.1.0" in result.output


def test_global_database_option_applies_to_subcommands(db):
    runner = CliRunner()
    created = runner.invoke(app, ["--db", str(db.path), "add", "Global path"])
    assert created.exit_code == 0, created.output
    assert "Global path" in runner.invoke(app, ["--db", str(db.path), "list"]).output
