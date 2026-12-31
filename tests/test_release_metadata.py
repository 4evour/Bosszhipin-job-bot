"""release_metadata.py 与 Release workflow 的回归测试。

守两类容易静默翻车的发布问题：
- 三个平台的安装包缺一个 / 多一个时，必须在创建 draft 前失败；
- Release 说明和 SHA256SUMS.txt 必须由固定模板 + 真实产物生成，不能再依赖手工补齐。

真实 artifact 是嵌套在 ``nsis/`` / ``dmg/`` 下的，且 Tauri 产物名带空格；
GitHub Release 资产名会把空格换成点。这两点都按 release 实测结构覆盖。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from scripts import release_metadata

REPO_ROOT = Path(__file__).resolve().parent.parent
RELEASE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"
RELEASE_TEMPLATE = REPO_ROOT / ".github" / "release-notes-template.md"

ARTIFACTS = {
    "windows-x64": (
        "nsis/BOSS Zhipin Helper_0.9.0_x64-setup.exe",
        "BOSS.Zhipin.Helper_0.9.0_x64-setup.exe",
        b"windows-x64-installer",
    ),
    "macos-arm64": (
        "dmg/BOSS Zhipin Helper_0.9.0_aarch64.dmg",
        "BOSS.Zhipin.Helper_0.9.0_aarch64.dmg",
        b"macos-arm64-disk-image",
    ),
    "macos-x64": (
        "dmg/BOSS Zhipin Helper_0.9.0_x64.dmg",
        "BOSS.Zhipin.Helper_0.9.0_x64.dmg",
        b"macos-x64-disk-image",
    ),
}


def _write_artifacts(root: Path) -> dict[str, bytes]:
    payloads: dict[str, bytes] = {}
    for dirname, (relative_path, _asset_name, payload) in ARTIFACTS.items():
        path = root / dirname / relative_path
        path.parent.mkdir(parents=True)
        path.write_bytes(payload)
        payloads[relative_path] = payload
    return payloads


def _make_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    _write_artifacts(dist)
    return dist


def test_collect_artifacts_hashes_and_orders_installers(tmp_path):
    dist = _make_dist(tmp_path)
    artifacts = release_metadata.collect_artifacts(dist)

    assert [item.name for item in artifacts] == [
        ARTIFACTS["windows-x64"][1],
        ARTIFACTS["macos-arm64"][1],
        ARTIFACTS["macos-x64"][1],
    ]
    for item in artifacts:
        payload = ARTIFACTS[item.directory][2]
        assert item.size_bytes == len(payload)
        assert item.sha256 == hashlib.sha256(payload).hexdigest()
        assert " " in item.path.name
        assert " " not in item.name


def test_missing_installer_fails_before_release(tmp_path):
    dist = tmp_path / "dist"
    for dirname in ("windows-x64", "macos-arm64"):
        path = dist / dirname / ARTIFACTS[dirname][0]
        path.parent.mkdir(parents=True)
        path.write_bytes(b"payload")

    with pytest.raises(ValueError, match="macos-x64"):
        release_metadata.collect_artifacts(dist)


def test_duplicate_installers_fail_instead_of_picking_one(tmp_path):
    dist = _make_dist(tmp_path)
    duplicate = dist / "macos-arm64" / "dmg" / "BOSS Zhipin Helper_0.9.1_aarch64.dmg"
    duplicate.write_bytes(b"another image")

    with pytest.raises(ValueError, match="恰好有一个"):
        release_metadata.collect_artifacts(dist)


def test_collect_artifacts_accepts_legacy_flat_layout(tmp_path):
    """旧测试/手工下载的平铺目录仍兼容。"""
    dist = tmp_path / "dist"
    for dirname, (_relative, asset_name, payload) in ARTIFACTS.items():
        directory = dist / dirname
        directory.mkdir(parents=True)
        (directory / asset_name).write_bytes(payload)

    artifacts = release_metadata.collect_artifacts(dist)

    assert [item.name for item in artifacts] == [ARTIFACTS[name][1] for name in ARTIFACTS]


def test_render_release_notes_fills_template_and_keeps_generated_changes(tmp_path):
    artifacts = release_metadata.collect_artifacts(_make_dist(tmp_path))
    template = RELEASE_TEMPLATE.read_text(encoding="utf-8")
    generated = "## What's Changed\n\n* Fix image upload\n* Literal {{VERSION}} stays untouched\n"

    notes = release_metadata.render_release_notes(
        template, artifacts, "0.9.0", generated
    )

    assert notes.startswith("# BOSS 直聘助手 v0.9.0\n")
    for item in artifacts:
        assert f"`{item.name}`" in notes
        assert item.sha256 in notes
    assert "{{INSTALL_ROWS}}" not in notes
    assert "{{CHECKSUMS}}" not in notes
    assert notes.endswith(generated)
    assert "Literal {{VERSION}} stays untouched" in notes


def test_render_release_notes_uses_fallback_for_empty_changes(tmp_path):
    artifacts = release_metadata.collect_artifacts(_make_dist(tmp_path))
    template = RELEASE_TEMPLATE.read_text(encoding="utf-8")

    notes = release_metadata.render_release_notes(template, artifacts, "v0.9.0", "  ")

    assert "暂无自动生成的更新说明" in notes
    assert "{{CHANGES}}" not in notes


def test_cli_writes_checksums_and_release_notes(tmp_path, capsys):
    dist = _make_dist(tmp_path)
    changes = dist / "generated-notes.md"
    changes.write_text("## What's Changed\n\n* Release pipeline test\n", encoding="utf-8")

    result = release_metadata.main(
        [
            "--dist",
            str(dist),
            "--tag",
            "v0.9.0",
            "--template",
            str(RELEASE_TEMPLATE),
            "--changes",
            str(changes),
        ]
    )

    assert result == 0
    checksums = (dist / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert checksums == release_metadata.render_checksums(
        release_metadata.collect_artifacts(dist)
    )
    assert checksums.endswith("\n")
    notes = (dist / "release-notes.md").read_text(encoding="utf-8")
    assert "# BOSS 直聘助手 v0.9.0" in notes
    assert "SHA256SUMS.txt" in notes
    assert "## What's Changed" in notes
    assert "[OK]" in capsys.readouterr().out


def test_release_workflow_builds_checksum_and_fixed_notes():
    workflow = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    release_job = workflow["jobs"]["release"]
    steps = release_job["steps"]
    runs = [str(step.get("run", "")) for step in steps]

    assert any("releases/generate-notes" in run for run in runs)
    assert any(
        "scripts/release_metadata.py" in run
        and ".github/release-notes-template.md" in run
        and "dist/generated-notes.md" in run
        for run in runs
    )

    publish = next(
        step
        for step in steps
        if str(step.get("uses", "")).startswith("softprops/action-gh-release")
    )
    assert publish["with"]["draft"] is True
    assert publish["with"]["body_path"] == "dist/release-notes.md"
    assert "generate_release_notes" not in publish["with"]
    assert "dist/SHA256SUMS.txt" in publish["with"]["files"]

    template = RELEASE_TEMPLATE.read_text(encoding="utf-8")
    for placeholder in ("{{VERSION}}", "{{INSTALL_ROWS}}", "{{CHECKSUMS}}", "{{CHANGES}}"):
        assert placeholder in template

    # PyYAML 按 YAML 1.1 会把未加引号的 `on` 解析成布尔键 True。
    triggers = workflow["on"] if "on" in workflow else workflow[True]
    pipeline_paths = triggers["pull_request"]["paths"]
    assert "scripts/release_metadata.py" in pipeline_paths
    assert ".github/release-notes-template.md" in pipeline_paths
