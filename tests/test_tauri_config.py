from __future__ import annotations

import json
from pathlib import Path


REPO_ROOT = Path(__file__).parent.parent


def test_main_window_allows_html5_file_drag_and_drop():
    """Tauri v2 默认会拦截 OS 级拖拽；图片上传区依赖 WebView 的 HTML5 事件。"""
    config = json.loads(
        (REPO_ROOT / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
    )
    main_window = next(
        window
        for window in config["app"]["windows"]
        if window.get("label") == "main"
    )

    assert main_window["dragDropEnabled"] is False
