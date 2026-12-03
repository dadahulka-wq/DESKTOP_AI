from __future__ import annotations

import ctypes
import re
from ctypes import wintypes
from dataclasses import dataclass

if not hasattr(ctypes, "WinDLL"):
    WinDLL = None
else:
    WinDLL = ctypes.WinDLL

LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_GETITEMPOSITION = LVM_FIRST + 16
LVM_GETITEMTEXTW = LVM_FIRST + 115
LVM_SETITEMPOSITION32 = LVM_FIRST + 49


class LVITEMW(ctypes.Structure):
    _fields_ = [
        ("mask", wintypes.UINT),
        ("iItem", ctypes.c_int),
        ("iSubItem", ctypes.c_int),
        ("state", wintypes.UINT),
        ("stateMask", wintypes.UINT),
        ("pszText", wintypes.LPWSTR),
        ("cchTextMax", ctypes.c_int),
        ("iImage", ctypes.c_int),
        ("lParam", ctypes.c_ssize_t),
        ("iIndent", ctypes.c_int),
        ("iGroupId", ctypes.c_int),
        ("cColumns", wintypes.UINT),
        ("puColumns", ctypes.POINTER(wintypes.UINT)),
        ("piColFmt", ctypes.POINTER(ctypes.c_int)),
        ("iGroup", ctypes.c_int),
    ]


@dataclass(frozen=True)
class DesktopIcon:
    name: str
    index: int
    x: int
    y: int


@dataclass(frozen=True)
class IconMove:
    source: DesktopIcon
    target: DesktopIcon
    destination_x: int
    destination_y: int


def _desktop_list_view() -> int:
    if WinDLL is None:
        raise OSError("Přesouvání ikon je dostupné pouze ve Windows.")
    user32 = WinDLL("user32", use_last_error=True)
    find_window = user32.FindWindowW
    find_window.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    find_window.restype = wintypes.HWND
    find_child = user32.FindWindowExW
    find_child.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    find_child.restype = wintypes.HWND

    progman = find_window("Progman", None)
    view = find_child(progman, None, "SHELLDLL_DefView", None) if progman else None
    if not view:
        handles: list[int] = []
        enum_windows = user32.EnumWindows
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def inspect(hwnd: int, _param: int) -> bool:
            candidate = find_child(hwnd, None, "SHELLDLL_DefView", None)
            if candidate:
                handles.append(candidate)
                return False
            return True

        callback = callback_type(inspect)
        enum_windows(callback, 0)
        view = handles[0] if handles else None

    list_view = find_child(view, None, "SysListView32", "FolderView") if view else None
    if not list_view:
        raise OSError("Nepodařilo se najít seznam ikon plochy Windows.")
    return int(list_view)


def _send(hwnd: int, message: int, wparam: int = 0, lparam: int = 0) -> int:
    user32 = WinDLL("user32", use_last_error=True)
    send_message = user32.SendMessageW
    send_message.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    send_message.restype = ctypes.c_ssize_t
    return int(send_message(hwnd, message, wparam, lparam))


def list_desktop_icons() -> list[DesktopIcon]:
    hwnd = _desktop_list_view()
    count = _send(hwnd, LVM_GETITEMCOUNT)
    icons: list[DesktopIcon] = []
    for index in range(count):
        buffer = ctypes.create_unicode_buffer(512)
        item = LVITEMW()
        item.iSubItem = 0
        item.pszText = ctypes.cast(buffer, wintypes.LPWSTR)
        item.cchTextMax = len(buffer)
        _send(hwnd, LVM_GETITEMTEXTW, index, ctypes.addressof(item))
        point = wintypes.POINT()
        _send(hwnd, LVM_GETITEMPOSITION, index, ctypes.addressof(point))
        name = buffer.value.strip()
        if name:
            icons.append(DesktopIcon(name, index, point.x, point.y))
    return icons


def _normalize(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "", value.casefold())
    for ending in ("ovi", "ovi", "u", "a", "y", "e"):
        if value.endswith(ending) and len(value) > len(ending) + 2:
            value = value[:-len(ending)]
            break
    return value


def _resolve_icon(query: str, icons: list[DesktopIcon]) -> DesktopIcon:
    needle = _normalize(query)
    if not needle:
        raise ValueError("Název ikony nesmí být prázdný.")
    exact = [icon for icon in icons if _normalize(icon.name) == needle]
    matches = exact or [
        icon for icon in icons
        if needle in _normalize(icon.name) or _normalize(icon.name) in needle
    ]
    if not matches:
        raise LookupError(f"Na ploše jsem nenašel ikonu „{query}“.")
    if len(matches) > 1:
        names = ", ".join(icon.name for icon in matches[:6])
        raise LookupError(f"Název „{query}“ není jednoznačný. Nalezeno: {names}.")
    return matches[0]


def plan_icon_move(source_query: str, target_query: str) -> IconMove:
    icons = list_desktop_icons()
    source = _resolve_icon(source_query, icons)
    target = _resolve_icon(target_query, icons)
    if source.index == target.index:
        raise ValueError("Nemohu přesunout ikonu vedle sebe samotné.")
    # Use the usual desktop icon grid spacing and choose the nearest free cell
    # immediately to the right of the target, falling back to the next row.
    xs = sorted({icon.x for icon in icons})
    ys = sorted({icon.y for icon in icons})
    dx = min((b - a for a, b in zip(xs, xs[1:]) if b > a), default=80)
    dy = min((b - a for a, b in zip(ys, ys[1:]) if b > a), default=90)
    dx = max(64, min(dx, 140))
    dy = max(72, min(dy, 150))
    occupied = {(icon.x, icon.y) for icon in icons if icon.index != source.index}
    candidates = [
        (target.x + dx, target.y),
        (target.x - dx, target.y),
        (target.x, target.y + dy),
        (target.x, target.y - dy),
        (target.x + dx, target.y + dy),
        (target.x - dx, target.y + dy),
    ]
    destination = next((point for point in candidates if point not in occupied), None)
    if destination is None:
        raise RuntimeError("V okolí cílové ikony není volné místo.")
    return IconMove(source, target, *destination)


def move_desktop_icon_near(source_query: str, target_query: str) -> IconMove:
    plan = plan_icon_move(source_query, target_query)
    hwnd = _desktop_list_view()
    point = wintypes.POINT(plan.destination_x, plan.destination_y)
    _send(hwnd, LVM_SETITEMPOSITION32, plan.source.index, ctypes.addressof(point))
    # Read back the shell's actual position; Windows may snap to its icon grid.
    updated = next(
        (icon for icon in list_desktop_icons() if icon.name == plan.source.name),
        None,
    )
    if updated is None or (updated.x, updated.y) == (plan.source.x, plan.source.y):
        raise RuntimeError("Windows přesun ikony nepotvrdil. Zkontroluj, zda není zapnuté automatické uspořádání ikon.")
    return plan
