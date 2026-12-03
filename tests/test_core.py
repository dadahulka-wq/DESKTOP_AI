import json
from desktop_ai.core import PermissionManager, Settings


def test_permission_policy():
    policy = PermissionManager(
        {"open_app": "ask", "delete": "off", "metrics": "auto"}
    )
    assert policy.decide("open_app") == (True, True)
    assert policy.decide("delete") == (False, False)
    assert policy.decide("metrics") == (True, False)
    assert policy.decide("unknown") == (False, False)


def test_settings_round_trip(monkeypatch, tmp_path):
    monkeypatch.setattr("desktop_ai.core.data_dir", lambda: tmp_path)
    settings = Settings()
    assert settings.permissions["inspect_apps"] == "ask"
    settings.pet = "fox"
    settings.pet_visible = False
    settings.permissions["launch_apps"] = "auto"
    settings.save()

    loaded = Settings.load()
    assert loaded.pet == "fox"
    assert loaded.pet_visible is False
    assert loaded.permissions["launch_apps"] == "auto"


def test_unknown_permissions_default_to_disabled():
    policy = PermissionManager({"launch_apps": "ask"})
    assert policy.decide("unknown_capability") == (False, False)


def test_settings_migrates_original_qwen_default(monkeypatch, tmp_path):
    monkeypatch.setattr("desktop_ai.core.data_dir", lambda: tmp_path)
    (tmp_path / "settings.json").write_text(
        json.dumps({"ollama_model": "qwen2.5:3b"}), encoding="utf-8"
    )

    loaded = Settings.load()

    assert loaded.ollama_model == "qwen3.5:4b"
