from desktop_ai.actions import detect_app_action


def test_detects_calculator_request():
    action = detect_app_action("Otevři kalkulačku")
    assert action is not None
    assert action.key == "calculator"
    assert action.operation == "launch"


def test_detects_task_manager_request():
    action = detect_app_action("otevři správce úloh")
    assert action is not None
    assert action.key == "task_manager"


def test_detects_fortnite_request():
    action = detect_app_action("Spusť Fortnite")
    assert action is not None
    assert action.key == "fortnite"
    assert action.kind == "uri"


def test_detects_close_fortnite_request():
    action = detect_app_action("zavři hru fortnite")
    assert action is not None
    assert action.key == "fortnite"
    assert action.operation == "close"


def test_detects_close_calculator_request():
    action = detect_app_action("zavři kalkulačku")
    assert action is not None
    assert action.key == "calculator"
    assert action.operation == "close"


def test_ignores_non_action_chat():
    assert detect_app_action("Co umíš dělat?") is None


def test_does_not_accept_arbitrary_command():
    assert detect_app_action("spusť powershell a smaž soubory") is None
