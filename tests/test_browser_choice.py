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


@pytest.fixture
def mac_browsers(monkeypatch):
    installed = {}
    monkeypatch.setattr(browser_choice.sys, "platform", "darwin")
    monkeypatch.setattr(browser_choice, "_default_mac_browser", lambda: None)
    monkeypatch.setattr(browser_choice, "_mac_executable", lambda browser, default_app=None: installed.get(browser))
    monkeypatch.setattr(browser_choice, "_bundled_chromium", lambda: None)
    return installed


def test_mac_preference_and_fallback(monkeypatch, mac_browsers, tmp_path):
    mac_browsers.update(chrome="/Applications/Chrome", edge="/Applications/Edge")
    monkeypatch.setattr(browser_choice, "_default_mac_browser", lambda: ("edge", tmp_path))
    monkeypatch.setattr(browser_choice, "_bundled_chromium", lambda: "/bundle/Chromium")
    assert browser_choice.select_browser("auto") == ("edge", "/Applications/Edge")
    assert browser_choice.select_browser("chrome") == ("chrome", "/Applications/Chrome")
    del mac_browsers["edge"]
    assert browser_choice.select_browser("auto") == ("chrome", "/Applications/Chrome")
    mac_browsers.clear()
    assert browser_choice.select_browser("auto") == ("chromium", "/bundle/Chromium")
    with pytest.raises(FileNotFoundError, match="Microsoft Edge"):
        browser_choice.select_browser("edge")


def test_mac_lite_without_supported_browser(mac_browsers):
    with pytest.raises(FileNotFoundError, match="含浏览器的 Mac 版本"):
        browser_choice.select_browser("auto")


def test_bundled_chromium_requires_standalone(monkeypatch, tmp_path):
    binary = tmp_path / "Chromium.app" / "Contents" / "MacOS" / "Chromium"
    binary.parent.mkdir(parents=True)
    binary.touch(mode=0o755)
    monkeypatch.setenv("BOSS_MAC_APP_HELPERS", str(tmp_path))
    monkeypatch.delenv("BOSS_TAURI_STANDALONE", raising=False)
    assert browser_choice._bundled_chromium() is None
    monkeypatch.setenv("BOSS_TAURI_STANDALONE", "1")
    assert browser_choice._bundled_chromium() == str(binary)
