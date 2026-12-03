# Architecture

- ui.py: PySide6 control center, worker thread, system-tray menu, and application lifecycle.
- pet.py: independent, draggable, translucent desktop companion overlay.
- core.py: persistent settings, permission policy, rotating logs.
- ai.py: Ollama adapter restricted to localhost.
- system.py: read-only system metrics.

## Background lifecycle

The QApplication remains active when the main window is hidden. Closing the main window hides it to the notification area; the desktop pet is a separate top-level window. The tray and pet offer explicit commands to reopen the main window, hide the pet, or exit the application. Normal Windows process controls remain available.

## Safety boundary

Model output is untrusted text and is never executed. Permission settings are groundwork only in this version. Future actions must use typed, allowlisted tools, validate arguments, check permissions, request confirmation when configured, and log outcomes. Unknown capabilities default to denied.

## Performance

No model is loaded by the application at startup. The UI polls basic system metrics every six seconds. AI inference starts only after the user sends a chat message. The pet overlay uses a single lightweight Qt widget.
