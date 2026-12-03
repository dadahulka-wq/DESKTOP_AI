from desktop_ai.desktop_icons import DesktopIcon, _normalize, _resolve_icon


def test_normalize_handles_czech_case_and_inflection():
    assert _normalize("Robloxu") == "roblox"
    assert _normalize("FORTNITE") == "fortnite"


def test_resolve_icon_matches_czech_inflected_game_name():
    icons = [
        DesktopIcon("Fortnite", 0, 0, 0),
        DesktopIcon("Roblox", 1, 80, 0),
    ]

    assert _resolve_icon("Robloxu", icons) == icons[1]


def test_resolve_icon_rejects_ambiguous_partial_name():
    icons = [
        DesktopIcon("Fortnite Launcher", 0, 0, 0),
        DesktopIcon("Fortnite Editor", 1, 80, 0),
    ]

    try:
        _resolve_icon("Fortnite", icons)
    except LookupError as exc:
        assert "není jednoznačný" in str(exc)
    else:
        raise AssertionError("Ambiguous icon names must be rejected")
