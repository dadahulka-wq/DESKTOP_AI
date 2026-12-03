from __future__ import annotations

import json
import os
import shutil
import winreg
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DesktopMove:
    source: Path
    destination: Path


def desktop_path() -> Path:
    """Resolve the actual Windows Desktop path, including OneDrive redirection."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "Desktop")
        return Path(os.path.expandvars(value)).expanduser()
    except OSError:
        return Path.home() / "Desktop"


def _category(path: Path) -> str:
    suffix = path.suffix.casefold()
    groups = {
        "Obrázky": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"},
        "Videa": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
        "Hudba": {".mp3", ".wav", ".flac", ".m4a", ".ogg"},
        "Dokumenty": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".ppt", ".pptx", ".xls", ".xlsx", ".csv"},
        "Archivy": {".zip", ".7z", ".rar", ".tar", ".gz"},
        "Instalátory": {".exe", ".msi", ".msix"},
        "Kódy": {".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".sql"},
    }
    for name, extensions in groups.items():
        if suffix in extensions:
            return name
    return "Ostatní"


def plan_desktop_organization(root: Path | None = None) -> list[DesktopMove]:
    """Plan a reversible, non-destructive sort; folders and shortcuts stay put."""
    desktop = root or desktop_path()
    if not desktop.is_dir():
        raise FileNotFoundError(f"Složka plochy nebyla nalezena: {desktop}")
    plan = []
    for item in sorted(desktop.iterdir(), key=lambda p: p.name.casefold()):
        if not item.is_file() or item.suffix.casefold() in {".lnk", ".url"}:
            continue
        category = _category(item)
        folder = desktop / category
        destination = folder / item.name
        if destination.exists():
            stem, suffix, index = item.stem, item.suffix, 2
            while (folder / f"{stem} ({index}){suffix}").exists():
                index += 1
            destination = folder / f"{stem} ({index}){suffix}"
        plan.append(DesktopMove(item, destination))
    return plan



def _manifest_path() -> Path:
    return Path.home() / "AppData" / "Local" / "DesktopAI" / "desktop-organization.json"


def _write_manifest(path: Path, root: Path, moves: list[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"root": str(root), "moves": moves}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def organize_desktop(
    plan: list[DesktopMove],
    manifest_path: Path | None = None,
) -> int:
    """Execute a reviewed plan, recording a safe undo manifest after each move."""
    if not plan:
        return 0
    root = plan[0].source.parent.resolve()
    manifest = manifest_path or _manifest_path()
    moved_items: list[tuple[str, str]] = []
    moved = 0
    for move in plan:
        source = move.source.resolve()
        destination = move.destination.resolve()
        if source.parent != root or destination.parent.parent != root:
            raise ValueError("Plán obsahuje cestu mimo plochu.")
        if not move.source.is_file() or move.destination.exists():
            continue
        move.destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(move.source), str(move.destination))
        moved_items.append((str(move.source.relative_to(root)), str(move.destination.relative_to(root))))
        moved += 1
        _write_manifest(manifest, root, moved_items)
    return moved


def undo_last_organization(
    root: Path | None = None,
    manifest_path: Path | None = None,
) -> tuple[int, int]:
    """Restore files from the last organization without overwriting anything."""
    manifest = manifest_path or _manifest_path()
    if not manifest.is_file():
        return 0, 0
    data = json.loads(manifest.read_text(encoding="utf-8"))
    desktop = (root or Path(data["root"])).resolve()
    recorded_root = Path(data["root"]).resolve()
    if desktop != recorded_root or not isinstance(data.get("moves"), list):
        raise ValueError("Záznam organizace neodpovídá této ploše.")
    restored = 0
    remaining: list[tuple[str, str]] = []
    for item in data["moves"]:
        if not isinstance(item, list) or len(item) != 2:
            continue
        original = (desktop / item[0]).resolve()
        organized = (desktop / item[1]).resolve()
        if not original.is_relative_to(desktop) or not organized.is_relative_to(desktop):
            raise ValueError("Záznam obsahuje cestu mimo plochu.")
        if not organized.is_file():
            continue
        if original.exists():
            remaining.append((item[0], item[1]))
            continue
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(organized), str(original))
        restored += 1
    if remaining:
        _write_manifest(manifest, desktop, remaining)
    else:
        manifest.unlink(missing_ok=True)
    return restored, len(remaining)
