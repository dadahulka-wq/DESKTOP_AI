from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Literal

Mode = Literal["auto", "ask", "off"]


def data_dir() -> Path:
    path = Path.home() / "AppData" / "Local" / "DesktopAI"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class Settings:
    pet: str = "meerkat"
    pet_visible: bool = True
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:4b"
    permissions: dict[str, Mode] = field(default_factory=lambda: {
        "launch_apps": "ask",
        "inspect_apps": "ask",
        "close_apps": "ask",
        "read_user_files": "ask",
        "organize_desktop": "ask",
        "delete_files": "off",
        "install_software": "off",
        "change_system_settings": "off",
    })

    @classmethod
    def load(cls) -> Settings:
        path = data_dir() / "settings.json"
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls()
            result = cls()
            for key in ("pet", "ollama_url", "ollama_model"):
                if isinstance(raw.get(key), str):
                    setattr(result, key, raw[key])
            # Migrate the original lightweight default to the stronger model.
            if result.ollama_model == "qwen2.5:3b":
                result.ollama_model = "qwen3.5:4b"
            if isinstance(raw.get("pet_visible"), bool):
                result.pet_visible = raw["pet_visible"]
            supplied = raw.get("permissions", {})
            if isinstance(supplied, dict):
                for key in result.permissions:
                    mode = supplied.get(key)
                    if mode in ("auto", "ask", "off"):
                        result.permissions[key] = mode
            return result
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def save(self) -> None:
        target = data_dir() / "settings.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.__dict__, indent=2), encoding="utf-8")
        temporary.replace(target)


class PermissionManager:
    def __init__(self, permissions: dict[str, Mode]):
        self.permissions = permissions

    def decide(self, capability: str) -> tuple[bool, bool]:
        mode = self.permissions.get(capability, "off")
        if mode == "auto":
            return True, False
        if mode == "ask":
            return True, True
        return False, False

    def update(self, capability: str, mode: Mode) -> None:
        if capability not in self.permissions:
            raise KeyError(capability)
        if mode not in ("auto", "ask", "off"):
            raise ValueError(mode)
        self.permissions[capability] = mode


def configure_logging() -> None:
    handler = RotatingFileHandler(
        data_dir() / "desktop-ai.log",
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
