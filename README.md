# DESKTOP AI

Local-first Windows desktop companion. This is the first development scaffold, not yet a full computer-control agent.

## Features in this foundation
- PySide6 desktop control center and selectable animal avatar.
- Local Ollama chat over localhost; no cloud API key.
- CPU, RAM and C: drive overview.
- Persistent per-capability permissions (automatic / ask / disabled).
- Rotating logs and basic tests.
- AI output is text only: no generated shell commands are executed.

## Requirements
Windows 10/11, Python 3.11+ (64-bit). For chat, install Ollama and pull a local model.

## Setup
Run PowerShell from the cloned repository:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
```

See docs/ARCHITECTURE.md and docs/ROADMAP.md.
