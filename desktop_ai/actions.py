from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote


@dataclass(frozen=True)
class AppAction:
    key: str
    label: str
    target: str
    kind: str = "executable"


# Only fixed, reviewed targets are allowed. Never pass model-generated text to a shell.
APP_REGISTRY = {
    "calculator": AppAction("calculator", "Kalkulačka", "calc.exe"),
    "task_manager": AppAction("task_manager", "Správce úloh", "taskmgr.exe"),
    "notepad": AppAction("notepad", "Poznámkový blok", "notepad.exe"),
    "explorer": AppAction("explorer", "Průzkumník souborů", "explorer.exe"),
    "fortnite": AppAction(
        "fortnite", "Fortnite (Epic Games Launcher)",
        "com.epicgames.launcher://apps/Fortnite?action=launch&silent=true", "uri",
    ),
}


ALIASES = {
    "calculator": ("kalkulačku", "kalkulacku", "kalkulačka", "kalkulacka", "calculator"),
    "task_manager": ("správce úloh", "spravce uloh", "správce uloh", "task manager", "taskmgr"),
    "notepad": ("poznámkový blok", "poznamkovy blok", "notepad"),
    "explorer": ("průzkumník", "pruzkumnik", "průzkumník souborů", "explorer"),
    "fortnite": ("fortnite",),
    "tlauncher": ("tlauncher", "t launcher"),
}


def detect_app_action(message: str) -> AppAction | None:
    text = " ".join(message.casefold().strip().split())
    if not any(word in text for word in ("otevři", "otevri", "spusť", "spust", "zapni", "launch", "open")):
        return None
    for key, aliases in ALIASES.items():
        if any(alias in text for alias in aliases):
            if key == "tlauncher":
                shortcut = find_tlauncher_shortcut()
                if shortcut:
                    return AppAction("tlauncher", "TLauncher", str(shortcut), "shortcut")
                return AppAction("tlauncher", "TLauncher", "", "missing")
            return APP_REGISTRY.get(key)
    return None


def find_tlauncher_shortcut() -> Path | None:
    roots = (
        Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
    )
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for shortcut in root.rglob("*.lnk"):
                if shortcut.stem.casefold() in {"tlauncher", "t launcher"}:
                    return shortcut
        except OSError:
            continue
    return None


def launch_app(action: AppAction) -> None:
    if action.kind == "missing":
        raise FileNotFoundError(
            "Zástupce TLauncher nebyl nalezen v nabídce Start. "
            "Zkontroluj instalaci; aplikace nic nestahuje ani nespouští neověřený soubor."
        )
    if action.kind == "uri":
        os.startfile(action.target)  # Windows opens the registered Epic Games Launcher URI.
    elif action.kind == "shortcut":
        os.startfile(action.target)
    else:
        subprocess.Popen([action.target], shell=False)
