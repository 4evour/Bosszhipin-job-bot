"""应用内更新（Tauri updater）配置与 Python 接入的回归测试。

更新链路跨 Rust / Tauri 配置 / Python / 前端四层，最容易静默出错的是：
- wheel 与 standalone 两份权限 / 插件配置不同步；
- standalone 的 Rust binary 没把 updater feature 编进去；
- Python 构建 builder 时漏注册 updater / process 插件。
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_TAURI_DIR = REPO_ROOT / "src-tauri"
WHEEL_TAURI_DIR = REPO_ROOT / "src" / "boss_zhipin" / "tauri"

UPDATER_ENDPOINT = (
    "https://github.com/4evour/Bosszhipin-job-bot/releases/latest/download/latest.json"
)


def _standalone_conf() -> dict:
    return json.loads((SRC_TAURI_DIR / "tauri.conf.json").read_text(encoding="utf-8"))


def _wheel_conf() -> dict:
    return tomllib.loads((WHEEL_TAURI_DIR / "Tauri.toml").read_text(encoding="utf-8"))


def test_both_capabilities_grant_updater_and_process():
    toml_cap = tomllib.loads(
        (WHEEL_TAURI_DIR / "capabilities" / "default.toml").read_text(encoding="utf-8")
    )
    json_cap = json.loads(
        (SRC_TAURI_DIR / "capabilities" / "default.json").read_text(encoding="utf-8")
    )
    for permissions in (toml_cap["permissions"], json_cap["permissions"]):
        assert "updater:default" in permissions
        assert "process:default" in permissions


def test_standalone_and_wheel_updater_config_match():
    standalone = _standalone_conf()["plugins"]["updater"]
    wheel = _wheel_conf()["plugins"]["updater"]

    assert standalone["pubkey"] == wheel["pubkey"]
    assert standalone["endpoints"] == wheel["endpoints"] == [UPDATER_ENDPOINT]
    assert standalone["windows"]["installMode"] == wheel["windows"]["installMode"]
    assert standalone["pubkey"].strip()


def test_standalone_rust_binary_enables_updater_plugins():
    cargo = tomllib.loads((SRC_TAURI_DIR / "Cargo.toml").read_text(encoding="utf-8"))
    pytauri = cargo["dependencies"]["pytauri"]
    features = set(pytauri.get("features", []))
    assert {"plugin-updater", "plugin-process"} <= features
    # tauri-build 只从直接依赖收集插件权限文件；缺了这两个直接依赖时编译期
    # ACL 会报 "Permission updater:default not found"。
    assert "tauri-plugin-updater" in cargo["dependencies"]
    assert "tauri-plugin-process" in cargo["dependencies"]


def test_build_tauri_plugins_registers_updater_and_process():
    from boss_zhipin.tauri import _build_tauri_plugins

    plugins = _build_tauri_plugins()

    assert len(plugins) == 2


def test_app_info_reports_version_and_standalone(monkeypatch):
    from boss_zhipin import paths
    from boss_zhipin.tauri import _app_info

    monkeypatch.setattr(paths, "is_standalone", lambda: True)
    info = _app_info()

    assert info["standalone"] is True
    assert info["version"].count(".") >= 2

    monkeypatch.setattr(paths, "is_standalone", lambda: False)
    assert _app_info()["standalone"] is False
