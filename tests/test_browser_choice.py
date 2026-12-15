import pytest

from boss_zhipin.website_oper import browser_choice


@pytest.fixture
def windows_browsers(monkeypatch):
    installed = {"edge": r"C:\Edge\msedge.exe", "chrome": r"C:\Chrome\chrome.exe"}
    monkeypatch.setattr(browser_choice.sys, "platform", "win32")
    monkeypatch.setattr(browser_choice, "_windows_executable", installed.get)
    return installed


def test_auto_prefers_supported_system_default(monkeypatch, windows_browsers):
    monkeypatch.setattr(browser_choice, "_default_windows_browser", lambda: "chrome")
    assert browser_choice.select_browser("auto") == ("chrome", windows_browsers["chrome"])


def test_auto_falls_back_when_default_is_unsupported(monkeypatch, windows_browsers):
    monkeypatch.setattr(browser_choice, "_default_windows_browser", lambda: None)
    assert browser_choice.select_browser("auto") == ("edge", windows_browsers["edge"])
    del windows_browsers["edge"]
    assert browser_choice.select_browser("auto") == ("chrome", windows_browsers["chrome"])
    windows_browsers.clear()
    with pytest.raises(FileNotFoundError, match="Microsoft Edge"):
        browser_choice.select_browser("auto")


def test_manual_choice_does_not_silently_fall_back(windows_browsers):
    assert browser_choice.select_browser("chrome") == ("chrome", windows_browsers["chrome"])
    del windows_browsers["edge"]
    with pytest.raises(FileNotFoundError, match="Microsoft Edge"):
        browser_choice.select_browser("edge")
