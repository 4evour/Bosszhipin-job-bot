"""错误目录、异常归类和日志格式的单测。"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

from boss_zhipin import errors
from boss_zhipin.errors import CodedError, describe_exception


def test_error_codes_are_unique_and_have_user_facing_text():
    codes = [spec.code for spec in errors.ERROR_SPECS]
    assert len(codes) == len(set(codes))

    for spec in errors.ERROR_SPECS:
        assert re.fullmatch(r"E-[A-Z]+-\d{3}", spec.code), spec.code
        assert spec.title.strip()
        assert spec.category.strip()
        assert spec.category_label.strip()
        assert spec.cause.strip()
        assert spec.suggestion.strip()
        for pattern in spec.patterns:
            re.compile(pattern, re.IGNORECASE)


@pytest.mark.parametrize(
    ("message", "expected_code"),
    [
        ("a run is already in progress", "E-RUN-001"),
        ("已经在运行了", "E-RUN-001"),
        ("任务运行中，不能重新打开手动筛选页", "E-RUN-001"),
        ("已有待审核岗位", "E-REVIEW-001"),
        ("请先在「运行」页填写你的名字（招呼语署名用）", "E-CFG-001"),
        ("必须选择运行模式：scan、review 或 auto", "E-CFG-002"),
        ("固定招呼语模式必须设置 BOSS_FIXED_GREETING", "E-CFG-003"),
        ("招呼语不符合发送校验: 太短", "E-CFG-004"),
        ("Profile 不存在: profiles/demo.yml", "E-CFG-005"),
        ("Profile 循环继承: a.yml -> b.yml -> a.yml", "E-CFG-005"),
        ("profile 配置校验失败：请检查发送图片/招呼语文件", "E-CFG-010"),
        ("未知匹配作用域: company", "E-CFG-006"),
        ("正则表达式无效: [", "E-CFG-006"),
        ("profile 名称只能包含字母、数字、下划线和短横线", "E-CFG-009"),
        ("不支持的发送图片方式：video", "E-CFG-007"),
        ("找不到发送图片文件：C:/tmp/a.png", "E-CFG-007"),
        ("图片不能超过 10 MB，请压缩后再上传", "E-CFG-008"),
        ("页面筛选失败：城市=北京", "E-PAGE-001"),
        ("未找到 Chrome 或 Edge。请安装其中一个，或下载含浏览器的 Mac 版本。", "E-BRW-001"),
        ("未找到 Microsoft Edge。请安装它，或在工具中选择另一个浏览器。", "E-BRW-001"),
        ("浏览器启动失败：chrome.exe", "E-BRW-002"),
        ("打开 BOSS 页面失败（https://www.zhipin.com）：TimeoutError: x", "E-BRW-003"),
        ("浏览器页面尚未打开，无法发送图片", "E-BRW-004"),
        ("登录超时：等待 300 秒仍未检测到已登录 BOSS。", "E-LGN-001"),
        ("检测到验证码/安全验证，已按 BOSS_STOP_ON_CAPTCHA 停止", "E-LGN-002"),
        ("立即沟通按钮未找到", "E-SEND-001"),
        ("进入聊天页失败：点击“立即沟通”后 50 秒内未出现聊天输入框", "E-SEND-002"),
        ("chat input (#chat-input) 未找到", "E-SEND-002"),
        ("发送消息失败：未找到聊天输入框（#chat-input），无法输入固定招呼语", "E-SEND-003"),
        ("发送后未能返回岗位列表", "E-SEND-004"),
        ("未找到 BOSS 聊天图片上传入口（.btn-sendimg input[type=file]）", "E-IMG-001"),
        ("触发图片上传失败：RuntimeError: denied", "E-IMG-002"),
        ("无法读取聊天消息状态（页面未响应），无法确认图片是否已发送", "E-IMG-003"),
        ("发送图片超时（30 秒内未在聊天区看到新的图片消息）：resume.png。", "E-IMG-004"),
        ("图片发送失败（固定招呼语已发送）：upload timeout", "E-IMG-005"),
        ("图片发送失败（未确认固定招呼语状态）：upload timeout", "E-IMG-006"),
        ("图片发送失败（其他）：upload timeout", "E-IMG-007"),
    ],
)
def test_known_messages_map_to_expected_error_code(message, expected_code):
    info = describe_exception(RuntimeError(message))
    assert info.code == expected_code
    assert info.title == errors.get_error_spec(expected_code).title
    assert info.suggestion


def test_coded_error_uses_explicit_code_even_if_message_is_empty():
    info = describe_exception(CodedError("E-SEND-002", ""))
    assert info.code == "E-SEND-002"
    assert info.title == "进入聊天页超时"
    assert info.message == "进入聊天页超时。"


def test_exception_type_fallbacks_cover_timeout_os_and_value_errors():
    timeout_info = describe_exception(TimeoutError())
    assert timeout_info.code == "E-NET-001"
    assert timeout_info.message == "等待响应超时。"

    connection_info = describe_exception(ConnectionResetError("connection reset"))
    assert connection_info.code == "E-NET-002"
    assert "ConnectionResetError" in connection_info.message

    os_info = describe_exception(PermissionError("access denied"))
    assert os_info.code == "E-FS-001"
    assert "PermissionError" in os_info.message

    value_info = describe_exception(ValueError("boom"))
    assert value_info.code == "E-CFG-099"
    assert "ValueError" in value_info.message
    assert "boom" in value_info.message


def test_unexpected_exception_keeps_type_and_message_for_troubleshooting():
    info = describe_exception(RuntimeError("页面结构超出预期"))
    assert info.code == "E-UNKNOWN-001"
    assert "RuntimeError" in info.message
    assert "页面结构超出预期" in info.message
    assert info.cause and info.suggestion


def test_error_chain_is_preserved_in_technical_details():
    try:
        try:
            raise FileNotFoundError("inner missing")
        except FileNotFoundError as inner:
            raise RuntimeError("outer failure") from inner
    except RuntimeError as outer:
        info = describe_exception(outer)

    assert info.technical.startswith("RuntimeError: outer failure")
    assert "FileNotFoundError: inner missing" in info.technical


def test_error_payload_and_log_lines_include_context_and_suggestion():
    info = describe_exception(
        RuntimeError("进入聊天页失败：点击“立即沟通”后 50 秒内未出现聊天输入框"),
        job_index=1,
        job_title="具身智能数据采集员",
        url="https://www.zhipin.com/web/geek/job-recommend",
    )

    payload = info.to_event_payload()
    assert payload["code"] == "E-SEND-002"
    assert payload["title"] == "进入聊天页超时"
    assert payload["job_index"] == 1
    assert payload["job_title"] == "具身智能数据采集员"
    assert payload["url"] == "https://www.zhipin.com/web/geek/job-recommend"
    assert payload["suggestion"]
    assert payload["technical"].startswith("RuntimeError:")

    log_text = errors.format_error_log(info)
    assert "[E-SEND-002] 进入聊天页超时" in log_text
    assert "出错位置：岗位 #1《具身智能数据采集员》" in log_text
    assert "可能原因：" in log_text
    assert "建议操作：" in log_text
    assert "当前页面：https://www.zhipin.com/web/geek/job-recommend" in log_text


def test_docs_error_catalog_lists_every_registered_code():
    docs = Path(__file__).parent.parent / "docs" / "wiki" / "errors.md"
    if not docs.exists():
        pytest.skip("errors.md 尚未生成")
    text = docs.read_text(encoding="utf-8")
    for spec in errors.ERROR_SPECS:
        assert spec.code in text, f"{spec.code} 没出现在 docs/wiki/errors.md"
        assert spec.title in text, f"{spec.title} 没出现在 docs/wiki/errors.md"


def test_tauri_friendly_wrapper_returns_readable_invoke_error():
    """命令异常不再返回 Python repr，而是错误码 + 标题 + 建议。"""
    pytest.importorskip("pytauri")
    invoke_exception = pytest.importorskip("pytauri.ipc").InvokeException
    from boss_zhipin import tauri

    async def fail():
        raise CodedError("E-RUN-001", "已经在运行了")

    wrapped = tauri._friendly_errors(fail)
    with pytest.raises(invoke_exception) as exc:
        asyncio.run(wrapped())

    text = str(exc.value)
    assert "[E-RUN-001] 已有任务正在运行" in text
    assert "已经在运行了" in text
    assert "建议操作：" in text
    assert "CodedError(" not in text


def test_tauri_command_validation_errors_are_returned_as_friendly_text():
    """真实命令入口也经过同一包装，不再把 ValueError repr 丢给前端。"""
    pytest.importorskip("pytauri")
    invoke_exception = pytest.importorskip("pytauri.ipc").InvokeException
    from boss_zhipin import tauri

    with pytest.raises(invoke_exception) as exc:
        asyncio.run(
            tauri.submit_review_decision(tauri._ReviewDecisionBody(decision="bogus"))
        )

    text = str(exc.value)
    assert "[E-REVIEW-001] 审核操作失败" in text
    assert "ValueError(" not in text
    assert "建议操作：" in text
