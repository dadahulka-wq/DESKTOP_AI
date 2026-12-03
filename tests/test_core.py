from desktop_ai.core import PermissionManager, Settings

def test_permission_policy():
    p=PermissionManager({"open_app":"ask","delete":"off","metrics":"auto"})
    assert p.decide("open_app") == (True,True)
    assert p.decide("delete") == (False,False)
    assert p.decide("metrics") == (True,False)
    assert p.decide("unknown") == (False,False)

def test_settings_round_trip(monkeypatch,tmp_path):
    monkeypatch.setattr("desktop_ai.core.data_dir",lambda:tmp_path)
    s=Settings(); s.pet="fox"; s.permissions["launch_apps"]="auto"; s.save()
    loaded=Settings.load()
    assert loaded.pet=="fox"
    assert loaded.permissions["launch_apps"]=="auto"
