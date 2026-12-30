from __future__ import annotations

import json
from pathlib import Path
import tomllib


REPO_ROOT = Path(__file__).parent.parent


def test_main_window_allows_html5_file_drag_and_drop():
    """Tauri v2 默认会拦截 OS 级拖拽；两种运行模式的窗口配置都要关闭它。"""
    standalone = json.loads(
        (REPO_ROOT / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
    )
    wheel = tomllib.loads(
        (REPO_ROOT / "src" / "boss_zhipin" / "tauri" / "Tauri.toml").read_text(
            encoding="utf-8"
        )
    )

    for windows in (standalone["app"]["windows"], wheel["app"]["windows"]):
        main_window = next(window for window in windows if window.get("label") == "main")
        assert main_window["dragDropEnabled"] is False
