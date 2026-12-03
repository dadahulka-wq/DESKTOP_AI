from __future__ import annotations

import ctypes
import re
from ctypes import wintypes
from dataclasses import dataclass

LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_GETITEMPOSITION = LVM_FIRST + 16
LVM_GETITEMTEXTW = LVM_FIRST + 115
LVM_SETITEMPOSITION32 = LVM_FIRST + 49
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT_RESERVE = 0x3000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04


class LVITEMW(ctypes.Structure):
    _fields_ = [
        ("mask", wintypes.UINT), ("iItem", ctypes.c_int),
        ("iSubItem", ctypes.c_int), ("state", wintypes.UINT),
        ("stateMask", wintypes.UINT), ("pszText", wintypes.LPWSTR),
        ("cchTextMax", ctypes.c_int), ("iImage", ctypes.c_int),
        ("lParam", ctypes.c_ssize_t), ("iIndent", ctypes.c_int),
        ("iGroupId", ctypes.c_int), ("cColumns", wintypes.UINT),
        ("puColumns", ctypes.POINTER(wintypes.UINT)),
        ("piColFmt", ctypes.POINTER(ctypes.c_int)), ("iGroup", ctypes.c_int),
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


class _RemoteMemory:
    """Allocate/read/write memory in Explorer, required by cross-process ListView messages."""

    def __init__(self, hwnd: int):
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel32.OpenProcess.restype = wintypes.HANDLE
        self.kernel32.VirtualAllocEx.argtypes = [
            wintypes.HANDLE, wintypes.LPVOID, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD
        ]
        self.kernel32.VirtualAllocEx.restype = wintypes.LPVOID
        self.kernel32.VirtualFreeEx.argtypes = [
            wintypes.HANDLE, wintypes.LPVOID, ctypes.c_size_t, wintypes.DWORD
        ]
        self.kernel32.VirtualFreeEx.restype = wintypes.BOOL
        self.kernel32.WriteProcessMemory.argtypes = [
            wintypes.HANDLE, wintypes.LPVOID, wintypes.LPCVOID, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t)
        ]
        self.kernel32.WriteProcessMemory.restype = wintypes.BOOL
        self.kernel32.ReadProcessMemory.argtypes = [
            wintypes.HANDLE, wintypes.LPCVOID, wintypes.LPVOID, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t)
        ]
        self.kernel32.ReadProcessMemory.restype = wintypes.BOOL
        self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel32.CloseHandle.restype = wintypes.BOOL
        self.user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
        ]
        self.user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        pid = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            raise OSError("Nepodařilo se zjistit proces Průzkumníka Windows.")
        self.handle = self.kernel32.OpenProcess(
            PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION,
            False, pid.value,
        )
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.allocations: list[int] = []

    def allocate(self, size: int) -> int:
        address = self.kernel32.VirtualAllocEx(
            self.handle, None, size, MEM_COMMIT_RESERVE, PAGE_READWRITE
        )
        if not address:
            raise ctypes.WinError(ctypes.get_last_error())
        self.allocations.append(int(address))
        return int(address)

    def write(self, address: int, data: bytes) -> None:
        written = ctypes.c_size_t()
        buffer = ctypes.create_string_buffer(data)
        ok = self.kernel32.WriteProcessMemory(
            self.handle, ctypes.c_void_p(address), buffer, len(data), ctypes.byref(written)
        )
        if not ok or written.value != len(data):
            raise ctypes.WinError(ctypes.get_last_error())

    def read(self, address: int, size: int) -> bytes:
        buffer = ctypes.create_string_buffer(size)
        read = ctypes.c_size_t()
        ok = self.kernel32.ReadProcessMemory(
            self.handle, ctypes.c_void_p(address), buffer, size, ctypes.byref(read)
        )
        if not ok or read.value != size:
            raise ctypes.WinError(ctypes.get_last_error())
        return buffer.raw

    def close(self) -> None:
        for address in reversed(self.allocations):
            self.kernel32.VirtualFreeEx(
                self.handle, ctypes.c_void_p(address), 0, MEM_RELEASE
            )
        if self.handle:
            self.kernel32.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def _desktop_list_view() -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    find_window = user32.FindWindowW
    find_window.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    find_window.restype = wintypes.HWND
    find_child = user32.FindWindowExW
    find_child.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    find_child.restype = wintypes.HWND

    progman = find_window("Progman", None)
    view = find_child(progman, None, "SHELLDLL_DefView", None) if progman else None
    if not view:
        found: list[int] = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def inspect(hwnd: int, _param: int) -> bool:
            candidate = find_child(hwnd, None, "SHELLDLL_DefView", None)
            if candidate:
                found.append(int(candidate))
                return False
            return True

        user32.EnumWindows(callback_type(inspect), 0)
        view = found[0] if found else None
    list_view = find_child(view, None, "SysListView32", "FolderView") if view else None
    if not list_view:
        raise OSError("Nepodařilo se najít seznam ikon plochy Windows.")
    return int(list_view)


def _send(hwnd: int, message: int, wparam: int = 0, lparam: int = 0) -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    send = user32.SendMessageW
    send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    send.restype = ctypes.c_ssize_t
    return int(send(hwnd, message, wparam, lparam))


def _get_text(hwnd: int, remote: _RemoteMemory, index: int) -> str:
    text_address = remote.allocate(1024)
    item_address = remote.allocate(ctypes.sizeof(LVITEMW))
    item = LVITEMW()
    item.iItem = index
    item.pszText = ctypes.cast(ctypes.c_void_p(text_address), wintypes.LPWSTR)
    item.cchTextMax = 512
    remote.write(item_address, bytes(item))
    _send(hwnd, LVM_GETITEMTEXTW, index, item_address)
    raw = remote.read(text_address, 1024)
    return raw.decode("utf-16-le", errors="ignore").split("\x00", 1)[0].strip()


def _get_position(hwnd: int, remote: _RemoteMemory, index: int) -> tuple[int, int]:
    point_address = remote.allocate(ctypes.sizeof(wintypes.POINT))
    _send(hwnd, LVM_GETITEMPOSITION, index, point_address)
    point = wintypes.POINT.from_buffer_copy(remote.read(point_address, ctypes.sizeof(wintypes.POINT)))
    return point.x, point.y


def list_desktop_icons() -> list[DesktopIcon]:
    hwnd = _desktop_list_view()
    count = _send(hwnd, LVM_GETITEMCOUNT)
    icons = []
    with _RemoteMemory(hwnd) as remote:
        for index in range(count):
            name = _get_text(hwnd, remote, index)
            x, y = _get_position(hwnd, remote, index)
            if name:
                icons.append(DesktopIcon(name, index, x, y))
    return icons


def _normalize(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "", value.casefold())
    for ending in ("ovi", "u", "a", "y", "e"):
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
    xs = sorted({icon.x for icon in icons})
    ys = sorted({icon.y for icon in icons})
    dx = max(64, min(min((b-a for a,b in zip(xs,xs[1:]) if b>a), default=80), 140))
    dy = max(72, min(min((b-a for a,b in zip(ys,ys[1:]) if b>a), default=90), 150))
    occupied = {(icon.x, icon.y) for icon in icons if icon.index != source.index}
    candidates = [
        (target.x + dx, target.y), (target.x - dx, target.y),
        (target.x, target.y + dy), (target.x, target.y - dy),
        (target.x + dx, target.y + dy), (target.x - dx, target.y + dy),
    ]
    destination = next((point for point in candidates if point not in occupied), None)
    if destination is None:
        raise RuntimeError("V okolí cílové ikony není volné místo.")
    return IconMove(source, target, *destination)


def move_desktop_icon_near(source_query: str, target_query: str) -> IconMove:
    plan = plan_icon_move(source_query, target_query)
    hwnd = _desktop_list_view()
    with _RemoteMemory(hwnd) as remote:
        point_address = remote.allocate(ctypes.sizeof(wintypes.POINT))
        point = wintypes.POINT(plan.destination_x, plan.destination_y)
        remote.write(point_address, bytes(point))
        _send(hwnd, LVM_SETITEMPOSITION32, plan.source.index, point_address)
    updated = next(
        (icon for icon in list_desktop_icons() if icon.name == plan.source.name),
        None,
    )
    if updated is None or (updated.x, updated.y) == (plan.source.x, plan.source.y):
        raise RuntimeError(
            "Windows přesun ikony nepotvrdil. Zkontroluj, zda není zapnuté automatické uspořádání ikon."
        )
    return plan
