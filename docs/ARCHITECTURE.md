# Architecture

- ui.py: PySide6 desktop shell and a worker thread for slow model calls.
- core.py: persistent settings, permission policy, rotating logs.
- ai.py: Ollama adapter restricted to localhost.
- system.py: read-only system metrics.

## Safety boundary
Model output is untrusted text and is never executed. Permission settings are groundwork only in this version. Future actions must use typed, allowlisted tools, validate arguments, check permissions, request confirmation when configured, and log outcomes. Unknown capabilities default to denied.

## Performance
No model is loaded by the application at startup. The UI polls basic system metrics every six seconds. AI inference starts only after the user sends a chat message.
