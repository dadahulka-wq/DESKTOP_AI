from __future__ import annotations

import ast
import operator
import os
import subprocess
import time
import winreg
from pathlib import Path

_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def calculate_expression(expression: str) -> float:
    """Evaluate basic arithmetic only; never execute Python expressions."""
    normalized = (
        expression.replace(",", ".")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("x", "*")
        .replace("X", "*")
        .replace(":", "/")
    )
    tree = ast.parse(normalized, mode="eval")

    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ValueError("Moc vysoká mocnina.")
            result = _ALLOWED_OPERATORS[type(node.op)](left, right)
            if abs(result) > 1e100:
                raise ValueError("Výsledek je příliš velký.")
            return float(result)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
            return float(_ALLOWED_OPERATORS[type(node.op)](visit(node.operand)))
        raise ValueError("Podporuji pouze běžné matematické operace a čísla.")

    return visit(tree)


def open_calculator_and_type(expression: str) -> float:
    """Open Windows Calculator, target its window, and enter a validated expression."""
    result = calculate_expression(expression)
    from pywinauto import Desktop

    subprocess.Popen(["calc.exe"], shell=False)
    window = Desktop(backend="uia").window(title_re=".*(Calculator|Kalkulačka).*")
    window.wait("visible", timeout=12)
    window.set_focus()
    time.sleep(0.25)
    safe_expression = (
        expression.replace("x", "*").replace("X", "*")
        .replace("×", "*").replace(":", "/").replace("÷", "/")
    )
    window.type_keys(safe_expression + "{ENTER}", with_spaces=True)
    return result


def chrome_executable() -> Path | None:
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "")
            path = Path(value)
            if path.is_file():
                return path
    except OSError:
        pass

    candidates = (
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    )
    return next((path for path in candidates if path.is_file()), None)


def open_chrome_youtube_search(query: str, newest: bool = False) -> None:
    """Open a YouTube search in Chrome; optionally order results by upload date."""
    from urllib.parse import quote_plus

    executable = chrome_executable()
    if executable is None:
        raise FileNotFoundError("Google Chrome nebyl nalezen. Zkontroluj jeho instalaci.")
    if not query.strip():
        raise ValueError("Vyhledávací dotaz nesmí být prázdný.")
    url = f"https://www.youtube.com/results?search_query={quote_plus(query.strip())}"
    if newest:
        url += "&sp=CAI%253D"
    subprocess.Popen([str(executable), url], shell=False)


def open_chrome_youtube() -> None:
    open_chrome_youtube_search("YouTube")
