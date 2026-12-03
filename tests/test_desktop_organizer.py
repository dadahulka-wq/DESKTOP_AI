from pathlib import Path

from desktop_ai.desktop_organizer import organize_desktop, plan_desktop_organization


def test_plan_groups_files_but_leaves_shortcuts_and_folders(tmp_path: Path):
    (tmp_path / "photo.jpg").write_bytes(b"image")
    (tmp_path / "notes.pdf").write_bytes(b"document")
    (tmp_path / "Game.lnk").write_bytes(b"shortcut")
    (tmp_path / "Existing").mkdir()

    plan = plan_desktop_organization(tmp_path)

    assert {(item.source.name, item.destination.parent.name) for item in plan} == {
        ("photo.jpg", "Obrázky"),
        ("notes.pdf", "Dokumenty"),
    }
    assert (tmp_path / "Game.lnk").exists()
    assert (tmp_path / "Existing").is_dir()


def test_execute_plan_moves_without_overwriting(tmp_path: Path):
    source = tmp_path / "notes.txt"
    source.write_text("hello", encoding="utf-8")
    plan = plan_desktop_organization(tmp_path)

    assert organize_desktop(plan) == 1
    assert not source.exists()
    assert (tmp_path / "Dokumenty" / "notes.txt").read_text(encoding="utf-8") == "hello"


def test_plan_avoids_existing_destination_names(tmp_path: Path):
    (tmp_path / "Dokumenty").mkdir()
    (tmp_path / "Dokumenty" / "notes.txt").write_text("old", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("new", encoding="utf-8")

    plan = plan_desktop_organization(tmp_path)

    assert plan[0].destination.name == "notes (2).txt"
