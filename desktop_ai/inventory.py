from __future__ import annotations

import os
import winreg
from dataclasses import dataclass
from pathlib import Path

import psutil


@dataclass(frozen=True)
class InstalledApp:
    name: str
    target: str
    source: str


def disk_inventory() -> list[dict[str, float | str]]:
    """Return mounted fixed/removable volumes without reading user file contents."""
    rows = []
    for partition in psutil.disk_partitions(all=False):
        if not partition.device:
            continue
        try:
            usage = psutil.disk_usage(partition.mountpoint)
        except (PermissionError, OSError):
            continue
        rows.append({
            "drive": partition.device,
            "mountpoint": partition.mountpoint,
            "total_gb": usage.total / 1024**3,
            "used_gb": usage.used / 1024**3,
            "free_gb": usage.free / 1024**3,
            "percent": usage.percent,
        })
    return rows


def _start_menu_roots() -> tuple[Path, ...]:
    appdata = os.environ.get("APPDATA")
    programdata = os.environ.get("PROGRAMDATA")
    return tuple(
        Path(value) / "Microsoft/Windows/Start Menu/Programs"
        for value in (appdata, programdata)
        if value
    )


def installed_apps(limit: int = 500) -> list[InstalledApp]:
    """List app shortcuts and uninstall registry display names; no app launching."""
    found: dict[str, InstalledApp] = {}
    for root in _start_menu_roots():
        if not root.is_dir():
            continue
        try:
            for shortcut in root.rglob("*.lnk"):
                name = shortcut.stem.strip()
                if name:
                    found[name.casefold()] = InstalledApp(name, str(shortcut), "start_menu")
                if len(found) >= limit:
                    return sorted(found.values(), key=lambda item: item.name.casefold())
        except OSError:
            continue

    uninstall_paths = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
    )
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for registry_path in uninstall_paths:
            try:
                with winreg.OpenKey(hive, registry_path) as root:
                    count = winreg.QueryInfoKey(root)[0]
                    for index in range(count):
                        try:
                            subkey_name = winreg.EnumKey(root, index)
                            with winreg.OpenKey(root, subkey_name) as subkey:
                                name, _ = winreg.QueryValueEx(subkey, "DisplayName")
                            if isinstance(name, str) and name.strip():
                                found.setdefault(
                                    name.casefold(),
                                    InstalledApp(name.strip(), "", "registry"),
                                )
                        except (OSError, ValueError):
                            continue
            except OSError:
                continue
    return sorted(found.values(), key=lambda item: item.name.casefold())[:limit]


def user_search_roots() -> list[Path]:
    """Conservative search roots; never scans the whole disk by default."""
    home = Path.home()
    candidates = [home / name for name in ("Desktop", "Documents", "Downloads")]
    return [path for path in candidates if path.is_dir()]


def find_user_files(query: str, limit: int = 100) -> list[Path]:
    """Find names only in common user folders. Does not read file contents."""
    needle = query.casefold().strip()
    if not needle:
        return []
    matches: list[Path] = []
    skipped = {"appdata", ".git", ".venv", "node_modules", "__pycache__"}
    for root in user_search_roots():
        for current, dirs, files in os.walk(root):
            dirs[:] = [name for name in dirs if name.casefold() not in skipped]
            for name in [*dirs, *files]:
                if needle in name.casefold():
                    matches.append(Path(current) / name)
                    if len(matches) >= limit:
                        return matches
    return matches


def match_start_menu_app(query: str) -> InstalledApp | None:
    """Return one unambiguous Start Menu shortcut match; never runs shell text."""
    needle = query.casefold().strip()
    if not needle:
        return None
    candidates = [
        app for app in installed_apps()
        if app.source == "start_menu" and needle in app.name.casefold() and app.target
    ]
    if len(candidates) == 1:
        return candidates[0]
    exact = [app for app in candidates if app.name.casefold() == needle]
    return exact[0] if len(exact) == 1 else None
