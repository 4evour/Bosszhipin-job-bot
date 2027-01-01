"""release_metadata.py 与 Release workflow 的回归测试。

守几类容易静默翻车的发布问题：
- 三个平台的安装包缺一个 / 多一个时，必须在创建 draft 前失败；
- Release 说明和 SHA256SUMS.txt 必须由固定模板 + 真实产物生成，不能再依赖手工补齐；
- latest.json（Tauri updater 静态清单）必须包含三平台更新包与 .sig，URL 指向本次
  tag 的不可变下载地址，缺失 / 重复 / 错配签名都直接失败；
- workflow 只在 tag push 时启用 updater artifacts 并注入签名密钥，PR 构建不拿密钥。

真实 artifact 是嵌套在 ``nsis/`` / ``dmg/`` / ``macos/`` 下的，且 Tauri 产物名
带空格；GitHub Release 资产名会把空格换成点。这几处都按 release 实测结构覆盖。
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from scripts import release_metadata

REPO_ROOT = Path(__file__).resolve().parent.parent
RELEASE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"
RELEASE_TEMPLATE = REPO_ROOT / ".github" / "release-notes-template.md"
UPDATER_CONFIG = REPO_ROOT / "src-tauri" / "tauri.updater.json"
BUILD_PS1 = REPO_ROOT / "scripts" / "build_standalone.ps1"
BUILD_SH = REPO_ROOT / "scripts" / "build_standalone.sh"

REPOSITORY = "4evour/Bosszhipin-job-bot"
PUBLISHED_AT = "2027-01-01T00:00:00Z"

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

# macOS 的 updater 更新包是 Tauri 额外产出的 .app.tar.gz（DMG 不进 latest.json）。
UPDATER_ARCHIVES = {
    "macos-arm64": (
        "macos/BOSS Zhipin Helper_0.9.0_aarch64.app.tar.gz",
        "BOSS.Zhipin.Helper_0.9.0_aarch64.app.tar.gz",
        b"macos-arm64-updater-archive",
    ),
    "macos-x64": (
        "macos/BOSS Zhipin Helper_0.9.0_x64.app.tar.gz",
        "BOSS.Zhipin.Helper_0.9.0_x64.app.tar.gz",
        b"macos-x64-updater-archive",
    ),
}

# .sig 文件内容故意带首尾空白，验证生成清单时会去掉空白。
SIGNATURES = {
    "windows-x64": "  d2luZG93cy1taW5pc2lnbi1zaWduYXR1cmUK  \n",
    "macos-arm64": "\nmWFjb3MtYXJtNjQtbWluaXNpZ24tc2lnbmF0dXJlCg==\r\n",
    "macos-x64": "bWFjb3MteDY0LW1pbmlzaWduLXNpZ25hdHVyZQo=\n",
}

# latest.json 里 Tauri 平台的固定顺序，以及对应的 GitHub 资产名。
EXPECTED_UPDATER_PLATFORMS = {
    "windows-x86_64": (
        "windows-x64",
        "BOSS.Zhipin.Helper_0.9.0_x64-setup.exe",
    ),
    "darwin-aarch64": (
        "macos-arm64",
        "BOSS.Zhipin.Helper_0.9.0_aarch64.app.tar.gz",
    ),
    "darwin-x86_64": (
        "macos-x64",
        "BOSS.Zhipin.Helper_0.9.0_x64.app.tar.gz",
    ),
}


def _updater_payload_paths(root: Path) -> dict[str, Path]:
    """三个平台 updater 更新包在 dist 下的真实位置。"""
    return {
        "windows-x64": root / "windows-x64" / ARTIFACTS["windows-x64"][0],
        "macos-arm64": root / "macos-arm64" / UPDATER_ARCHIVES["macos-arm64"][0],
        "macos-x64": root / "macos-x64" / UPDATER_ARCHIVES["macos-x64"][0],
    }


def _write_installers(root: Path) -> None:
    for dirname, (relative_path, _asset_name, payload) in ARTIFACTS.items():
        path = root / dirname / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)


def _write_artifacts(root: Path) -> None:
    """写入完整发布产物：安装包、macOS 更新包与三平台 .sig 签名。"""
    _write_installers(root)
    for dirname, (relative_path, _asset_name, payload) in UPDATER_ARCHIVES.items():
        path = root / dirname / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    for dirname, payload_path in _updater_payload_paths(root).items():
        Path(f"{payload_path}.sig").write_text(SIGNATURES[dirname], encoding="utf-8")


def _make_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    _write_artifacts(dist)
    return dist


def _expected_latest_manifest() -> dict:
    """按 fixture 手写预期清单，避免直接复用被测代码生成期望值。"""
    platforms = {}
    for platform, (dirname, asset_name) in EXPECTED_UPDATER_PLATFORMS.items():
        platforms[platform] = {
            "signature": SIGNATURES[dirname].strip(),
            "url": (
                f"https://github.com/{REPOSITORY}/releases/download/v0.9.0/"
                f"{asset_name}"
            ),
        }
    return {
        "version": "0.9.0",
        "notes": "## What's Changed\n\n* Auto update",
        "pub_date": PUBLISHED_AT,
        "platforms": platforms,
    }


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


# ---------- latest.json（Tauri updater 静态清单） ----------


def test_collect_updater_artifacts_reads_signatures_and_strips_whitespace(tmp_path):
    dist = _make_dist(tmp_path)

    updaters = release_metadata.collect_updater_artifacts(dist)

    assert [item.platform for item in updaters] == list(EXPECTED_UPDATER_PLATFORMS)
    for item in updaters:
        dirname, asset_name = EXPECTED_UPDATER_PLATFORMS[item.platform]
        assert item.directory == dirname
        assert item.name == asset_name
        assert item.name == item.path.name.replace(" ", ".")
        assert item.signature == SIGNATURES[dirname].strip()
        assert not any(char.isspace() for char in item.signature)


def test_latest_manifest_has_three_platforms_with_immutable_urls(tmp_path):
    dist = _make_dist(tmp_path)
    updaters = release_metadata.collect_updater_artifacts(dist)

    manifest = release_metadata.build_latest_manifest(
        updaters,
        tag="v0.9.0",
        repository=REPOSITORY,
        notes="## What's Changed\n\n* Auto update\n",
        published_at=PUBLISHED_AT,
    )

    assert manifest == _expected_latest_manifest()
    assert manifest["version"] == "0.9.0"
    assert manifest["version"][0] != "v"
    assert manifest["notes"] == "## What's Changed\n\n* Auto update"
    assert manifest["pub_date"] == PUBLISHED_AT
    assert list(manifest["platforms"]) == list(EXPECTED_UPDATER_PLATFORMS)
    for platform, (dirname, asset_name) in EXPECTED_UPDATER_PLATFORMS.items():
        assert manifest["platforms"][platform]["url"] == (
            f"https://github.com/{REPOSITORY}/releases/download/v0.9.0/{asset_name}"
        )
        assert manifest["platforms"][platform]["signature"] == SIGNATURES[dirname].strip()
    # DMG 用于手动首次安装，不能混进 updater 的 platforms。
    assert ".dmg" not in json.dumps(manifest)


def test_latest_manifest_normalizes_tag_for_version_and_url(tmp_path):
    updaters = release_metadata.collect_updater_artifacts(_make_dist(tmp_path))

    manifest = release_metadata.build_latest_manifest(
        updaters,
        tag="0.9.0",
        repository=REPOSITORY,
        notes="* Auto update",
        published_at=PUBLISHED_AT,
    )

    assert manifest["version"] == "0.9.0"
    assert manifest["platforms"]["windows-x86_64"]["url"] == (
        f"https://github.com/{REPOSITORY}/releases/download/v0.9.0/"
        "BOSS.Zhipin.Helper_0.9.0_x64-setup.exe"
    )


@pytest.mark.parametrize("changes", ["", "   \n\t"])
def test_latest_manifest_uses_fallback_notes_for_empty_changes(tmp_path, changes):
    updaters = release_metadata.collect_updater_artifacts(_make_dist(tmp_path))

    manifest = release_metadata.build_latest_manifest(
        updaters,
        tag="v0.9.0",
        repository=REPOSITORY,
        notes=changes,
        published_at=PUBLISHED_AT,
    )

    assert manifest["notes"] == release_metadata.EMPTY_CHANGES_FALLBACK
    assert "暂无自动生成的更新说明" in manifest["notes"]


def test_latest_manifest_defaults_pub_date_to_current_utc(tmp_path):
    updaters = release_metadata.collect_updater_artifacts(_make_dist(tmp_path))

    manifest = release_metadata.build_latest_manifest(
        updaters,
        tag="v0.9.0",
        repository=REPOSITORY,
        notes="* Auto update",
    )

    pub_date = manifest["pub_date"]
    assert pub_date.endswith("Z")
    parsed = datetime.strptime(pub_date, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    assert abs((datetime.now(timezone.utc) - parsed).total_seconds()) < 120


@pytest.mark.parametrize(
    "repository",
    [
        "",
        "bosszhipin-job-bot",
        "owner/repo/extra",
        "https://github.com/4evour/Bosszhipin-job-bot",
    ],
)
def test_latest_manifest_rejects_malformed_repository(tmp_path, repository):
    updaters = release_metadata.collect_updater_artifacts(_make_dist(tmp_path))

    with pytest.raises(ValueError, match="owner/repo"):
        release_metadata.build_latest_manifest(
            updaters,
            tag="v0.9.0",
            repository=repository,
            notes="* Auto update",
            published_at=PUBLISHED_AT,
        )


@pytest.mark.parametrize(
    "dirname", [dirname for dirname, _asset in EXPECTED_UPDATER_PLATFORMS.values()]
)
def test_missing_updater_artifact_fails(tmp_path, dirname):
    dist = _make_dist(tmp_path)
    _updater_payload_paths(dist)[dirname].unlink()

    with pytest.raises(ValueError, match="缺少 updater 产物"):
        release_metadata.collect_updater_artifacts(dist)


@pytest.mark.parametrize("dirname", sorted(SIGNATURES))
def test_missing_updater_signature_fails(tmp_path, dirname):
    dist = _make_dist(tmp_path)
    payload = _updater_payload_paths(dist)[dirname]
    Path(f"{payload}.sig").unlink()

    with pytest.raises(ValueError, match="缺少更新签名"):
        release_metadata.collect_updater_artifacts(dist)


@pytest.mark.parametrize("dirname", sorted(SIGNATURES))
def test_duplicate_updater_signatures_fail(tmp_path, dirname):
    dist = _make_dist(tmp_path)
    payload = _updater_payload_paths(dist)[dirname]
    stale_dir = payload.parent / "old"
    stale_dir.mkdir()
    (stale_dir / f"{payload.name}.sig").write_text("c3RhbGUtc2ln", encoding="utf-8")

    with pytest.raises(ValueError, match="更新签名必须恰好有一个"):
        release_metadata.collect_updater_artifacts(dist)


@pytest.mark.parametrize("dirname", sorted(SIGNATURES))
def test_duplicate_updater_artifacts_fail(tmp_path, dirname):
    dist = _make_dist(tmp_path)
    payload = _updater_payload_paths(dist)[dirname]
    duplicate = payload.with_name(payload.name.replace("0.9.0", "0.9.1"))
    duplicate.write_bytes(b"stale updater payload")

    with pytest.raises(ValueError, match="updater 产物必须恰好有一个"):
        release_metadata.collect_updater_artifacts(dist)


def test_updater_signature_must_match_payload(tmp_path):
    dist = _make_dist(tmp_path)
    payload = _updater_payload_paths(dist)["macos-arm64"]
    signature = Path(f"{payload}.sig")
    signature.rename(payload.parent / "BOSS Zhipin Helper_0.9.1_aarch64.app.tar.gz.sig")

    with pytest.raises(ValueError, match="不匹配"):
        release_metadata.collect_updater_artifacts(dist)


def test_duplicate_updater_asset_names_across_macos_arches_fail(tmp_path):
    """Tauri 默认给两个 macOS 架构都产出 <ProductName>.app.tar.gz，不能静默覆盖。"""
    dist = _make_dist(tmp_path)
    sources = _updater_payload_paths(dist)
    arm_payload = sources["macos-arm64"]
    x64_payload = sources["macos-x64"]
    common_name = "BOSS Zhipin Helper.app.tar.gz"
    arm_common = arm_payload.with_name(common_name)
    x64_common = x64_payload.with_name(common_name)
    arm_payload.rename(arm_common)
    Path(f"{arm_payload}.sig").rename(Path(f"{arm_common}.sig"))
    x64_payload.rename(x64_common)
    Path(f"{x64_payload}.sig").rename(Path(f"{x64_common}.sig"))

    updaters = release_metadata.collect_updater_artifacts(dist)

    with pytest.raises(ValueError, match="资产名重复"):
        release_metadata.build_latest_manifest(
            updaters,
            tag="v0.9.0",
            repository=REPOSITORY,
            notes="* Auto update",
            published_at=PUBLISHED_AT,
        )


@pytest.mark.parametrize("content", ["", "  \n\t"])
def test_empty_updater_signature_fails(tmp_path, content):
    dist = _make_dist(tmp_path)
    payload = _updater_payload_paths(dist)["windows-x64"]
    Path(f"{payload}.sig").write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="签名文件为空"):
        release_metadata.collect_updater_artifacts(dist)


# ---------- CLI ----------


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
    # 未传 --repository 时不生成 latest.json，即使 updater 产物就在 dist 里。
    assert not (dist / "latest.json").exists()
    assert "[OK]" in capsys.readouterr().out


def test_cli_with_repository_writes_latest_json(tmp_path, capsys):
    dist = _make_dist(tmp_path)
    changes = dist / "generated-notes.md"
    changes.write_text("## What's Changed\n\n* Auto update\n", encoding="utf-8")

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
            "--repository",
            REPOSITORY,
            "--published-at",
            PUBLISHED_AT,
        ]
    )

    assert result == 0
    latest_path = dist / "latest.json"
    assert latest_path.is_file()
    raw = latest_path.read_text(encoding="utf-8")
    assert raw.endswith("\n")
    manifest = json.loads(raw)
    assert manifest == _expected_latest_manifest()
    assert set(manifest["platforms"]) == {
        "windows-x86_64",
        "darwin-aarch64",
        "darwin-x86_64",
    }
    for platform, (_dirname, asset_name) in EXPECTED_UPDATER_PLATFORMS.items():
        assert manifest["platforms"][platform]["url"] == (
            f"https://github.com/{REPOSITORY}/releases/download/v0.9.0/{asset_name}"
        )
        assert " " not in manifest["platforms"][platform]["url"]
        assert " " not in manifest["platforms"][platform]["signature"]
    # 原有校验清单和 Release 说明照常生成。
    assert (dist / "SHA256SUMS.txt").is_file()
    assert (dist / "release-notes.md").is_file()
    assert "latest.json" in capsys.readouterr().out


def test_cli_fails_without_partial_metadata_when_updater_signatures_missing(
    tmp_path, capsys
):
    dist = tmp_path / "dist"
    _write_installers(dist)

    result = release_metadata.main(
        [
            "--dist",
            str(dist),
            "--tag",
            "v0.9.0",
            "--template",
            str(RELEASE_TEMPLATE),
            "--repository",
            REPOSITORY,
            "--published-at",
            PUBLISHED_AT,
        ]
    )

    assert result == 1
    stderr = capsys.readouterr().err
    assert "[ERROR]" in stderr
    assert "缺少更新签名" in stderr
    # 校验先于落盘：失败时不能留下 latest.json，也不写半套说明/校验清单。
    assert not (dist / "latest.json").exists()
    assert not (dist / "SHA256SUMS.txt").exists()
    assert not (dist / "release-notes.md").exists()


# ---------- workflow 与构建脚本静态守卫 ----------


def test_release_workflow_builds_checksum_and_fixed_notes():
    workflow = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    release_job = workflow["jobs"]["release"]
    steps = release_job["steps"]
    runs = [str(step.get("run", "")) for step in steps]

    assert any("releases/generate-notes" in run for run in runs)
    # 直接推到 main 的提交不会出现在 generate-notes；必须从 git 历史补更新内容。
    notes_step = next(step for step in steps if "releases/generate-notes" in str(step.get("run", "")))
    notes_run = notes_step["run"]
    assert "git log" in notes_run
    assert "--no-merges" in notes_run
    assert "dist/generated-notes.md" in notes_run
    assert "git describe --tags" in notes_run
    assert "--exclude '*-*'" in notes_run
    # 没有提交级更新内容时拒绝发版，避免更新弹窗出现空白说明。
    assert "grep -q '^\\* '" in notes_run
    assert "没有提交级更新内容" in notes_run
    checkout = next(
        step for step in steps if str(step.get("uses", "")).startswith("actions/checkout")
    )
    assert checkout["with"]["fetch-depth"] == 0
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


def test_release_workflow_publishes_latest_json_from_repository():
    workflow = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["release"]["steps"]

    metadata_step = next(
        step
        for step in steps
        if "scripts/release_metadata.py" in str(step.get("run", ""))
    )
    run = metadata_step["run"]
    assert "--repository" in run
    assert '"$GITHUB_REPOSITORY"' in run

    publish = next(
        step
        for step in steps
        if str(step.get("uses", "")).startswith("softprops/action-gh-release")
    )
    files = publish["with"]["files"]
    for expected in (
        "dist/windows-x64/**",
        "dist/macos-arm64/**",
        "dist/macos-x64/**",
        "dist/SHA256SUMS.txt",
        "dist/latest.json",
    ):
        assert expected in files


def test_release_workflow_enables_signed_updater_artifacts_only_on_tag_push():
    workflow = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    build_steps = workflow["jobs"]["build"]["steps"]

    for script in ("scripts/build_standalone.ps1", "scripts/build_standalone.sh"):
        step = next(
            step for step in build_steps if script in str(step.get("run", ""))
        )
        env = step["env"]
        # tag push 才传 1；PR / workflow_dispatch 传 0，不启用 updater artifacts。
        assert "github.event_name == 'push'" in env["BOSS_UPDATER_ARTIFACTS"]
        assert "'1'" in env["BOSS_UPDATER_ARTIFACTS"]
        assert "'0'" in env["BOSS_UPDATER_ARTIFACTS"]
        # 签名密钥同样只在 tag push 注入，PR 构建拿不到密钥。
        for secret_name in (
            "TAURI_SIGNING_PRIVATE_KEY",
            "TAURI_SIGNING_PRIVATE_KEY_PASSWORD",
        ):
            expression = env[secret_name]
            assert f"secrets.{secret_name}" in expression
            assert "github.event_name == 'push'" in expression

    upload = next(
        step
        for step in build_steps
        if str(step.get("uses", "")).startswith("actions/upload-artifact")
    )
    paths = upload["with"]["path"]
    for expected in (
        "src-tauri/target/bundle-release/bundle/nsis/*-setup.exe",
        "src-tauri/target/bundle-release/bundle/nsis/*.exe.sig",
        "src-tauri/target/bundle-release/bundle/dmg/*.dmg",
        "src-tauri/target/bundle-release/bundle/macos/*.app.tar.gz",
        "src-tauri/target/bundle-release/bundle/macos/*.app.tar.gz.sig",
    ):
        assert expected in paths
    assert upload["with"]["if-no-files-found"] == "error"


def test_updater_config_only_enables_create_updater_artifacts():
    config = json.loads(UPDATER_CONFIG.read_text(encoding="utf-8"))
    assert config == {"bundle": {"createUpdaterArtifacts": True}}


def test_build_scripts_gate_updater_artifacts_behind_env_flag():
    ps1 = BUILD_PS1.read_text(encoding="utf-8")
    sh = BUILD_SH.read_text(encoding="utf-8")

    # 原始 bundle 配置始终保留；updater 配置只在显式开启时追加。
    for script in (ps1, sh):
        assert "tauri.bundle.json" in script
        assert "tauri.updater.json" in script
        assert "TAURI_SIGNING_PRIVATE_KEY" in script
        assert "BOSS_UPDATER_ARTIFACTS" in script

    # Windows：guard 在追加 updater 配置之前，且追加位于 if 分支内。
    ps1_guard = ps1.index("$UpdaterArtifacts = $env:BOSS_UPDATER_ARTIFACTS -eq '1'")
    ps1_append = ps1.index("$TauriArgs += @('--config', $UpdaterConfig)")
    ps1_branch_end = ps1.index("} else {", ps1_guard)
    assert ps1_guard < ps1_append < ps1_branch_end
    assert "$env:TAURI_SIGNING_PRIVATE_KEY" in ps1[ps1_guard:ps1_branch_end]
    # 开启后自检每个安装器都有对应 .sig。
    assert "$($Installer.FullName).sig" in ps1

    # macOS：同样的结构（set -u 下用 ${VAR:-} 取默认值）。
    sh_guard = sh.index('if [[ "${BOSS_UPDATER_ARTIFACTS:-}" == "1" ]]; then')
    sh_append = sh.index(
        'TAURI_ARGS+=(--config "$REPO_ROOT/src-tauri/tauri.updater.json")'
    )
    sh_branch_end = sh.index("else", sh_guard)
    assert sh_guard < sh_append < sh_branch_end
    assert "TAURI_SIGNING_PRIVATE_KEY" in sh[sh_guard:sh_branch_end]
    # 开启后自检 .app.tar.gz 与 .sig 成对存在。
    assert ".app.tar.gz" in sh and ".sig" in sh
    # macOS 两个架构默认产物同名，必须重命名成带版本 + 架构的唯一文件名，防止
    # 传到同一个 Release 时互相覆盖；latest.json 的 URL 取重命名后的实际文件名。
    assert 'arch_tag="aarch64"' in sh
    assert 'arch_tag="x64"' in sh
    assert "_${version}_${arch_tag}.app.tar.gz" in sh
    assert 'mv "$archive" "$renamed"' in sh
    assert 'mv "$archive.sig" "$renamed.sig"' in sh
