from __future__ import annotations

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
            r"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\User Shell Folders",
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


def organize_desktop(plan: list[DesktopMove]) -> int:
    """Execute only an explicit previously reviewed plan; never overwrite files."""
    moved = 0
    for move in plan:
        if not move.source.is_file() or move.destination.exists():
            continue
        move.destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(move.source), str(move.destination))
        moved += 1
    return moved
