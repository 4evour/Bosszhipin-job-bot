"""GUI profile 和固定招呼语读写。

该模块只处理本地文件，不依赖 PyTauri，便于单元测试和 CLI/GUI 共用。
"""

from __future__ import annotations

import base64
import binascii
import logging
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

import yaml

from boss_zhipin.audit import validate_letter
from boss_zhipin.config.profiles import load_profile

log = logging.getLogger(__name__)

_PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DEFAULT_PROFILES_DIR = Path("profiles")
DEFAULT_GREETING_PATH = Path("greetings") / "default.txt"
DEFAULT_SEND_IMAGE_DIR = Path("send_images")
MAX_SEND_IMAGE_BYTES = 10 * 1024 * 1024

_SEND_IMAGE_SIGNATURES: tuple[tuple[bytes, str, str, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "PNG", ".png", "image/png"),
    (b"\xff\xd8\xff", "JPG", ".jpg", "image/jpeg"),
    (b"GIF87a", "GIF", ".gif", "image/gif"),
    (b"GIF89a", "GIF", ".gif", "image/gif"),
)

_RESERVED_WINDOWS_STEMS = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


def list_profiles(
    *, profiles_dir: str | Path = DEFAULT_PROFILES_DIR
) -> list[dict[str, str]]:
    """列出可由 GUI 选择的 profile YAML 文件。"""
    root = Path(profiles_dir)
    if not root.exists():
        return []
    items: list[dict[str, str]] = []
    for path in sorted(root.iterdir(), key=lambda item: item.stem.lower()):
        if path.name.startswith(".") or path.suffix not in {".yml", ".yaml"}:
            continue
        items.append({"name": path.stem, "path": str(path.resolve())})
    return items


def get_profile(
    name: str, *, profiles_dir: str | Path = DEFAULT_PROFILES_DIR
) -> dict[str, Any]:
    """读取合并后的 profile 数据，供 GUI 表单回填。"""
    _validate_profile_name(name)
    loaded = load_profile(name, profiles_dir=profiles_dir)
    return {
        "name": loaded.name,
        "path": str(loaded.path.resolve()),
        "data": loaded.data,
    }


def save_profile(
    name: str,
    data: dict[str, Any],
    *,
    profiles_dir: str | Path = DEFAULT_PROFILES_DIR,
) -> dict[str, str]:
    """保存 GUI 表单生成的 profile YAML。"""
    _validate_profile_name(name)
    root = Path(profiles_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{name}.yml"
    with path.open("w", encoding="utf-8", newline="\n") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    return {"name": name, "path": str(path.resolve()), "status": "saved"}


def get_greeting(*, path: str | Path = DEFAULT_GREETING_PATH) -> dict[str, str]:
    """读取固定招呼语；文件不存在时返回空文本。"""
    greeting_path = Path(path)
    text = (
        greeting_path.read_text(encoding="utf-8").strip()
        if greeting_path.exists()
        else ""
    )
    return {"path": str(greeting_path.resolve()), "text": text}


def save_greeting(
    text: str, *, path: str | Path = DEFAULT_GREETING_PATH
) -> dict[str, str]:
    """保存固定招呼语，并先执行发送前同款基础校验。"""
    greeting = text.strip()
    if not greeting:
        raise ValueError("招呼语不能为空")
    validation = validate_letter(greeting)
    if not validation.ok:
        raise ValueError("招呼语不符合发送校验: " + ", ".join(validation.reasons))
    greeting_path = Path(path)
    greeting_path.parent.mkdir(parents=True, exist_ok=True)
    greeting_path.write_text(greeting, encoding="utf-8", newline="\n")
    return {"path": str(greeting_path.resolve()), "status": "saved"}


def _validate_profile_name(name: str) -> None:
    if not _PROFILE_NAME_RE.fullmatch(name.strip()):
        raise ValueError("profile 名称只能包含字母、数字、下划线和短横线")


# ---------- 发送图片：固定单图上传/读取 ----------


def _send_image_root(images_dir: str | Path) -> Path:
    """上传与读取共用的基准目录，避免 cwd 变化时两侧解析不一致。"""
    return Path(images_dir).resolve()


def save_send_image(
    profile: str,
    filename: str,
    data_base64: str,
    *,
    images_dir: str | Path = DEFAULT_SEND_IMAGE_DIR,
) -> dict[str, str | int]:
    """保存用户为当前 profile 上传的固定发送图片。

    每个 profile 只保留一张图：替换后清理该 profile 目录里的旧图。返回的
    绝对 ``path`` 写入 profile 的 ``send.image_file``；``images_dir`` 的
    相对路径按当前工作目录（repo 根目录 / standalone 数据目录）解析。
    """
    _validate_profile_name(profile)
    raw = _decode_image_base64(data_base64)
    fmt, ext, _mime = _detect_send_image_type(raw)
    safe_name = _safe_send_image_name(filename, ext)

    profile_dir = _send_image_root(images_dir) / profile.strip()
    profile_dir.mkdir(parents=True, exist_ok=True)
    target = profile_dir / safe_name
    if target.is_dir():
        raise ValueError(f"发送图片保存路径被同名目录占用：{target}")
    tmp_target = profile_dir / f".{safe_name}.{uuid4().hex}.tmp"
    try:
        # 先落临时文件并原子替换同名目标；写失败不会先删掉旧图。
        tmp_target.write_bytes(raw)
        tmp_target.replace(target)
    except Exception:
        tmp_target.unlink(missing_ok=True)
        raise
    for existing in profile_dir.iterdir():
        if existing.is_file() and existing.name != target.name:
            try:
                existing.unlink()
            except OSError:
                # 新图已经写入成功；旧文件清理失败不影响本次保存。
                log.warning("清理旧发送图片失败：%s", existing, exc_info=True)
    return {
        "path": target.resolve().as_posix(),
        "name": safe_name,
        "size": len(raw),
        "format": fmt,
    }


def get_send_image(
    path: str,
    *,
    images_dir: str | Path = DEFAULT_SEND_IMAGE_DIR,
) -> dict[str, str | int]:
    """读取已上传的固定发送图片，返回 metadata 和供 GUI 预览的 data URL。"""
    raw_path = str(path or "").strip()
    if not raw_path:
        raise ValueError("图片路径不能为空")

    root = _send_image_root(images_dir)
    candidate = Path(raw_path)
    resolved = (
        candidate.resolve()
        if candidate.is_absolute()
        else (root.parent / candidate).resolve()
    )
    if not resolved.is_relative_to(root):
        raise ValueError(
            f"图片路径不在允许的目录内：{raw_path}；当前基准目录为 {root}。"
            "如果图片来自其他工作目录或设备，请重新上传图片。"
        )
    if not resolved.is_file():
        raise FileNotFoundError(f"找不到发送图片：{raw_path}")

    # 先看文件大小，避免把超大文件整体读入内存后才拒绝。
    if resolved.stat().st_size > MAX_SEND_IMAGE_BYTES:
        raise ValueError("图片不能超过 10 MB，请压缩后再上传")
    data = resolved.read_bytes()
    if len(data) > MAX_SEND_IMAGE_BYTES:
        raise ValueError("图片不能超过 10 MB，请压缩后再上传")
    fmt, _ext, mime = _detect_send_image_type(data)
    encoded = base64.b64encode(data).decode("ascii")
    return {
        "path": raw_path,
        "name": resolved.name,
        "size": len(data),
        "format": fmt,
        "data_url": f"data:{mime};base64,{encoded}",
    }


def _decode_image_base64(data_base64: str) -> bytes:
    raw = str(data_base64 or "").strip()
    if not raw:
        raise ValueError("图片文件为空")
    if raw.startswith("data:"):
        header, separator, payload = raw.partition(",")
        if (
            not separator
            or not header.lower().startswith("data:image/")
            or ";base64" not in header.lower()
        ):
            raise ValueError("图片数据格式无效")
        raw = payload
    raw = re.sub(r"\s+", "", raw)
    if len(raw) > ((MAX_SEND_IMAGE_BYTES + 2) // 3) * 4:
        raise ValueError("图片不能超过 10 MB，请压缩后再上传")
    # 兼容 URL-safe base64 / 省略 padding 的调用方。
    raw = raw.replace("-", "+").replace("_", "/")
    raw += "=" * (-len(raw) % 4)
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("图片数据无效") from exc
    if not data:
        raise ValueError("图片文件为空")
    if len(data) > MAX_SEND_IMAGE_BYTES:
        raise ValueError("图片不能超过 10 MB，请压缩后再上传")
    return data


def _detect_send_image_type(data: bytes) -> tuple[str, str, str]:
    for signature, fmt, ext, mime in _SEND_IMAGE_SIGNATURES:
        if data.startswith(signature):
            return fmt, ext, mime
    raise ValueError("仅支持 JPG / PNG / GIF 图片")


def _safe_send_image_name(filename: str, ext: str) -> str:
    raw = str(filename or "").replace("\\", "/").split("/")[-1].strip()
    stem = Path(raw).stem if raw else ""
    stem = re.sub(r"[^\w -]", "_", stem, flags=re.UNICODE)
    stem = stem[:60].strip(" .") or "send_image"
    if stem.upper() in _RESERVED_WINDOWS_STEMS:
        stem = f"image_{stem}"
    return f"{stem}{ext}"
