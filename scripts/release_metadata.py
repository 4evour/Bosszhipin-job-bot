#!/usr/bin/env python3
"""为正式发布生成 SHA256SUMS.txt 与固定格式的 Release 说明。

release workflow 把三个平台的安装包下载到 ``dist/<platform>/`` 后、创建
draft Release 之前调用本脚本：

- 扫描 ``dist/windows-x64``、``dist/macos-arm64``、``dist/macos-x64``，每个
  目录（含 ``nsis/`` / ``dmg/`` 等嵌套子目录）必须恰好有一个安装包；缺失或
  重复都直接失败，避免把不完整的发布包发出去。
- 生成 ``dist/SHA256SUMS.txt``，供用户在安装前核对下载完整性。
- 用 ``.github/release-notes-template.md`` 固定安装包说明的正文，填入当前
  版本、文件名、大小和校验值；末尾附上 GitHub 自动生成的变更说明。

注意 GitHub Release 会把上传资产文件名里的空格替换成点（例如
``BOSS Zhipin Helper_0.3.2_x64-setup.exe`` 在 Release 页面和
``SHA256SUMS.txt`` 里是 ``BOSS.Zhipin.Helper_0.3.2_x64-setup.exe``），
``ReleaseArtifact.name`` 返回的是这个可下载的资产名。

只依赖 Python 标准库，release job 不需要额外安装 uv。
"""

from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Sequence

CHECKSUM_NAME = "SHA256SUMS.txt"
NOTES_NAME = "release-notes.md"

# (展示用的平台名, dist 下的子目录, 安装包文件名匹配)
ARTIFACT_SPECS: tuple[tuple[str, str, str], ...] = (
    ("Windows 10/11 x64", "windows-x64", "*-setup.exe"),
    ("macOS Apple 芯片（M 系列）", "macos-arm64", "*.dmg"),
    ("macOS Intel（macOS 13+）", "macos-x64", "*.dmg"),
)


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
        return self.path.name.replace(" ", ".")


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
    version = tag.strip()
    if not version:
        raise ValueError("发布版本号不能为空")
    if not version.startswith("v"):
        version = f"v{version}"

    generated_changes = changes.strip() or "_暂无自动生成的更新说明。_"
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate SHA256SUMS.txt and the release notes for a draft release."
    )
    parser.add_argument("--dist", required=True, type=Path, help="download-artifact 汇总目录")
    parser.add_argument("--tag", required=True, help="发布 tag，例如 v0.3.1")
    parser.add_argument("--template", required=True, type=Path, help="固定 Release 说明模板")
    parser.add_argument(
        "--changes",
        type=Path,
        help="GitHub 自动生成的变更说明；省略时使用占位说明",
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
        (dist_dir / CHECKSUM_NAME).write_text(checksums, encoding="utf-8", newline="\n")
        (dist_dir / NOTES_NAME).write_text(notes, encoding="utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        print(f"[ERROR] 生成发布元数据失败：{exc}", file=sys.stderr)
        return 1

    print(f"[OK] 已生成 {dist_dir / CHECKSUM_NAME}")
    print(f"[OK] 已生成 {dist_dir / NOTES_NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
