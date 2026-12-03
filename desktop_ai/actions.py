from __future__ import annotations

import ctypes
import os
import subprocess
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path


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

# Close only processes/windows belonging to explicitly supported applications.
# Explorer is intentionally excluded because it also hosts the Windows shell.
CLOSE_PROCESS_NAMES = {
    "calculator": ("CalculatorApp.exe", "Calculator.exe"),
    "task_manager": ("Taskmgr.exe",),
    "notepad": ("notepad.exe",),
    "fortnite": ("FortniteClient-Win64-Shipping.exe",),
    "tlauncher": ("TLauncher.exe",),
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
                label = APP_REGISTRY.get(key, AppAction(key, "TLauncher", "")).label
                return AppAction(key, label, "", "process", "close")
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
    """Ask Windows to close a visible allowlisted app window; never force-kill."""
    if os.name != "nt":
        raise OSError("Zavírání aplikací je podporováno pouze ve Windows.")

    process_names = CLOSE_PROCESS_NAMES.get(action.key)
    if not process_names:
        raise ValueError("Tato aplikace nemá povolenou akci zavření.")

    import psutil

    # Keep process identity so a UWP Calculator window can be matched to its
    # ApplicationFrameHost top-level window rather than only its child process.
    processes: dict[int, str] = {}
    for process in psutil.process_iter(("pid", "name")):
        try:
            pid = process.info.get("pid")
            name = process.info.get("name") or ""
            if pid is not None and name:
                processes[pid] = name.casefold()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    wanted = {name.casefold() for name in process_names}
    target_pids = {pid for pid, name in processes.items() if name in wanted}
    calculator_running = action.key == "calculator" and bool(target_pids)
    if action.key == "calculator" and calculator_running:
        target_pids.update(
            pid for pid, name in processes.items()
            if name == "applicationframehost.exe"
        )

    if not target_pids:
        return 0

    user32 = ctypes.windll.user32
    enum_windows = user32.EnumWindows
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    enum_windows.argtypes = [callback_type, wintypes.LPARAM]
    enum_windows.restype = wintypes.BOOL
    get_pid = user32.GetWindowThreadProcessId
    post_message = user32.PostMessageW
    is_visible = user32.IsWindowVisible
    get_window_text = user32.GetWindowTextW
    WM_CLOSE = 0x0010
    sent = 0

    @callback_type
    def callback(hwnd, _):
        nonlocal sent
        if not is_visible(hwnd):
            return True

        pid = wintypes.DWORD()
        get_pid(hwnd, ctypes.byref(pid))
        owner_pid = pid.value
        owner_name = processes.get(owner_pid, "")

        belongs_to_target = owner_pid in target_pids and owner_pid not in {
            pid for pid, name in processes.items()
            if name == "applicationframehost.exe"
        }
        if action.key == "calculator" and owner_name == "applicationframehost.exe":
            title_buffer = ctypes.create_unicode_buffer(256)
            get_window_text(hwnd, title_buffer, len(title_buffer))
            title = title_buffer.value.strip().casefold()
            belongs_to_target = calculator_running and title in {"calculator", "kalkulačka"}

        if belongs_to_target and post_message(hwnd, WM_CLOSE, 0, 0):
            sent += 1
        return True

    enum_windows(callback, 0)
    return sent
