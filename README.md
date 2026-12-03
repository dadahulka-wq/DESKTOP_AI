# DESKTOP AI

Local-first Windows desktop companion with a desktop pet, a control-center window, and a system-tray background mode.

## Current foundation

- Independent draggable desktop pet overlay.
- Main control-center window with Home, AI chat, PC status, Permissions, and Settings pages.
- Closing the main window hides it; the pet and system-tray icon remain available.
- Tray menu can reopen the main window, show/hide the pet, or explicitly exit the app.
- Pet visibility and selected animal persist between launches.
- Local Ollama chat restricted to a loopback address.
- Read-only CPU, RAM, and C: drive overview.
- Persistent per-capability permissions (automatic / ask / disabled).
- Rotating logs and basic tests.
- AI output is text only: generated shell commands are never executed.

## Requirements

Windows 10/11, Python 3.11+ (64-bit). For chat, install Ollama and pull a local model.

## Setup

Run PowerShell from the cloned repository:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
```

## Background behavior

The app stays in the Windows notification area after the main window is closed. Use the tray icon or the desktop pet to reopen it. To fully exit, choose **Ukončit DESKTOP AI** from the tray menu or the pet context menu. The app does not hide itself from Task Manager or block normal Windows controls.

See docs/ARCHITECTURE.md and docs/ROADMAP.md.
