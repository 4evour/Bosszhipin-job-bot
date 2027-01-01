#!/usr/bin/env python3
"""为正式发布生成 SHA256SUMS.txt、固定格式的 Release 说明与 latest.json。

release workflow 把三个平台的安装包下载到 ``dist/<platform>/`` 后、创建
draft Release 之前调用本脚本：

- 扫描 ``dist/windows-x64``、``dist/macos-arm64``、``dist/macos-x64``，每个
  目录（含 ``nsis/`` / ``dmg/`` 等嵌套子目录）必须恰好有一个安装包；缺失或
  重复都直接失败，避免把不完整的发布包发出去。
- 生成 ``dist/SHA256SUMS.txt``，供用户在安装前核对下载完整性。
- 用 ``.github/release-notes-template.md`` 固定安装包说明的正文，填入当前
  版本、文件名、大小和校验值；末尾附上 GitHub 自动生成的变更说明。
- 传入 ``--repository owner/repo`` 时再生成 ``dist/latest.json``：Tauri
  updater 的静态清单，包含 Windows NSIS 安装器与两个 macOS 架构的
  ``.app.tar.gz`` 更新包，各带 ``.sig`` 里的 minisign 签名，URL 指向本次
  tag 的 GitHub Release 资产。任一平台缺少更新包或签名、或签名重复，都直接
  失败，避免发出一个无法自动更新的 Release。未传 ``--repository`` 时只生成
  校验清单和 Release 说明。

注意 GitHub Release 会把上传资产文件名里的空格替换成点（例如
``BOSS Zhipin Helper_0.3.2_x64-setup.exe`` 在 Release 页面和
``SHA256SUMS.txt`` 里是 ``BOSS.Zhipin.Helper_0.3.2_x64-setup.exe``），
``ReleaseArtifact.name`` 返回的是这个可下载的资产名；``latest.json`` 的
URL 同样使用这个资产名。

只依赖 Python 标准库，release job 不需要额外安装 uv。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Sequence

CHECKSUM_NAME = "SHA256SUMS.txt"
NOTES_NAME = "release-notes.md"
LATEST_JSON_NAME = "latest.json"

# 变更说明为空时，Release 说明与 latest.json 共用的兜底文案。
EMPTY_CHANGES_FALLBACK = "_暂无自动生成的更新说明。_"

# (展示用的平台名, dist 下的子目录, 安装包文件名匹配)
ARTIFACT_SPECS: tuple[tuple[str, str, str], ...] = (
    ("Windows 10/11 x64", "windows-x64", "*-setup.exe"),
    ("macOS Apple 芯片（M 系列）", "macos-arm64", "*.dmg"),
    ("macOS Intel（macOS 13+）", "macos-x64", "*.dmg"),
)

# (Tauri updater 的 platforms 键, dist 下的子目录, updater 产物匹配)
# Windows 的更新包就是 NSIS 安装器；macOS 的更新包是 Tauri 额外产出的
# .app.tar.gz（DMG 仍然只用于手动首次安装，不进 platforms）。
UPDATER_SPECS: tuple[tuple[str, str, str], ...] = (
    ("windows-x86_64", "windows-x64", "*-setup.exe"),
    ("darwin-aarch64", "macos-arm64", "*.app.tar.gz"),
    ("darwin-x86_64", "macos-x64", "*.app.tar.gz"),
)


def github_asset_name(path: Path) -> str:
    """GitHub Release 里的资产名（上传时空格会被替换成点）。"""
    return Path(path).name.replace(" ", ".")


def normalize_tag(tag: str) -> str:
    """把发布 tag 规范成 ``v`` 前缀；为空直接报错。"""
    value = tag.strip()
    if not value:
        raise ValueError("发布版本号不能为空")
    return value if value.startswith("v") else f"v{value}"


def normalize_repository(repository: str) -> str:
    """把 ``--repository`` 规范成 GitHub 的 ``owner/repo`` 形式。"""
    value = repository.strip().strip("/")
    owner, separator, repo = value.partition("/")
    if not separator or not owner or not repo or "/" in repo:
        raise ValueError(f"--repository 需要 owner/repo 形式，实际为：{repository!r}")
    return f"{owner}/{repo}"


def _resolve_published_at(published_at: str | None) -> str:
    """latest.json 的 pub_date：未指定时用当前 UTC 时间（RFC 3339）。"""
    if published_at is None:
        return (
            datetime.now(timezone.utc)
            .replace(microsecond=0)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
    value = published_at.strip()
    if not value:
        raise ValueError("--published-at 不能为空")
    return value


@dataclass(frozen=True)
class ReleaseArtifact:
    """一个已找到并计算完校验值的安装包。"""

    platform: str
    directory: str
    path: Path
    size_bytes: int
    sha256: str

    @property
    def name(self) -> str:
        """GitHub Release 里的资产名（上传时空格会被替换成点）。"""
        return github_asset_name(self.path)


@dataclass(frozen=True)
class UpdaterArtifact:
    """一个平台的 updater 更新包及其 minisign 签名。"""

    platform: str
    directory: str
    path: Path
    signature: str

    @property
    def name(self) -> str:
        """GitHub Release 里的资产名（上传时空格会被替换成点）。"""
        return github_asset_name(self.path)

    def download_url(self, repository: str, tag: str) -> str:
        """本次 tag 的不可变 GitHub Release 下载地址。"""
        return (
            f"https://github.com/{normalize_repository(repository)}"
            f"/releases/download/{normalize_tag(tag)}/{self.name}"
        )


def sha256_file(path: Path) -> str:
    """分块计算文件 SHA-256，避免把几十 MB 的安装包一次读进内存。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_artifacts(dist_dir: Path) -> list[ReleaseArtifact]:
    """校验并收集三个平台的安装包；任何缺失或重复都抛出 ValueError。"""
    dist_dir = Path(dist_dir)
    artifacts: list[ReleaseArtifact] = []
    for platform, dirname, pattern in ARTIFACT_SPECS:
        directory = dist_dir / dirname
        if not directory.is_dir():
            raise ValueError(f"缺少 {dirname}/ 产物目录：{directory}")
        # upload-artifact 以多条搜索路径的公共祖先为 artifact 根目录，
        # 因此实际下载后是 windows-x64/nsis/*-setup.exe、macos-x64/dmg/*.dmg。
        # 递归查找同一份校验同时兼容嵌套目录和旧的平铺目录。
        matches = sorted(
            (item for item in directory.rglob(pattern) if item.is_file()),
            key=lambda item: item.name,
        )
        if not matches:
            raise ValueError(f"{dirname}/ 里没有匹配 {pattern} 的安装包")
        if len(matches) > 1:
            names = ", ".join(item.name for item in matches)
            raise ValueError(
                f"{dirname}/ 里匹配 {pattern} 的安装包必须恰好有一个，实际为：{names}"
            )
        path = matches[0]
        artifacts.append(
            ReleaseArtifact(
                platform=platform,
                directory=dirname,
                path=path,
                size_bytes=path.stat().st_size,
                sha256=sha256_file(path),
            )
        )
    return artifacts


def read_signature(path: Path) -> str:
    """读取 .sig 文件并去掉所有空白（minisign 签名是单行 base64）。"""
    if not path.is_file():
        raise ValueError(f"签名文件不存在：{path}")
    signature = "".join(path.read_text(encoding="utf-8").split())
    if not signature:
        raise ValueError(f"签名文件为空：{path}")
    return signature


def collect_updater_artifacts(dist_dir: Path) -> list[UpdaterArtifact]:
    """校验三个平台的 updater 更新包与 .sig 签名；不完整时抛出 ValueError。

    - Windows 更新包复用 ``nsis/*-setup.exe``，签名是旁边的 ``*.exe.sig``；
    - macOS 更新包是 ``macos/*.app.tar.gz``，签名是旁边的 ``*.app.tar.gz.sig``；
    - 每个平台必须恰好一个更新包、恰好一个签名，且两者文件名必须配对。
      缺失、重复或错配都失败，避免 latest.json 指向不存在的资产或拿错签名。
    """
    dist_dir = Path(dist_dir)
    updaters: list[UpdaterArtifact] = []
    for platform, dirname, pattern in UPDATER_SPECS:
        directory = dist_dir / dirname
        if not directory.is_dir():
            raise ValueError(f"缺少 {dirname}/ 产物目录：{directory}")
        payloads = sorted(
            (item for item in directory.rglob(pattern) if item.is_file()),
            key=lambda item: item.name,
        )
        if not payloads:
            raise ValueError(
                f"{platform} 缺少 updater 产物：{dirname}/ 里没有匹配 {pattern} 的文件"
            )
        if len(payloads) > 1:
            names = ", ".join(item.name for item in payloads)
            raise ValueError(
                f"{platform} 的 updater 产物必须恰好有一个，实际为：{names}"
            )
        payload = payloads[0]

        # Tauri 的 createUpdaterArtifacts 会把 .sig 生成在更新包旁边，文件名
        # 是 ``<更新包文件名>.sig``。把该平台目录下所有候选签名都收起来：
        # 缺了要失败，多出来（例如旧版本残留）也要失败，不能随手挑一个。
        signatures = sorted(
            (item for item in directory.rglob(f"{pattern}.sig") if item.is_file()),
            key=lambda item: item.name,
        )
        if not signatures:
            raise ValueError(
                f"{platform} 缺少更新签名：{dirname}/ 里没有 {payload.name}.sig"
            )
        if len(signatures) > 1:
            names = ", ".join(item.name for item in signatures)
            raise ValueError(
                f"{platform} 的更新签名必须恰好有一个，实际为：{names}"
            )
        signature_path = signatures[0]
        expected_sig = payload.parent / f"{payload.name}.sig"
        if signature_path != expected_sig:
            raise ValueError(
                f"{platform} 的更新签名与 updater 产物不匹配："
                f"期望 {expected_sig}，实际为 {signature_path}"
            )
        updaters.append(
            UpdaterArtifact(
                platform=platform,
                directory=dirname,
                path=payload,
                signature=read_signature(signature_path),
            )
        )
    return updaters


def format_size(size_bytes: int) -> str:
    """按十进制 MB 保留一位小数，和释放页展示的大小一致。"""
    return f"{size_bytes / 1_000_000:.1f} MB"


def render_checksums(artifacts: Sequence[ReleaseArtifact]) -> str:
    """生成 sha256sum 兼容的清单：两个空格分隔校验值和文件名。"""
    return "".join(f"{item.sha256}  {item.name}\n" for item in artifacts)


def render_install_rows(artifacts: Sequence[ReleaseArtifact]) -> str:
    """生成 Release 说明中的安装包选择表行。"""
    return "\n".join(
        f"| {item.platform} | `{item.name}` | {format_size(item.size_bytes)} |"
        for item in artifacts
    )


def render_release_notes(
    template: str,
    artifacts: Sequence[ReleaseArtifact],
    tag: str,
    changes: str,
) -> str:
    """填入固定模板；末尾的自动变更说明按原样保留，不被二次替换。"""
    version = normalize_tag(tag)
    generated_changes = changes.strip() or EMPTY_CHANGES_FALLBACK
    replacements = (
        ("{{VERSION}}", version),
        ("{{INSTALL_ROWS}}", render_install_rows(artifacts)),
        ("{{CHECKSUMS}}", render_checksums(artifacts).rstrip("\n")),
        ("{{CHANGES}}", generated_changes),
    )
    rendered = template
    for placeholder, value in replacements:
        rendered = rendered.replace(placeholder, value)
    return rendered.rstrip() + "\n"


def build_latest_manifest(
    updaters: Sequence[UpdaterArtifact],
    *,
    tag: str,
    repository: str,
    notes: str,
    published_at: str | None = None,
) -> dict[str, Any]:
    """组装 Tauri updater 静态清单（``latest.json`` 的字典形式）。

    ``version`` 不带 ``v``；URL 指向本次 tag 的不可变 Release 资产地址，
    而不是 ``releases/latest/download/...``，避免旧版本清单被覆盖后指向新资产。
    """
    normalized_tag = normalize_tag(tag)
    normalized_repository = normalize_repository(repository)
    version = normalized_tag[1:]
    if not version:
        raise ValueError("发布版本号不能为空")

    by_platform: dict[str, UpdaterArtifact] = {}
    asset_owners: dict[str, str] = {}
    for item in updaters:
        if item.platform in by_platform:
            raise ValueError(f"updater 平台重复：{item.platform}")
        # 例如两个 macOS 架构的 Tauri 产物都叫 "<ProductName>.app.tar.gz"：同名资产
        # 传到同一个 GitHub Release 会互相覆盖，latest.json 的两个平台就会指向同一
        # 份文件。这里必须直接失败，迫使构建侧生成带架构的唯一文件名。
        if item.name in asset_owners:
            raise ValueError(
                f"不同平台的更新产物资产名重复：{item.name}"
                f"（{asset_owners[item.name]} 与 {item.platform}）"
            )
        asset_owners[item.name] = item.platform
        by_platform[item.platform] = item

    platforms: dict[str, dict[str, str]] = {}
    for platform, _dirname, _pattern in UPDATER_SPECS:
        item = by_platform.get(platform)
        if item is None:
            raise ValueError(f"latest.json 缺少平台更新产物：{platform}")
        platforms[platform] = {
            "signature": item.signature,
            "url": item.download_url(normalized_repository, normalized_tag),
        }
    unexpected = sorted(
        set(by_platform) - {platform for platform, _dirname, _pattern in UPDATER_SPECS}
    )
    if unexpected:
        raise ValueError(f"latest.json 出现未知平台：{', '.join(unexpected)}")

    return {
        "version": version,
        "notes": notes.strip() or EMPTY_CHANGES_FALLBACK,
        "pub_date": _resolve_published_at(published_at),
        "platforms": platforms,
    }


def render_latest_json(manifest: dict[str, Any]) -> str:
    """序列化为 ``latest.json`` 文本；保留中文且以换行结尾。"""
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate SHA256SUMS.txt and the release notes for a draft release; "
            "also generate latest.json for the Tauri updater when --repository is given."
        )
    )
    parser.add_argument("--dist", required=True, type=Path, help="download-artifact 汇总目录")
    parser.add_argument("--tag", required=True, help="发布 tag，例如 v0.3.1")
    parser.add_argument("--template", required=True, type=Path, help="固定 Release 说明模板")
    parser.add_argument(
        "--changes",
        type=Path,
        help="GitHub 自动生成的变更说明；省略时使用占位说明",
    )
    parser.add_argument(
        "--repository",
        help=(
            "GitHub 仓库 owner/repo；提供后额外生成 latest.json（要求三平台 "
            "updater 产物与 .sig 齐全），省略时只生成校验清单和 Release 说明"
        ),
    )
    parser.add_argument(
        "--published-at",
        help="latest.json 的 pub_date（RFC 3339，默认当前 UTC 时间）",
    )
    args = parser.parse_args(argv)

    try:
        dist_dir: Path = args.dist
        artifacts = collect_artifacts(dist_dir)
        template = args.template.read_text(encoding="utf-8")
        changes = (
            args.changes.read_text(encoding="utf-8") if args.changes is not None else ""
        )
        checksums = render_checksums(artifacts)
        notes = render_release_notes(template, artifacts, args.tag, changes)
        latest_json: str | None = None
        if args.repository is not None:
            latest_json = render_latest_json(
                build_latest_manifest(
                    collect_updater_artifacts(dist_dir),
                    tag=args.tag,
                    repository=args.repository,
                    notes=changes,
                    published_at=args.published_at,
                )
            )
        # 全部校验通过后才落盘，避免缺少更新包/签名时留下半套发布元数据。
        (dist_dir / CHECKSUM_NAME).write_text(checksums, encoding="utf-8", newline="\n")
        (dist_dir / NOTES_NAME).write_text(notes, encoding="utf-8", newline="\n")
        if latest_json is not None:
            (dist_dir / LATEST_JSON_NAME).write_text(
                latest_json, encoding="utf-8", newline="\n"
            )
    except (OSError, ValueError) as exc:
        print(f"[ERROR] 生成发布元数据失败：{exc}", file=sys.stderr)
        return 1

    print(f"[OK] 已生成 {dist_dir / CHECKSUM_NAME}")
    print(f"[OK] 已生成 {dist_dir / NOTES_NAME}")
    if args.repository is not None:
        print(f"[OK] 已生成 {dist_dir / LATEST_JSON_NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
