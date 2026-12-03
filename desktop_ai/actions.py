from __future__ import annotations

import ctypes
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from ctypes import wintypes


@dataclass(frozen=True)
class AppAction:
    key: str
    label: str
    target: str
    kind: str = "executable"
    operation: str = "launch"


APP_REGISTRY = {
    "calculator": AppAction("calculator", "Kalkulačka", "calc.exe"),
    "task_manager": AppAction("task_manager", "Správce úloh", "taskmgr.exe"),
    "notepad": AppAction("notepad", "Poznámkový blok", "notepad.exe"),
    "explorer": AppAction("explorer", "Průzkumník", "explorer.exe"),
    "fortnite": AppAction(
        "fortnite", "Fortnite",
        "com.epicgames.launcher://apps/Fortnite?action=launch&silent=true", "uri",
    ),
}

# Close only the named application's main windows. No arbitrary process names from the model.
CLOSE_PROCESS_NAMES = {
    "calculator": ("CalculatorApp.exe", "Calculator.exe"),
    "task_manager": ("Taskmgr.exe",),
    "notepad": ("notepad.exe",),
    "explorer": ("explorer.exe",),
    "fortnite": ("FortniteClient-Win64-Shipping.exe",),
    "tlauncher": ("TLauncher.exe", "javaw.exe"),
}

ALIASES = {
    "calculator": ("kalkulačku", "kalkulacku", "kalkulačka", "kalkulacka", "calculator"),
    "task_manager": ("správce úloh", "spravce uloh", "task manager", "taskmgr"),
    "notepad": ("poznámkový blok", "poznamkovy blok", "notepad"),
    "explorer": ("průzkumník", "pruzkumnik", "průzkumník souborů", "explorer"),
    "fortnite": ("fortnite", "hru fortnite"),
    "tlauncher": ("tlauncher", "t launcher"),
}

OPEN_WORDS = ("otevři", "otevri", "spusť", "spust", "zapni", "launch", "open")
CLOSE_WORDS = ("zavři", "zavri", "ukonči", "ukonci", "vypni", "close", "quit", "ukončení")


def detect_app_action(message: str) -> AppAction | None:
    text = " ".join(message.casefold().strip().split())
    operation = "close" if any(word in text for word in CLOSE_WORDS) else "launch"
    if operation == "launch" and not any(word in text for word in OPEN_WORDS):
        return None

    for key, aliases in ALIASES.items():
        if any(alias in text for alias in aliases):
            if key == "tlauncher" and operation == "launch":
                shortcut = find_tlauncher_shortcut()
                if shortcut:
                    return AppAction("tlauncher", "TLauncher", str(shortcut), "shortcut")
                return AppAction("tlauncher", "TLauncher", "", "missing")
            if operation == "close":
                return AppAction(key, APP_REGISTRY.get(key, AppAction(key, "TLauncher", "")).label,
                                 "", "process", "close")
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
            "Zástupce TLauncher nebyl nalezen v nabídce Start. Zkontroluj instalaci."
        )
    if action.kind == "uri":
        os.startfile(action.target)
    elif action.kind == "shortcut":
        os.startfile(action.target)
    elif action.kind == "executable":
        subprocess.Popen([action.target], shell=False)
    else:
        raise ValueError("Neznámý typ akce.")


def close_app(action: AppAction) -> int:
    """Ask Windows to close visible windows belonging to a fixed allowlisted app."""
    if os.name != "nt":
        raise OSError("Zavírání aplikací je podporováno pouze ve Windows.")

    process_names = CLOSE_PROCESS_NAMES.get(action.key)
    if not process_names:
        raise ValueError("Tato aplikace nemá povolenou akci zavření.")

    user32 = ctypes.windll.user32
    enum_windows = user32.EnumWindows
    enum_windows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM),
                             wintypes.LPARAM]
    enum_windows.restype = wintypes.BOOL
    get_pid = user32.GetWindowThreadProcessId
    post_message = user32.PostMessageW
    is_visible = user32.IsWindowVisible
    WM_CLOSE = 0x0010
    wanted = {name.casefold() for name in process_names}
    sent = 0

    import psutil

    pids = set()
    for process in psutil.process_iter(("pid", "name")):
        try:
            if (process.info.get("name") or "").casefold() in wanted:
                pids.add(process.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _):
        nonlocal sent
        if not is_visible(hwnd):
            return True
        pid = wintypes.DWORD()
        get_pid(hwnd, ctypes.byref(pid))
        if pid.value in pids and post_message(hwnd, WM_CLOSE, 0, 0):
            sent += 1
        return True

    enum_windows(callback, 0)
    return sent
