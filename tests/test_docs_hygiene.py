"""公开技术文档不应再把已移除的旧技术栈当作当前方案。"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# 这些词只用于锁定旧版 README_TECH / CONTRIBUTING 的残留描述；当前技术栈
# 用 Tauri、PyTauri、nodriver、固定招呼语和本地规则，不再涉及这些组件。
LEGACY_TERMS = (
    "OpenAI",
    "Electron",
    "Selenium",
    "LLM",
    "provider",
    "telemetry",
    "assistant.json",
    "vectorstores",
)


def test_technical_and_contributor_docs_describe_current_stack():
    for filename in ("README_TECH.md", "CONTRIBUTING.md"):
        text = (REPO_ROOT / filename).read_text(encoding="utf-8")
        for term in LEGACY_TERMS:
            assert not re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE), (
                f"{filename} 仍包含旧技术栈描述：{term}"
            )


def test_agents_md_documents_release_update_rules():
    """AGENTS.md 是通用 agent 入口，必须写明更新说明来源与发布规则。"""
    text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in (
        "latest.json",
        "vX.Y.Z",
        "TAURI_SIGNING_PRIVATE_KEY",
        "Publish",
        "更新内容",
    ):
        assert needle in text
    assert "AGENTS.md" in (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
