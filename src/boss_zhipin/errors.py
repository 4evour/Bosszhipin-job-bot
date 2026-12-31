"""面向用户的错误目录与日志格式化。

为什么需要这一层：
- 运行事件和日志过去只抛 ``RuntimeError: chat input (#chat-input) 未找到``；
  普通用户看不懂错误类型、也不知道下一步该做什么。
- 所有已知错误在这里登记稳定的错误码、中文标题、可能原因和建议操作；技术异常
  类型与原始消息仍保留在 ``technical`` 里，完整堆栈写入 DEBUG 日志供开发者排查。
- 新增/修改报错时，优先 ``raise CodedError("E-XXX-NNN", "人话描述")``，并在这里
  的 ``ERROR_SPECS`` 里确认错误码存在。未显式编码的旧错误按文案/异常类型兜底
  归类，保证旧路径也有可读输出。
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping


@dataclass(frozen=True)
class ErrorSpec:
    """一个稳定错误码的用户可读说明。"""

    code: str
    title: str
    category: str
    category_label: str
    cause: str
    suggestion: str
    # 按顺序匹配异常文案（正则，忽略大小写）；命中第一条即使用该错误码。
    patterns: tuple[str, ...] = ()
    # 没有命中任何文案时，按异常类名兜底（如 ProfileError / OSError）。
    exception_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class ErrorInfo:
    """一次具体错误的友好描述 + 技术信息。"""

    code: str
    title: str
    message: str
    cause: str
    suggestion: str
    category: str
    category_label: str
    technical: str
    job_index: int | None = None
    job_title: str = ""
    url: str = ""

    def to_event_payload(self) -> dict[str, Any]:
        """转成 GUI ``error`` 事件的 payload（保留旧字段 ``message``）。"""
        payload: dict[str, Any] = {
            "code": self.code,
            "title": self.title,
            "message": self.message,
            "cause": self.cause,
            "suggestion": self.suggestion,
            "category": self.category,
            "category_label": self.category_label,
            "technical": self.technical,
        }
        if self.job_index is not None:
            payload["job_index"] = self.job_index
        if self.job_title:
            payload["job_title"] = self.job_title
        if self.url:
            payload["url"] = self.url
        return payload

    def log_lines(self) -> list[str]:
        """给 Python 日志/CLI 使用的逐行说明（不含堆栈）。"""
        lines = [f"[{self.code}] {self.title}：{self.message}"]
        if self.job_index is not None or self.job_title:
            where = "岗位"
            if self.job_index is not None:
                where += f" #{self.job_index}"
            if self.job_title:
                where += f"《{self.job_title}》"
            lines.append(f"出错位置：{where}")
        if self.url:
            lines.append(f"当前页面：{self.url}")
        if self.cause:
            lines.append(f"可能原因：{self.cause}")
        if self.suggestion:
            lines.append(f"建议操作：{self.suggestion}")
        if self.technical:
            lines.append(f"技术信息：{self.technical}")
        return lines


class CodedError(RuntimeError):
    """带稳定错误码的运行时错误。

    仍继承 ``RuntimeError``，不破坏既有 ``pytest.raises(RuntimeError)`` 与调用方；
    错误目录通过 ``code`` 直接定位，不再依赖文案猜测。
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# 约定：
# - 文案匹配规则只写“这个错误独有的关键词”，避免误伤其他错误。
# - 类兜底项（patterns 为空）放在所有文案规则之后；TimeoutError 必须早于 OSError。
ERROR_SPECS: tuple[ErrorSpec, ...] = (
    # ---------- 任务控制 ----------
    ErrorSpec(
        code="E-RUN-001",
        title="已有任务正在运行",
        category="run",
        category_label="任务控制",
        cause="上一轮任务还没有结束，或者运行状态尚未清理完。",
        suggestion="先等待当前任务结束，或点击「停止」；确认浏览器不再自动操作后再开始新一轮。",
        patterns=(
            r"a run is already in progress",
            r"已经在运行了",
            r"任务运行中，不能重新打开手动筛选页",
        ),
    ),
    ErrorSpec(
        code="E-REVIEW-001",
        title="审核操作失败",
        category="review",
        category_label="人工审核",
        cause="审核卡片可能已经过期、被处理过，或前后端审核状态不同步。",
        suggestion="刷新或重新运行，等新的审核卡片出现后再操作。",
        patterns=(
            r"已有待审核岗位",
            r"没有待审核岗位",
            r"审核决策只能是",
        ),
    ),
    # ---------- 配置与启动前检查 ----------
    ErrorSpec(
        code="E-CFG-001",
        title="未填写名字",
        category="config",
        category_label="配置与启动前检查",
        cause="运行页的「你的名字」为空，固定招呼语需要用它作为署名。",
        suggestion="在「运行」页填写名字并保存，然后再开始运行。",
        patterns=(r"填写你的名字", r"需要填写.*名字"),
    ),
    ErrorSpec(
        code="E-CFG-002",
        title="未选择运行模式",
        category="config",
        category_label="配置与启动前检查",
        cause="profile 没有设置有效模式，工具不知道该扫描、审核还是自动发送。",
        suggestion="在「运行设置」里选择扫描 / 审核 / 自动发送模式，保存 profile 后重试。",
        patterns=(r"必须选择运行模式",),
    ),
    ErrorSpec(
        code="E-CFG-003",
        title="未设置固定招呼语",
        category="config",
        category_label="配置与启动前检查",
        cause="当前模式需要固定招呼语，但招呼语为空或没有配置。",
        suggestion=(
            "在「招呼语」区域填写并保存；CLI 用户检查 BOSS_FIXED_GREETING 或 greetings/default.txt。"
        ),
        patterns=(
            r"必须设置 BOSS_FIXED_GREETING",
            r"固定招呼语为空",
            r"招呼语不能为空",
        ),
    ),
    ErrorSpec(
        code="E-CFG-004",
        title="招呼语未通过校验",
        category="config",
        category_label="配置与启动前检查",
        cause="招呼语不符合发送前校验（长度、必须包含中文、黑名单词等）。",
        suggestion="按报错中列出的原因修改招呼语后重新保存；不要使用英文模板或代码块占位符。",
        patterns=(r"招呼语不符合发送校验",),
    ),
    ErrorSpec(
        code="E-CFG-005",
        title="Profile 配置有误",
        category="config",
        category_label="配置与启动前检查",
        cause="profile 文件不存在、YAML 解析失败、继承链出现循环，或顶层结构不是键值映射。",
        suggestion="检查 profiles/<名称>.yml 的内容和 extends 继承链；在 GUI 里重新选择 profile 并保存。",
        patterns=(
            r"Profile 不存在",
            r"Profile 循环继承",
            r"Profile 顶层必须是 mapping",
        ),
        exception_types=("ProfileError", "ProfileCycleError", "YAMLError"),
    ),
    ErrorSpec(
        code="E-CFG-010",
        title="Profile 运行配置校验失败",
        category="config",
        category_label="配置与启动前检查",
        cause="profile 里的图片发送 / 招呼语等配置没有通过启动前校验，相关文件可能不存在或格式不对。",
        suggestion="检查当前 profile 的招呼语和发送图片配置，重新上传/保存后再运行；具体原因可看启动日志。",
        patterns=(r"profile 配置校验失败",),
    ),
    ErrorSpec(
        code="E-CFG-006",
        title="筛选规则配置有误",
        category="config",
        category_label="配置与启动前检查",
        cause="profile 里的匹配作用域、匹配方式写错，或正则表达式无效。",
        suggestion=(
            "检查 filters 下的 scope、match 和正则写法；改成 title / title_description、"
            "contains / regex / exact 后保存重试。"
        ),
        patterns=(
            r"未知匹配作用域",
            r"正则表达式无效",
            r"未知匹配方式",
        ),
        exception_types=("FilterConfigError",),
    ),
    ErrorSpec(
        code="E-CFG-009",
        title="名称格式不正确",
        category="config",
        category_label="配置与启动前检查",
        cause="profile 名称只能使用字母、数字、下划线和短横线。",
        suggestion="换一个只含字母、数字、下划线或短横线的名称后重新保存。",
        patterns=(r"profile 名称只能包含",),
    ),
    ErrorSpec(
        code="E-CFG-007",
        title="发送图片配置有误",
        category="config",
        category_label="配置与启动前检查",
        cause="发送图片模式缺少图片、图片路径不存在，或图片格式不受支持。",
        suggestion="重新上传或选择图片，确认图片存在且为 PNG、JPG 或 GIF；保存 profile 后再运行。",
        patterns=(
            r"不支持的发送图片方式",
            r"已启用发送图片，但未配置图片文件",
            r"图片发送模式缺少图片路径",
            r"解析发送图片路径失败",
            r"找不到发送图片",
            r"发送图片不存在",
            r"发送图片格式不支持",
            r"发送图片文件不是有效的",
            r"图片路径不能为空",
            r"图片路径不在允许的目录内",
        ),
    ),
    ErrorSpec(
        code="E-CFG-008",
        title="上传的图片不符合要求",
        category="config",
        category_label="配置与启动前检查",
        cause="图片超过 10 MB、内容为空、格式不支持，或保存路径被同名目录占用。",
        suggestion="换成 10 MB 以内的 PNG/JPG/GIF 图片重新上传；如果提示路径冲突，先删除同名目录再试。",
        patterns=(
            r"图片不能超过 10 MB",
            r"图片文件为空",
            r"图片数据格式无效",
            r"图片数据无效",
            r"仅支持 JPG / PNG / GIF 图片",
            r"发送图片保存路径被同名目录占用",
        ),
    ),
    # ---------- 页面与浏览器 ----------
    ErrorSpec(
        code="E-PAGE-001",
        title="页面筛选失败",
        category="page",
        category_label="页面筛选",
        cause="BOSS 页面筛选控件没找到或点击失败，而当前 profile 开启了 strict 模式。",
        suggestion="关闭 strict，或先手动筛选好 BOSS 页面再运行；也可以刷新页面后重试。",
        patterns=(r"页面筛选失败",),
    ),
    ErrorSpec(
        code="E-BRW-001",
        title="未找到可用浏览器",
        category="browser",
        category_label="浏览器",
        cause="电脑上没有找到 Chrome 或 Edge，或选择的浏览器路径不可用。",
        suggestion=(
            "安装 Google Chrome 或 Microsoft Edge，或在工具里切换浏览器；"
            "macOS 可下载自带 Chromium 的版本。"
        ),
        patterns=(
            r"未找到 .*(Chrome|Edge)",
            r"未找到.*浏览器",
            r"浏览器可执行文件不存在",
            r"Choose the default browser",
            r"Choose Google Chrome",
        ),
    ),
    ErrorSpec(
        code="E-BRW-002",
        title="浏览器启动失败",
        category="browser",
        category_label="浏览器",
        cause=(
            "浏览器没有在限定时间内启动，可能被首次运行/权限提示、安全软件或企业策略拦住，"
            "或配置目录被占用。"
        ),
        suggestion=(
            "先在系统里手动打开 Chrome/Edge 一次并处理提示；关闭残留的工具浏览器后重试。"
            "若仍失败，请把运行日志里的 stderr 片段反馈给维护者。"
        ),
        patterns=(
            r"浏览器启动失败",
            r"Failed to connect to browser",
            r"浏览器进程提前退出",
            r"浏览器调试端口仍未就绪",
        ),
    ),
    ErrorSpec(
        code="E-BRW-003",
        title="打开 BOSS 页面失败",
        category="browser",
        category_label="浏览器",
        cause="浏览器已启动，但没能成功加载 BOSS 页面；可能是网络、代理、登录跳转或页面响应超时。",
        suggestion="先点「打开 BOSS 页面」手动确认页面能打开，检查网络/代理后重试。",
        patterns=(
            r"打开 BOSS 页面失败",
            r"打开页面失败",
            r"页面加载失败",
        ),
    ),
    ErrorSpec(
        code="E-BRW-004",
        title="浏览器页面尚未就绪",
        category="browser",
        category_label="浏览器",
        cause="还没有打开受控的 BOSS 页面，或页面正在加载/被关闭。",
        suggestion="先打开 BOSS 页面并等岗位列表出现再运行；运行中不要手动关闭工具浏览器窗口。",
        patterns=(
            r"浏览器页面尚未打开",
            r"没有受控的 BOSS 页面",
            r"页面尚未打开",
        ),
    ),
    # ---------- 登录与验证 ----------
    ErrorSpec(
        code="E-LGN-001",
        title="登录超时",
        category="login",
        category_label="登录与验证",
        cause="在等待时间内没有检测到已登录 BOSS；可能还没扫码、二维码过期，或登录后页面没有刷新。",
        suggestion="在工具打开的 Chrome 里完成微信扫码登录；二维码过期就刷新页面重新登录。登录成功后重新运行。",
        patterns=(r"登录超时", r"未检测到已登录"),
    ),
    ErrorSpec(
        code="E-LGN-002",
        title="需要完成验证码/安全验证",
        category="login",
        category_label="登录与验证",
        cause="BOSS 弹出了验证码或安全验证；当前配置不会自动绕过。",
        suggestion="在浏览器里手动完成验证，降低运行频率，稍等一会儿再试。频繁出现时先暂停一段时间。",
        patterns=(r"验证码/安全验证", r"检测到验证码"),
    ),
    # ---------- 发送招呼语 ----------
    ErrorSpec(
        code="E-SEND-001",
        title="未找到“立即沟通”按钮",
        category="send",
        category_label="发送招呼语",
        cause="当前岗位卡片没有可点击的“立即沟通”按钮，可能页面没加载完、岗位状态变化，或按钮结构改版。",
        suggestion="确认岗位卡片仍显示“立即沟通”；刷新列表后重试。若同一岗位反复失败，先跳过并保存日志反馈。",
        patterns=(r"立即沟通按钮未找到",),
    ),
    ErrorSpec(
        code="E-SEND-002",
        title="进入聊天页超时",
        category="send",
        category_label="发送招呼语",
        cause=(
            "点击“立即沟通”后，BOSS 可能弹出了确认框、验证码/登录提示，聊天窗口可能开在其他标签页，"
            "或页面改版导致 50 秒内没出现聊天输入框。"
        ),
        suggestion=(
            "先检查 BOSS 聊天记录，确认是否已自动发出默认招呼语，不要重复点同一岗位；"
            "保存页面截图和运行日志反馈。如果开启了发送图片，可先关掉图片模式再试一个岗位。"
        ),
        patterns=(r"进入聊天页失败", r"chat input \(#chat-input\) 未找到"),
    ),
    ErrorSpec(
        code="E-SEND-003",
        title="未找到聊天输入框",
        category="send",
        category_label="发送招呼语",
        cause="进入聊天页后输入框没有出现或已经消失，可能页面没加载完、有弹窗遮挡，或输入框结构改版。",
        suggestion="重新进入该岗位的聊天页再试；确认没有弹窗遮挡输入框。反复出现时请保存页面截图/HTML 和运行日志反馈。",
        patterns=(r"发送消息失败：未找到聊天输入框",),
    ),
    ErrorSpec(
        code="E-SEND-004",
        title="发送后未能返回岗位列表",
        category="send",
        category_label="发送招呼语",
        cause="消息发送后页面没有回到岗位列表，可能停留在聊天页/详情页，或列表加载超时。",
        suggestion="确认浏览器当前页面；手动回到岗位列表后再继续。反复出现时请保存当前 URL 和截图反馈。",
        patterns=(r"发送后未能返回岗位列表",),
    ),
    # ---------- 发送图片 ----------
    ErrorSpec(
        code="E-IMG-001",
        title="未找到聊天图片上传入口",
        category="image",
        category_label="发送图片",
        cause="聊天页里没有出现图片上传控件，可能聊天还没加载完、该会话不支持图片，或页面改版。",
        suggestion="先手动确认该聊天页能否发送图片；等页面加载完整后重试。所有会话都没有入口时，请反馈运行日志和页面截图。",
        patterns=(r"聊天图片上传入口",),
    ),
    ErrorSpec(
        code="E-IMG-002",
        title="触发图片上传失败",
        category="image",
        category_label="发送图片",
        cause="浏览器没能把图片交给页面的上传控件，可能控件被禁用/不可见，或文件选择被浏览器拒绝。",
        suggestion="确认图片文件存在且能打开；重新进入聊天页后重试。仍失败时请反馈图片格式/大小和技术信息。",
        patterns=(r"触发图片上传失败",),
    ),
    ErrorSpec(
        code="E-IMG-003",
        title="无法确认图片发送状态",
        category="image",
        category_label="发送图片",
        cause="读取聊天消息列表失败，或页面迟迟没有渲染出消息；可能页面未加载完、网络慢，或聊天结构改版。",
        suggestion="等聊天页完全加载后再试；先到 BOSS 聊天里确认图片是否已发出，避免重复发送。",
        patterns=(
            r"无法读取当前聊天窗口的己方图片消息数",
            r"无法读取聊天消息状态",
            r"未检测到聊天消息列表",
        ),
    ),
    ErrorSpec(
        code="E-IMG-004",
        title="图片发送超时",
        category="image",
        category_label="发送图片",
        cause="上传后限定时间内没有在聊天区看到新的图片消息；可能是平台限制了图片数量/格式，或上传失败、页面卡顿。",
        suggestion="先到 BOSS 聊天里确认图片是否已发出；检查图片大小和格式、平台是否限制图片数量，稍后再试。",
        patterns=(r"发送图片超时",),
    ),
    ErrorSpec(
        code="E-IMG-005",
        title="图片发送失败，固定招呼语已发出",
        category="image",
        category_label="发送图片",
        cause="固定招呼语在前面步骤已经发出，但后续图片上传或确认失败。",
        suggestion="先到 BOSS 聊天里确认图片是否收到；不要重新运行该岗位，避免重复发招呼语。修复后只补发图片。",
        patterns=(r"图片发送失败（固定招呼语已发送）",),
    ),
    ErrorSpec(
        code="E-IMG-006",
        title="图片发送失败，固定招呼语状态未确认",
        category="image",
        category_label="发送图片",
        cause="发送图片前无法确认固定招呼语是否已经发出（BOSS 可能已自动发送预设招呼语）。",
        suggestion="先到 BOSS 聊天记录确认招呼语状态，再决定是否重试；不要盲目重复运行。",
        patterns=(r"图片发送失败（未确认固定招呼语状态）",),
    ),
    ErrorSpec(
        code="E-IMG-007",
        title="图片发送失败",
        category="image",
        category_label="发送图片",
        cause="图片上传或发送确认过程中出错，具体原因见技术信息。",
        suggestion="检查聊天页状态和图片文件后重试；先确认图片是否已经发出，避免重复。",
        patterns=(r"图片发送失败",),
    ),
    # ---------- 通用兜底（类匹配放在文案规则之后） ----------
    ErrorSpec(
        code="E-NET-001",
        title="等待响应超时",
        category="network",
        category_label="网络与页面响应",
        cause="浏览器或页面在限定时间内没有响应，可能页面卡住、网络不稳定，或 BOSS 响应慢。",
        suggestion="等页面加载稳定后重试；检查网络/代理。若反复出现，请保存运行日志反馈。",
        exception_types=("TimeoutError",),
    ),
    ErrorSpec(
        code="E-NET-002",
        title="网络连接失败",
        category="network",
        category_label="网络与页面响应",
        cause="连接 BOSS 或浏览器调试端口失败，可能网络断开、代理异常，或浏览器已退出。",
        suggestion="确认网络/代理和浏览器窗口正常后重试。",
        exception_types=("ConnectionError",),
    ),
    ErrorSpec(
        code="E-FS-001",
        title="文件读写失败",
        category="filesystem",
        category_label="文件读写",
        cause="文件不存在、被占用、没有权限，或磁盘空间不足。",
        suggestion="关闭可能占用该文件的程序，确认目录可写且磁盘空间充足后重试。",
        exception_types=("OSError",),
    ),
    ErrorSpec(
        code="E-CFG-099",
        title="输入或配置不合法",
        category="config",
        category_label="配置与启动前检查",
        cause="提交的参数、profile 或上传内容没有通过校验。",
        suggestion=(
            "对照错误信息检查刚填写或修改的内容，修正后重新保存或重试；"
            "若运行中突然出现且与输入无关，请反馈错误码和运行日志。"
        ),
        exception_types=("ValueError",),
    ),
    ErrorSpec(
        code="E-UNKNOWN-001",
        title="程序内部发生未预期错误",
        category="unknown",
        category_label="未知错误",
        cause="出现了错误清单之外的情况，可能是程序 bug、页面改版或运行环境异常。",
        suggestion=(
            "重启应用/浏览器后再试；若再次出现，请复制错误码和运行日志"
            "（需要时把 LOGLEVEL 设为 DEBUG），并附上当时页面截图反馈。"
        ),
    ),
)

_SPEC_BY_CODE: dict[str, ErrorSpec] = {spec.code: spec for spec in ERROR_SPECS}
_UNKNOWN_SPEC = _SPEC_BY_CODE["E-UNKNOWN-001"]
_MAX_MESSAGE_CHARS = 800


def get_error_spec(code: str) -> ErrorSpec | None:
    """按错误码查目录；未知 code 返回 None。"""
    return _SPEC_BY_CODE.get(code)


def _clip(text: str, limit: int = _MAX_MESSAGE_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _raw_message(exc: BaseException) -> str:
    text = str(exc).strip()
    return text or type(exc).__name__


def _technical_message(exc: BaseException) -> str:
    """保留异常类型和 ``raise ... from ...`` 链，方便反馈时定位。"""
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(parts) < 5:
        seen.add(id(current))
        text = str(current).strip()
        parts.append(f"{type(current).__name__}: {text}" if text else type(current).__name__)
        current = current.__cause__ or current.__context__
    return " <- ".join(parts)


def _exception_class_names(exc: BaseException) -> tuple[str, ...]:
    return tuple(cls.__name__ for cls in type(exc).__mro__)


def _find_spec(exc: BaseException, raw: str) -> ErrorSpec | None:
    explicit_code = getattr(exc, "code", None)
    if isinstance(explicit_code, str) and explicit_code in _SPEC_BY_CODE:
        return _SPEC_BY_CODE[explicit_code]

    class_names = _exception_class_names(exc)
    for spec in ERROR_SPECS:
        for pattern in spec.patterns:
            if re.search(pattern, raw, re.IGNORECASE):
                return spec
        if spec.exception_types and any(name in spec.exception_types for name in class_names):
            return spec
    return None


def _message_for(spec: ErrorSpec, exc: BaseException, raw: str) -> str:
    if spec.code == _UNKNOWN_SPEC.code:
        return f"发生未预期错误（{type(exc).__name__}: {raw}），本次运行已停止。"
    # 类兜底的原始消息可能是英文系统错误（如 [Errno 13] Permission denied），
    # 在前面补上中文标题，避免用户只看到一串英文。
    if not spec.patterns and raw and raw != type(exc).__name__:
        return _clip(f"{spec.title}（{type(exc).__name__}: {raw}）")
    if raw and raw != type(exc).__name__:
        return _clip(raw)
    return f"{spec.title}。"


def describe_exception(
    exc: BaseException,
    *,
    job_index: int | None = None,
    job_title: str = "",
    url: str = "",
    context: Mapping[str, Any] | None = None,
) -> ErrorInfo:
    """把任意异常转成用户可读的 :class:`ErrorInfo`。

    ``context`` 目前支持与关键字参数相同的字段（``job_index`` / ``job_title`` /
    ``url``），保留给未来调用方扩展；关键字参数优先。
    """
    ctx = dict(context or {})
    if job_index is None:
        job_index = ctx.get("job_index") if isinstance(ctx.get("job_index"), int) else None
    if not job_title:
        job_title = str(ctx.get("job_title") or "")
    if not url:
        url = str(ctx.get("url") or "")

    raw = _raw_message(exc)
    spec = _find_spec(exc, raw) or _UNKNOWN_SPEC
    return ErrorInfo(
        code=spec.code,
        title=spec.title,
        message=_message_for(spec, exc, raw),
        cause=spec.cause,
        suggestion=spec.suggestion,
        category=spec.category,
        category_label=spec.category_label,
        technical=_technical_message(exc),
        job_index=job_index,
        job_title=job_title,
        url=url,
    )


def log_error_info(info: ErrorInfo, logger) -> None:
    """把错误信息写入 Python  logger，供 GUI「运行日志」展示/复制。"""
    for line in info.log_lines():
        logger.error("%s", line)


def format_error_log(info: ErrorInfo) -> str:
    """纯文本版本，给 CLI / 报告使用。"""
    return "\n".join(info.log_lines())


def format_error_brief(info: ErrorInfo) -> str:
    """给 IPC 弹窗/日志用的短版本：错误码 + 标题 + 说明 + 建议。"""
    lines = [f"[{info.code}] {info.title}：{info.message}"]
    if info.suggestion:
        lines.append(f"建议操作：{info.suggestion}")
    return "\n".join(lines)
