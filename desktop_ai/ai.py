from __future__ import annotations
import json
import urllib.error
import urllib.request

class LocalAIError(RuntimeError): pass

class OllamaClient:
    """Minimal Ollama chat adapter; endpoint is expected to be loopback/local."""
    def __init__(self, url: str, model: str, timeout: int = 120):
        self.url, self.model, self.timeout = url.rstrip("/"), model.strip(), timeout
    def chat(self, prompt: str) -> str:
        if not self.model: raise LocalAIError("Nastav název lokálního modelu v Nastavení.")
        if not self.url.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]")):
            raise LocalAIError("Z bezpečnostních důvodů je povolen pouze lokální Ollama server.")
        body = json.dumps({"model":self.model,"stream":False,"messages":[
            {"role":"system","content":"Jsi lokální desktopový asistent. Nikdy netvrď, že jsi provedl akci, pokud ji aplikace nepotvrdila. Nevykonávej ani nepředstírej spouštění příkazů."},
            {"role":"user","content":prompt}]}).encode()
        req = urllib.request.Request(self.url + "/api/chat", data=body,
            headers={"Content-Type":"application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LocalAIError("Nelze se spojit s lokálním Ollama serverem. Zkontroluj, zda běží.") from exc
        answer = data.get("message", {}).get("content", "")
        if not isinstance(answer, str) or not answer.strip():
            raise LocalAIError("Lokální model vrátil prázdnou odpověď.")
        return answer.strip()
