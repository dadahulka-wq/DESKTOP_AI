from __future__ import annotations
import json
import logging
from logging.handlers import RotatingFileHandler
from dataclasses import dataclass, field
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
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    permissions: dict[str, Mode] = field(default_factory=lambda: {
        "launch_apps":"ask", "read_user_files":"ask", "organize_desktop":"ask",
        "delete_files":"off", "install_software":"off", "change_system_settings":"off"
    })
    @classmethod
    def load(cls) -> "Settings":
        path = data_dir() / "settings.json"
        if not path.exists(): return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            result = cls()
            for key in ("pet", "ollama_url", "ollama_model"):
                if isinstance(raw.get(key), str): setattr(result, key, raw[key])
            for key in result.permissions:
                mode = raw.get("permissions", {}).get(key)
                if mode in ("auto", "ask", "off"): result.permissions[key] = mode
            return result
        except (OSError, ValueError, TypeError):
            return cls()
    def save(self) -> None:
        target = data_dir() / "settings.json"
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.__dict__, indent=2), encoding="utf-8")
        tmp.replace(target)

class PermissionManager:
    def __init__(self, permissions: dict[str, Mode]): self.permissions = permissions
    def decide(self, capability: str) -> tuple[bool, bool]:
        mode = self.permissions.get(capability, "off")
        return (True, False) if mode == "auto" else ((True, True) if mode == "ask" else (False, False))
    def update(self, capability: str, mode: Mode) -> None:
        if capability not in self.permissions: raise KeyError(capability)
        if mode not in ("auto", "ask", "off"): raise ValueError(mode)
        self.permissions[capability] = mode

def configure_logging() -> None:
    handler = RotatingFileHandler(data_dir() / "desktop-ai.log", maxBytes=1_000_000,
                                  backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
