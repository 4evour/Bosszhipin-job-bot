from __future__ import annotations

import base64

import pytest

from boss_zhipin.config.profiles import load_profile
from boss_zhipin.gui import profile_io
from boss_zhipin.gui.profile_io import (
    get_greeting,
    get_profile,
    get_send_image,
    list_profiles,
    save_send_image,
    save_greeting,
    save_profile,
)

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"fake-png-payload"
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"fake-jpeg-payload"


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_list_profiles_returns_visible_yaml_files_sorted(tmp_path):
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    (profiles_dir / "backend.yml").write_text("send:\n  mode: auto\n", encoding="utf-8")
    (profiles_dir / "ai.yaml").write_text("send:\n  mode: scan\n", encoding="utf-8")
    (profiles_dir / ".hidden.yml").write_text("send:\n  mode: auto\n", encoding="utf-8")
    (profiles_dir / "note.txt").write_text("ignore", encoding="utf-8")

    assert list_profiles(profiles_dir=profiles_dir) == [
        {"name": "ai", "path": str((profiles_dir / "ai.yaml").resolve())},
        {"name": "backend", "path": str((profiles_dir / "backend.yml").resolve())},
    ]


def test_save_profile_writes_yaml_that_loader_can_read(tmp_path):
    profiles_dir = tmp_path / "profiles"
    profile_data = {
        "search": {"query": "后端开发实习"},
        "filters": {
            "title": {
                "required": {
                    "enabled": True,
                    "scope": "title",
                    "match": "contains",
                    "case_sensitive": False,
                    "keywords": ["实习"],
                }
            }
        },
        "send": {"mode": "auto", "greeting_file": "./greetings/default.txt"},
    }

    result = save_profile("gui-default", profile_data, profiles_dir=profiles_dir)

    assert result["name"] == "gui-default"
    assert (profiles_dir / "gui-default.yml").is_file()
    loaded = load_profile("gui-default", profiles_dir=profiles_dir)
    assert loaded.data == profile_data
    assert get_profile("gui-default", profiles_dir=profiles_dir)["data"] == profile_data


@pytest.mark.parametrize("name", ["../evil", "evil/profile", "bad.yml", "", ".hidden"])
def test_save_profile_rejects_unsafe_names(tmp_path, name):
    with pytest.raises(ValueError, match="profile 名称"):
        save_profile(
            name, {"send": {"mode": "scan"}}, profiles_dir=tmp_path / "profiles"
        )


def test_greeting_round_trip(tmp_path):
    greeting_path = tmp_path / "greetings" / "default.txt"
    text = "您好，我想投递后端开发实习岗位。我熟悉 Go、C++ 和 Vue，能参与后端接口、缓存和工程化验证。"

    save_greeting(text, path=greeting_path)

    assert get_greeting(path=greeting_path) == {
        "path": str(greeting_path.resolve()),
        "text": text,
    }


def test_save_greeting_rejects_empty_text(tmp_path):
    with pytest.raises(ValueError, match="招呼语不能为空"):
        save_greeting("  \n", path=tmp_path / "greetings" / "default.txt")


def test_save_and_get_send_image_round_trip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    saved = save_send_image("gui-default", "我的简历.png", _b64(PNG_BYTES))
    expected_path = (
        tmp_path / "send_images" / "gui-default" / "我的简历.png"
    ).resolve().as_posix()

    assert saved == {
        "path": expected_path,
        "name": "我的简历.png",
        "size": len(PNG_BYTES),
        "format": "PNG",
    }
    assert (tmp_path / saved["path"]).read_bytes() == PNG_BYTES

    preview = get_send_image(saved["path"])

    assert preview["path"] == saved["path"]
    assert preview["name"] == "我的简历.png"
    assert preview["size"] == len(PNG_BYTES)
    assert preview["format"] == "PNG"
    assert preview["data_url"] == f"data:image/png;base64,{_b64(PNG_BYTES)}"


def test_save_send_image_replaces_previous_file_for_same_profile(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    first = save_send_image("gui-default", "first.png", _b64(PNG_BYTES))
    second = save_send_image("gui-default", "second.jpg", _b64(JPEG_BYTES))

    profile_dir = tmp_path / "send_images" / "gui-default"
    assert not (tmp_path / first["path"]).exists()
    assert (tmp_path / second["path"]).exists()
    assert [path.name for path in profile_dir.iterdir()] == ["second.jpg"]
    assert second["format"] == "JPG"


def test_save_send_image_failure_keeps_previous_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = save_send_image("gui-default", "first.png", _b64(PNG_BYTES))
    target = tmp_path / first["path"]

    def fail_replace(self, destination):
        raise OSError("disk full")

    monkeypatch.setattr(profile_io.Path, "replace", fail_replace)

    with pytest.raises(OSError, match="disk full"):
        save_send_image("gui-default", "second.jpg", _b64(JPEG_BYTES))

    assert target.exists()
    assert target.read_bytes() == PNG_BYTES
    leftovers = list((tmp_path / "send_images" / "gui-default").glob(".*.tmp"))
    assert leftovers == []


def test_save_send_image_uses_magic_bytes_and_sanitizes_filename(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    # 扩展名写错时按真实字节存成 .png，且路径穿越字符被去掉。
    saved = save_send_image("gui-default", "../../evil.jpeg", _b64(PNG_BYTES))

    assert saved["name"] == "evil.png"
    assert saved["path"] == (
        tmp_path / "send_images" / "gui-default" / "evil.png"
    ).resolve().as_posix()
    assert (tmp_path / "send_images" / "gui-default" / "evil.png").is_file()
    assert not (tmp_path / "evil.jpeg").exists()


def test_save_send_image_rejects_unsafe_profile_other_formats_and_bad_data(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError, match="profile 名称"):
        save_send_image("../evil", "a.png", _b64(PNG_BYTES))
    with pytest.raises(ValueError, match="仅支持 JPG / PNG / GIF"):
        save_send_image("gui-default", "note.txt", _b64(b"not an image"))
    with pytest.raises(ValueError, match="图片文件为空"):
        save_send_image("gui-default", "empty.png", "")
    with pytest.raises(ValueError, match="图片数据无效"):
        save_send_image("gui-default", "broken.png", "%%%not-base64%%%")


def test_save_send_image_rejects_oversize_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(profile_io, "MAX_SEND_IMAGE_BYTES", 8)

    with pytest.raises(ValueError, match="10 MB"):
        save_send_image("gui-default", "big.png", _b64(PNG_BYTES + b"x"))

    assert not (tmp_path / "send_images").exists()


def test_get_send_image_rejects_paths_outside_upload_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "secret.png").write_bytes(PNG_BYTES)

    with pytest.raises(ValueError, match="路径不在允许的目录内"):
        get_send_image("../secret.png")
    with pytest.raises(FileNotFoundError, match="找不到发送图片"):
        get_send_image("send_images/gui-default/missing.png")


def test_get_send_image_explains_path_from_other_workdir(tmp_path, monkeypatch):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.chdir(first)
    saved = save_send_image("gui-default", "resume.png", _b64(PNG_BYTES))

    monkeypatch.chdir(second)
    with pytest.raises(ValueError, match="重新上传"):
        get_send_image(saved["path"])

    # 显式传入同一个 images_dir 时仍可读取，基准目录由调用方保持一致。
    preview = get_send_image(saved["path"], images_dir=first / "send_images")
    assert preview["name"] == "resume.png"

    # 相对路径按 images_dir 的父目录解析，不依赖当前 cwd。
    relative_preview = get_send_image(
        "send_images/gui-default/resume.png", images_dir=first / "send_images"
    )
    assert relative_preview["name"] == "resume.png"


def test_get_send_image_checks_size_before_reading(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    saved = save_send_image("gui-default", "resume.png", _b64(PNG_BYTES))
    monkeypatch.setattr(profile_io, "MAX_SEND_IMAGE_BYTES", len(PNG_BYTES) - 1)
    reads: list[object] = []

    def read_spy(self):
        reads.append(self)
        raise AssertionError("超限文件不应被读入内存")

    monkeypatch.setattr(profile_io.Path, "read_bytes", read_spy)

    with pytest.raises(ValueError, match="10 MB"):
        get_send_image(saved["path"])

    assert reads == []


def test_get_send_image_reads_data_url_prefix_sent_by_browser(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    prefix = "data:image/png;base64,"

    saved = save_send_image("gui-default", "resume.png", prefix + _b64(PNG_BYTES))

    assert saved["format"] == "PNG"
    assert (tmp_path / saved["path"]).is_file()


def test_save_send_image_rejects_malformed_data_url(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError, match="图片数据格式无效"):
        save_send_image("gui-default", "resume.png", "data:image/png;base64")
    with pytest.raises(ValueError, match="图片数据格式无效"):
        save_send_image(
            "gui-default",
            "resume.png",
            f"data:text/html;base64,{_b64(PNG_BYTES)}",
        )
