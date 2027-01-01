"""macOS 双架构（Apple 芯片 / Intel）打包配置的回归守卫。

macOS 产物没法在 Windows/Linux 本地构建，这里用静态检查锁住几个容易漂移的约定：
- 预览脚本按宿主架构选择 Chromium 快照目录和固定 SHA-256；
- 预览/发布 workflow 使用原生 Intel runner，并把 x64 产物纳入发布；
- 用户文档指向当前正式版的 Windows / macOS 安装包，不再使用已退役的预览版命名。
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_SCRIPT = REPO_ROOT / "scripts" / "package_macos_preview.sh"
SMOKE_SCRIPT = REPO_ROOT / "scripts" / "smoke_macos_preview.sh"
PREVIEW_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "macos-preview.yml"
RELEASE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"

# 与 scripts/package_macos_preview.sh 固定的 Chromium 1774525 归档保持一致。
CHROMIUM_SHA256 = {
    "arm64": "1edc3fded525859a45389ae83bacbee75e55db50e0f62c0cb6870eec01040807",
    "x86_64": "a5c1c97cf878a681bf56d19ec1f9f86128f5494bdfe59de247f0804ba7d8c8bb",
}


def _load_workflow(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _case_block(script: str, pattern: str) -> str:
    match = re.search(
        rf"^[ \t]*{re.escape(pattern)}\)[ \t]*\n(.*?)^[ \t]*;;[ \t]*$",
        script,
        re.MULTILINE | re.DOTALL,
    )
    assert match, f"package script missing {pattern} case"
    return match.group(1)


def test_package_script_pins_chromium_for_both_machines():
    script = PACKAGE_SCRIPT.read_text(encoding="utf-8")
    expected = {
        "arm64": ("arm64", "Mac_Arm"),
        "x86_64": ("x64", "Mac"),
    }
    for machine, (arch, chromium_dir) in expected.items():
        block = _case_block(script, machine)
        assert f'arch="{arch}"' in block
        assert f'chromium_dir="{chromium_dir}"' in block
        assert f'chromium_sha256="{CHROMIUM_SHA256[machine]}"' in block
    for digest in CHROMIUM_SHA256.values():
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert len(set(CHROMIUM_SHA256.values())) == 2
    assert "browser=1774525" in script
    assert "chromium-browser-snapshots/${chromium_dir}/$browser/chrome-mac.zip" in script
    assert 'name="BOSS-Zhipin-Helper-${version}-macOS-${arch}-${flavor}"' in script


def test_scripts_verify_native_architecture_instead_of_hardcoding_arm64():
    package = PACKAGE_SCRIPT.read_text(encoding="utf-8")
    smoke = SMOKE_SCRIPT.read_text(encoding="utf-8")
    for script in (package, smoke):
        assert 'machine="$(uname -m)"' in script
        assert '-verify_arch "$machine"' in script
        assert "-verify_arch arm64" not in script
    assert '[[ "$(uname -m)" == arm64 ]]' not in smoke
    # 内置 Chromium 也要按宿主架构核对，避免把另一种架构的 Chromium 塞进 DMG。
    assert 'lipo "$helper/Contents/MacOS/Chromium" -verify_arch "$machine"' in package
    assert (
        'lipo "$app/Contents/Helpers/Chromium.app/Contents/MacOS/Chromium" -verify_arch "$machine"'
        in smoke
    )


def test_chromium_resign_fallback_covers_bare_framework_helpers():
    """Intel Chromium 快照里的裸 helper 未签名，必须在封 Framework 前逐个签署。"""
    package = PACKAGE_SCRIPT.read_text(encoding="utf-8")
    assert "find \"$version_dir\" -type f -name '*.dylib' -print0" in package
    assert "find \"$version_dir/Helpers\" -maxdepth 1 -type f -print0" in package
    assert "-type d -name '*.app'" in package
    assert package.index('find "$version_dir/Helpers"') < package.index(
        'codesign --force --sign - "$framework"'
    )


def test_preview_workflow_builds_and_publishes_both_architectures():
    workflow = _load_workflow(PREVIEW_WORKFLOW)
    jobs = workflow["jobs"]
    build = jobs["build"]
    assert build["strategy"]["fail-fast"] is False
    matrix = build["strategy"]["matrix"]["include"]
    by_arch = {entry["arch"]: entry for entry in matrix}
    assert set(by_arch) == {"arm64", "x64"}
    assert by_arch["arm64"]["machine"] == "arm64"
    assert by_arch["x64"]["machine"] == "x86_64"
    assert (by_arch["arm64"]["runner_pr"], by_arch["arm64"]["runner_push"]) == (
        "macos-15",
        "macos-26",
    )
    assert (by_arch["x64"]["runner_pr"], by_arch["x64"]["runner_push"]) == (
        "macos-15-intel",
        "macos-26-intel",
    )
    assert "matrix.runner_push" in build["runs-on"]
    assert "matrix.runner_pr" in build["runs-on"]

    upload = next(
        step
        for step in build["steps"]
        if str(step.get("uses", "")).startswith("actions/upload-artifact")
    )
    assert upload["with"]["name"] == "macos-${{ matrix.arch }}-preview"

    publish = jobs["publish"]
    assert publish["needs"] == "build"
    download_steps = [
        step
        for step in publish["steps"]
        if str(step.get("uses", "")).startswith("actions/download-artifact")
    ]
    assert {step["with"]["name"] for step in download_steps} == {
        "macos-arm64-preview",
        "macos-x64-preview",
    }


def test_release_workflow_builds_and_attaches_intel_mac():
    workflow = _load_workflow(RELEASE_WORKFLOW)
    build = workflow["jobs"]["build"]
    matrix = build["strategy"]["matrix"]
    assert {"windows-latest", "macos-latest", "macos-26-intel"} <= set(matrix["os"])
    excluded = [str(item.get("os", "")) for item in matrix["exclude"]]
    assert any("macos-latest" in value for value in excluded)
    assert any("macos-26-intel" in value for value in excluded)

    upload = next(
        step
        for step in build["steps"]
        if str(step.get("uses", "")).startswith("actions/upload-artifact")
    )
    name_expression = upload["with"]["name"]
    assert "windows-x64" in name_expression
    assert "macos-arm64" in name_expression
    assert "macos-x64" in name_expression
    upload_paths = upload["with"]["path"]
    assert "bundle/macos/*.app.tar.gz" in upload_paths
    assert "bundle/macos/*.app.tar.gz.sig" in upload_paths
    assert "bundle/nsis/*.exe.sig" in upload_paths

    release_step = next(
        step
        for step in workflow["jobs"]["release"]["steps"]
        if str(step.get("uses", "")).startswith("softprops/action-gh-release")
    )
    files = release_step["with"]["files"]
    assert "dist/macos-arm64/**" in files
    assert "dist/macos-x64/**" in files
    assert "dist/windows-x64/**" in files
    assert "dist/latest.json" in files


def test_docs_point_to_current_release_installers_for_both_mac_architectures():
    zh = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    en = (REPO_ROOT / "README_EN.md").read_text(encoding="utf-8")
    assert "不支持 Intel" not in zh
    assert "does not support Intel" not in en
    for docs in (zh, en):
        assert "Intel" in docs
        assert "BOSS.Zhipin.Helper_" in docs
        assert "_aarch64.dmg" in docs
        assert "_x64.dmg" in docs
        assert "x64-setup.exe" in docs
        assert "SHA256SUMS.txt" in docs
        assert "macOS-arm64" not in docs
        assert "macOS-x64" not in docs
