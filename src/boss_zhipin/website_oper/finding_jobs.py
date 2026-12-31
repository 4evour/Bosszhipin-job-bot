"""nodriver-backed BOSS automation.

整个模块对外**全部是 async 函数**。调用方（``write_response.py`` 主循环）
也必须 async，并由 ``main.py`` 用 ``uc.loop().run_until_complete(...)`` **整段
跑在一个事件循环里**。

为什么这么设计：之前对外是 sync facade（每个公开函数内部 ``_run`` 调一次
``uc.loop().run_until_complete``），结果每次 enter/exit 事件循环都让 nodriver
的 CDP websocket 进入半死状态，下一次 evaluate 直接 hang 到 timeout。
``scripts/probe_click_card.py`` 单 coroutine 跑同样的 evaluate 是秒返回，
证实就是 sync facade 模式跟 nodriver 的活跃性需求不兼容。
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import nodriver as uc
from nodriver import Config

from boss_zhipin.errors import CodedError
from boss_zhipin.website_oper.browser_choice import select_browser

log = logging.getLogger(__name__)

# 持久化 Chrome profile：第一次手动扫码后 cookie 会留下，之后跑就跳过登录。
# 可用 BOSS_CHROME_PROFILE 环境变量覆盖路径。
CHROME_PROFILE_DIR = os.path.abspath(
    os.environ.get("BOSS_CHROME_PROFILE", "./chrome_profile")
)

_browser: uc.Browser | None = None
_tab: uc.Tab | None = None
_browser_name: str | None = None

# nodriver 0.48/0.50 的 Browser.start() 只做 5 次 HTTP 探测（约 3 秒）就抛
# "Failed to connect to browser"。macOS 冷启动 Chrome/Edge 经常更久；这里自己
# 启动浏览器并给它更长的就绪窗口，而不是失败就立刻杀进程重来。
_BROWSER_START_TIMEOUT = 20.0
_BROWSER_START_ATTEMPTS = 2
_BROWSER_RETRY_DELAY = 1.5
_CDP_POLL_INTERVAL = 0.25
_STDERR_TAIL_CHARS = 1500
_LOGIN_WAIT_SECONDS = 300


@dataclass(frozen=True)
class JobPosting:
    title: str
    description: str
    company: str = ""
    location: str = ""
    salary: str = ""
    tags: list[str] | None = None
    boss_name: str = ""
    boss_active_status: str = ""
    education: str = ""
    detail_url: str = ""


def get_tab() -> uc.Tab | None:
    """同步读当前控制的 Tab 引用。仅用作内省。"""
    return _tab


def get_driver():
    raise RuntimeError(
        "get_driver() 已移除：项目已迁到 nodriver，没有 Selenium driver。"
        "请改用 finding_jobs 里的 async helper（get_text_by_css/click_by_xpath/"
        "wait_for_css/send_chat_message/navigate_back）。"
    )


def _on_login_page(url: str) -> bool:
    return any(s in url for s in ("/web/user/", "passport-zp", "/login"))


def _is_logged_in_from_page_state(url: str, info: dict) -> bool:
    """从 URL + DOM 探测结果判断登录态。

    BOSS 现在未登录时不一定停在登录页：可能落在职位列表页，但顶部仍有
    "登录/注册"，详情正文也会显示"登录查看完整内容"。这些都必须判为未登录，
    否则主流程会误以为已登录，直接开始抓 JD。
    """
    if _on_login_page(url):
        return False
    if info.get("loginWallVisible"):
        return False
    if info.get("headerLoginVisible"):
        return False
    if info.get("loginRequiredVisible"):
        return False
    return True


async def _is_logged_in() -> bool:
    """判定登录态：URL + DOM 双 check。

    早期 BOSS 对未登录用户一定 redirect 到 ``/web/user/`` 类路径，只看 URL 够用。
    现在它经常**不 redirect**，而是直接在 ``/web/geek/...`` 原地盖一个登录浮层。
    只看 URL 会把这种情况误判成已登录，后续 ``get_job_description`` 抓到的是
    浮层背后的 ``<style>`` 噪音（关键词命中 0/2 → feed_exhausted 假阴性）。

    所以加一层 DOM 探测：页面里有可见的登录浮层就强制判未登录。选不到浮层时
    退回原 URL 判定，避免 BOSS 改 class 名后把真实已登录态误杀。
    """
    if _tab is None:
        return False
    # URL 命中已知登录页路径 → 直接未登录，连 DOM 都不用问
    if _on_login_page(_tab.url):
        return False

    # BOSS 的登录浮层 class 名换过几版：boss-login-dialog / login-dialog-wrap /
    # loginDialog 等，统一用 attribute selector 兜
    js = """
    JSON.stringify((() => {
      const visible = (el) => {
        if (!el) return false;
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden') return false;
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
      };
      const wall = document.querySelector(
        '[class*="login-dialog"], [class*="boss-login"], '
        + '[class*="loginDialog"], [class*="login-wrap"]'
      );
      const headerLogin = document.querySelector(
        '.header-login-btn, a[ka="header-login"], [ka="guide_login_btn_click"], '
        + '.guide-login-btn, .zp-job-list-login-card'
      );
      const bodyText = document.body ? document.body.innerText || '' : '';
      return {
        loginWallVisible: visible(wall),
        headerLoginVisible: visible(headerLogin),
        loginRequiredVisible: bodyText.includes('登录查看完整内容')
          || bodyText.includes('登录账号，查看更多好职位')
      };
    })());
    """
    info = await _safe_evaluate(js, timeout=5)
    logged_in = _is_logged_in_from_page_state(_tab.url, info)
    if not logged_in:
        log.info("页面上有未登录信号 %s → 判未登录，走扫码", info)
        return False
    return True


async def _wait_url_stable(stable_for: float = 2.0, timeout: float = 30) -> str:
    """等到 tab.url 连续 stable_for 秒不变，避开 BOSS 登录页的重定向抖动。"""
    end = asyncio.get_event_loop().time() + timeout
    last_url = _tab.url
    last_change = asyncio.get_event_loop().time()
    while asyncio.get_event_loop().time() < end:
        cur = _tab.url
        now = asyncio.get_event_loop().time()
        if cur != last_url:
            last_url = cur
            last_change = now
        elif now - last_change >= stable_for:
            return cur
        await asyncio.sleep(0.2)
    return last_url


# ---------- 浏览器生命周期 ----------


async def shutdown() -> None:
    """关 Chrome 并清空模块级 ``_browser`` / ``_tab``。

    给 GUI 用——用户点"重置"想从头来一遍时调一次，否则下次
    ``open_browser_with_options`` 会留旧 Chrome 进程。CLI 不需要：``main.py``
    退出时 OS 会清理子进程。

    ``Browser.stop()`` 是同步函数，但本函数声明 ``async`` 是为了让 GUI
    runner 能 ``await shutdown()``（runner 一律 await，sync/async 不混用）。

    重启注意：这只关工具启动的浏览器 进程；nodriver 跟 uvloop 的重启不兼容问题需要
    GUI 入口传 ``loop="asyncio"`` 才能彻底解决（见 project memory）。
    """
    global _browser, _tab, _browser_name
    if _browser is not None:
        try:
            _browser.stop()
        except Exception as e:
            log.warning("browser.stop() 失败（不致命）: %s", e)
    _browser = None
    _tab = None
    _browser_name = None


def _clear_singleton_locks(profile_dir: str) -> None:
    """删掉 profile 里残留的 Singleton 锁文件。

    上次 Chrome 没退干净会留下 ``SingletonLock/Cookie/Socket``，新 Chrome 看到会
    误判 profile 被占。纯文件操作，便于单测。
    """
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        try:
            os.remove(os.path.join(profile_dir, name))
        except FileNotFoundError:
            pass
        except Exception as e:  # noqa: BLE001 — best-effort 清理，失败不致命
            log.debug("清 Singleton 锁 %s 跳过：%s", name, e)


def _kill_profile_chrome(profile_dir: str) -> None:
    """杀掉占着本 profile 的残留 Chrome（上次 run 崩了没收掉的孤儿）。

    profile 目录本工具独占，``--user-data-dir=<profile>`` 命中的一定是我们自己的
    残留，杀掉安全。这是用户实测的"连接失败"根因：上次启动起了 Chrome 但 CDP 没
    连上，孤儿一直占着 profile，下次再起就被锁。
    """
    profile_abs = os.path.abspath(profile_dir)
    if sys.platform == "win32":
        _kill_profile_chrome_windows(profile_abs)
        return
    try:
        subprocess.run(
            ["pkill", "-f", profile_abs],
            capture_output=True, timeout=5,
        )
    except Exception as e:  # noqa: BLE001 — 没装 pkill / 无匹配都不致命
        log.debug("pkill 残留 Chrome 跳过：%s", e)


def _kill_profile_chrome_windows(profile_dir: str) -> None:
    """Windows 下按命令行里的 user-data-dir 回收工具专用浏览器。"""
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        log.debug("找不到 PowerShell，跳过 Windows Chrome 回收")
        return
    script = r"""
$profile = [System.IO.Path]::GetFullPath($env:BOSS_BROWSER_REAP_PROFILE)
$escaped = [Regex]::Escape($profile)
$processes = Get-CimInstance Win32_Process | Where-Object {
  $_.CommandLine -and $_.Name -in @('chrome.exe', 'msedge.exe') -and
  $_.CommandLine -match ('(?:^|\s)"?--user-data-dir="?' + $escaped + '"?(?:\s|$)')
}
foreach ($p in $processes) {
  try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop } catch {}
}
"""
    try:
        subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "BOSS_BROWSER_REAP_PROFILE": profile_dir},
            capture_output=True,
            timeout=10,
        )
    except Exception as e:  # noqa: BLE001 — best-effort 清理，失败不致命
        log.debug("Windows 回收工具专用浏览器 跳过：%s", e)


def _reap_profile_chrome(profile_dir: str) -> None:
    """起浏览器前的自清理：先收掉占 profile 的孤儿 Chrome，再清 Singleton 锁。"""
    _kill_profile_chrome(profile_dir)
    _clear_singleton_locks(profile_dir)


def _read_cdp_version(host: str, port: int, timeout: float = 1.0) -> dict | None:
    """同步探测 Chrome DevTools Protocol 的 ``/json/version``。"""
    try:
        with urllib.request.urlopen(
            f"http://{host}:{port}/json/version", timeout=timeout
        ) as response:
            info = json.loads(response.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 — 端口没开/超时/JSON 不完整都算「还没就绪」
        return None
    if isinstance(info, dict) and info.get("webSocketDebuggerUrl"):
        return info
    return None


async def _cdp_ready(host: str, port: int) -> bool:
    """不阻塞事件循环地问一次 CDP 是否已经可以连接。"""
    return await asyncio.to_thread(_read_cdp_version, host, port, 1.0) is not None


async def _wait_for_cdp_ready(
    host: str,
    port: int,
    process: asyncio.subprocess.Process,
    timeout: float,
) -> bool:
    """在 ``timeout`` 秒内轮询 CDP；浏览器进程提前退出时立即放弃。"""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        if process.returncode is not None:
            return False
        if await _cdp_ready(host, port):
            return True
        if loop.time() >= deadline:
            return False
        await asyncio.sleep(_CDP_POLL_INTERVAL)


def _process_stderr_text(handle) -> str:
    """读取临时文件里的浏览器 stderr（只用于启动失败时的诊断）。"""
    try:
        handle.flush()
        handle.seek(0)
        return handle.read().decode("utf-8", "replace").strip()
    except Exception:  # noqa: BLE001 — 诊断信息读不到不应该盖住原始异常
        return ""


async def _stop_process(process: asyncio.subprocess.Process) -> None:
    """结束本次启动出来、但还没被 nodriver 接管的浏览器进程。"""
    if process.returncode is not None:
        return
    try:
        process.terminate()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(process.wait(), timeout=5)
    except asyncio.TimeoutError:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        await process.wait()


async def _start_browser_with_retry(
    config: Config,
    attempts: int | None = None,
    startup_timeout: float | None = None,
    retry_delay: float | None = None,
) -> uc.Browser:
    """启动浏览器并等 CDP 就绪，再让 nodriver 连接。

    不直接让 ``uc.start(config)`` 负责启动，是因为 nodriver 0.48/0.50 的
    ``Browser.start()`` 只轮询约 3 秒（5 次 HTTP 探测、间隔 0.5s）就抛
    "Failed to connect to browser"。macOS 冷启动 Chrome/Edge（首次创建 profile、
    Gatekeeper 校验）经常超过这个窗口。

    旧逻辑失败后立刻 ``pkill`` 再重试，慢机器上会把自己刚启动、其实还在初始化
    的浏览器连续杀掉 3 次：用户看到窗口反复闪一下就没了，最后收到那段通用
    报错。现在进程只要还活着就继续等；只有进程退出或确实超时才回收并重试。
    """
    total_attempts = attempts if attempts is not None else _BROWSER_START_ATTEMPTS
    timeout = startup_timeout if startup_timeout is not None else _BROWSER_START_TIMEOUT
    delay = retry_delay if retry_delay is not None else _BROWSER_RETRY_DELAY
    executable = str(config.browser_executable_path)
    if not os.path.isfile(executable):
        raise FileNotFoundError(f"浏览器可执行文件不存在：{executable}")

    config.host = config.host or "127.0.0.1"
    fixed_port = config.port
    last_failure = ""
    last_exception: Exception | None = None
    for attempt in range(1, total_attempts + 1):
        stderr = None
        process: asyncio.subprocess.Process | None = None
        stderr_text = ""
        last_exception = None
        try:
            # 每次重试都换一个探测端口，避免上一轮的端口被别的进程占走。
            if not fixed_port:
                config.port = uc.util.free_port()
            stderr = tempfile.TemporaryFile()
            process = await asyncio.create_subprocess_exec(
                executable,
                *config(),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=stderr,
            )
            if await _wait_for_cdp_ready(config.host, config.port, process, timeout):
                # host/port 都已设置时 nodriver 不会再启动浏览器，只会连接它。
                browser = await uc.start(config=config)
                # nodriver 0.48/0.50 的 Browser.stop() 通过这两个私有字段结束子进程；
                # 升级 nodriver 时要复核，否则 shutdown 可能留下孤儿浏览器。
                browser._process = process
                browser._process_pid = process.pid
                process = None  # 生命周期交给 Browser.stop()/nodriver 管理
                return browser
            if process.returncode is None:
                last_failure = f"等待 {timeout:g} 秒后浏览器调试端口仍未就绪"
            else:
                last_failure = f"浏览器进程提前退出（exit code {process.returncode}）"
        except Exception as e:  # noqa: BLE001 — 汇总后转成带 stderr 的可诊断错误
            last_failure = f"{type(e).__name__}: {e}"
            last_exception = e
        finally:
            # 即使清理期间任务被取消，也要清临时文件并回收该 profile 的进程。
            try:
                if process is not None:
                    await _stop_process(process)
            finally:
                if process is not None:
                    _reap_profile_chrome(config.user_data_dir)
                if stderr is not None:
                    stderr_text = _process_stderr_text(stderr)
                    stderr.close()

        if stderr_text:
            last_failure += (
                "\n浏览器 stderr 末尾：\n"
                + stderr_text[-_STDERR_TAIL_CHARS:]
            )
        log.warning(
            "浏览器启动失败（第 %d/%d 次，%s）：%s",
            attempt,
            total_attempts,
            executable,
            last_failure,
        )
        if attempt < total_attempts:
            await asyncio.sleep(delay * attempt)

    error = CodedError(
        "E-BRW-002",
        f"浏览器启动失败：{executable}\n"
        f"配置目录：{config.user_data_dir}\n"
        f"{last_failure}\n"
        "请确认浏览器能手动打开；若系统有首次运行/权限/企业策略提示，请先处理后再点「打开 BOSS 页面」。"
    )
    if last_exception is not None:
        raise error from last_exception
    raise error


async def open_browser_with_options(url: str, browser: str) -> None:
    """启动指定浏览器并打开 URL。CLI 也可传入原有的 ``chrome``。"""
    selected = select_browser(browser)
    await _open_selected_browser(url, *selected)


async def _open_selected_browser(url: str, browser: str, executable: str) -> None:
    global _browser, _tab, _browser_name
    await shutdown()
    profile_dir = CHROME_PROFILE_DIR if browser == "chrome" else f"{CHROME_PROFILE_DIR}-{browser}"
    os.makedirs(profile_dir, exist_ok=True)
    config = Config(user_data_dir=profile_dir, browser_executable_path=executable, headless=False)
    _reap_profile_chrome(profile_dir)
    _browser = await _start_browser_with_retry(config)
    try:
        _tab = await _browser.get(url, new_window=True)
    except Exception as e:
        await shutdown()
        raise CodedError(
            "E-BRW-003",
            f"打开 BOSS 页面失败（{url}）：{type(e).__name__}: {e}",
        ) from e
    _browser_name = browser
    try:
        await _tab.activate()
        await _tab.bring_to_front()
    except Exception as e:
        log.warning("激活控制 tab 失败（%s），不影响后续操作", e)

    log.info("页面加载中... 当前URL: %s", _tab.url)
    stable_url = await _wait_url_stable(stable_for=2.0, timeout=30)
    log.info("页面已稳定，当前URL: %s", stable_url)


async def prepare_manual_boss_page(url: str = "", browser: str = "auto") -> dict:
    """在所选浏览器中打开或复用受控的 BOSS 页面。"""
    target_url = (url or "").strip() or RECOMMEND_URL
    selected, executable = select_browser(browser)
    if _tab is not None and _browser_name == selected and "zhipin.com" in get_current_url():
        await ensure_current_tab()
    else:
        await _open_selected_browser(target_url, selected, executable)
    return {**get_browser_page_state(), "browser": selected}


async def ensure_current_tab() -> None:
    """复用当前受控 tab，不新开 URL。

    给 GUI 的“我已在浏览器手动筛好，继续从当前页面抓取”使用。
    """
    if _tab is None:
        await prepare_manual_boss_page()
        return
    try:
        await _tab.activate()
        await _tab.bring_to_front()
    except Exception as e:
        log.warning("激活当前 tab 失败（%s），继续尝试使用当前页面", e)


def get_current_url() -> str:
    """返回当前受控 tab 的 URL；没有 tab 时返回空字符串。"""
    return str(getattr(_tab, "url", "") or "")


def get_browser_page_state() -> dict:
    """返回当前受控页面的轻量状态，供 GUI 展示和调试。"""
    if _tab is None:
        return {
            "has_tab": False,
            "url": "",
            "title": "",
            "loaded_job_count": 0,
        }
    return {
        "has_tab": True,
        "url": str(getattr(_tab, "url", "") or ""),
        "title": "",
        "loaded_job_count": 0,
    }


async def log_in() -> None:
    """识别登录状态；未登录则点开微信扫码，等用户扫码登录。"""
    if await _is_logged_in():
        log.info("检测到已登录（profile: %s），跳过扫码", CHROME_PROFILE_DIR)
        return

    cur_url = _tab.url
    log.info("log_in 入口 URL: %s", cur_url)

    if not _on_login_page(cur_url):
        try:
            login_btn = await _tab.find("登录", best_match=True, timeout=15)
            if login_btn:
                await login_btn.click()
                log.info("已点击 header 登录入口")
                await _wait_url_stable(stable_for=2.0, timeout=15)
        except Exception as e:
            log.warning("找不到 header 登录入口（%s），尝试直接在当前页找微信入口", e)

    try:
        wechat_btn = await _tab.find("微信", best_match=True, timeout=10)
        if wechat_btn:
            await wechat_btn.click()
            log.info("已点击微信登录入口，请扫码...")
        else:
            log.warning("未自动点上微信入口，请在浏览器里手动选择登录方式")
    except Exception as e:
        log.warning("查找微信入口出错（%s），请手动选择登录方式", e)

    log.info("等待扫码登录... (最多 %d 秒)", _LOGIN_WAIT_SECONDS)
    deadline = asyncio.get_event_loop().time() + _LOGIN_WAIT_SECONDS
    while asyncio.get_event_loop().time() < deadline:
        if await _is_logged_in():
            log.info("登录成功！cookie 已写入 profile，下次跑应该不用再扫")
            return
        await asyncio.sleep(2)
    raise CodedError(
        "E-LGN-001",
        f"登录超时：等待 {_LOGIN_WAIT_SECONDS} 秒仍未检测到已登录 BOSS。"
        "请在工具打开的浏览器里完成微信扫码登录后重试。",
    )


# ---------- JS 评估辅助 ----------


async def _safe_evaluate(js: str, timeout: float = 10) -> dict:
    """跑 ``tab.evaluate(js)``，期望 JS 自己 ``JSON.stringify`` 返回字符串。

    自带 ``asyncio.wait_for`` 兜底 + JSON 解析容错 —— 永远不抛、永远返回 dict
    （失败时空 dict）。
    """
    js_head = js.strip()[:80].replace("\n", " ")
    try:
        raw = await asyncio.wait_for(_tab.evaluate(js), timeout=timeout)
    except asyncio.TimeoutError:
        log.warning("evaluate 超过 %ss 没返回（JS: %s...）", timeout, js_head)
        return {}
    except Exception as e:
        log.warning("evaluate 抛 %s: %s（JS: %s...）", type(e).__name__, e, js_head)
        return {}
    if isinstance(raw, tuple):
        raw = raw[0]
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            log.warning("JS 返回不是合法 JSON：%s（前 200 字符：%r）", e, raw[:200])
            return {}
    if isinstance(raw, dict):
        return raw
    log.warning("evaluate 返回类型 %s（不是 str/dict）：%r", type(raw).__name__, repr(raw)[:200])
    return {}


async def _js_click_at_index(css_selector: str, index_1: int) -> dict:
    """在 JS 里点 ``css_selector`` 命中的第 N 个元素（1-indexed）。"""
    js = f"""
    JSON.stringify((() => {{
      try {{
        const els = document.querySelectorAll({json.dumps(css_selector)});
        if (els.length < {index_1}) return {{ok: false, total: els.length}};
        els[{index_1 - 1}].click();
        return {{ok: true, total: els.length}};
      }} catch (e) {{
        return {{ok: false, error: String(e), stack: e.stack || ''}};
      }}
    }})())
    """
    return await _safe_evaluate(js)


async def _js_click_job_card_and_get_title(index_1: int) -> dict:
    """点击第 N 个岗位卡，并返回岗位卡文本。"""
    js = f"""
    JSON.stringify((() => {{
      try {{
        const cards = document.querySelectorAll('.job-card-box');
        if (cards.length < {index_1}) return {{ok: false, total: cards.length}};
        const card = cards[{index_1 - 1}];
        const titleEl = card.querySelector('.job-name, .job-title, [class*="job-name"], [class*="job-title"]');
        const text = ((titleEl && titleEl.innerText) || card.innerText || '').trim();
        const title = text.split('\\n').map((line) => line.trim()).find(Boolean) || '';
        card.click();
        return {{ok: true, total: cards.length, title, cardText: (card.innerText || '').trim()}};
      }} catch (e) {{
        return {{ok: false, error: String(e), stack: e.stack || ''}};
      }}
    }})())
    """
    return await _safe_evaluate(js)


async def _js_wait_text(css_selector: str, min_len: int, timeout_s: float) -> str | None:
    """轮询直到 ``css_selector`` 命中且 ``text.length >= min_len``，返回 text；超时返回 None。"""
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        js = f"""
        JSON.stringify((() => {{
          try {{
            const el = document.querySelector({json.dumps(css_selector)});
            if (!el) return {{ok: false, reason: 'not_found'}};
            // 用 innerText 而非 textContent：BOSS 反爬往 JD 里塞了 <style> 块（其 CSS
            // 源码会被 textContent 读出来）+ display:none / width:0.1px 的隐藏诱饵 span
            // （逐字插 "来自BOSS直聘"/"kanzhun" 把真词劈开，导致关键词匹配全废、命中骤降）。
            // innerText 只返回「渲染可见」文本，自动排除 <style> 源码和隐藏元素，拿到干净
            // JD 正文。诊断见 scripts/probe_jd_extract.py（s1=textContent 脏 / s2=innerText 净）。
            const text = (el.innerText || '').trim();
            if (text.length < {min_len}) return {{ok: false, reason: 'too_short', len: text.length}};
            return {{ok: true, text: text}};
          }} catch (e) {{
            return {{ok: false, error: String(e)}};
          }}
        }})())
        """
        result = await _safe_evaluate(js, timeout=5)
        if result.get("ok"):
            return result["text"]
        await asyncio.sleep(0.5)
    return None


async def _xpath_safe(xp: str, timeout: float = 3.0) -> list:
    """``tab.xpath`` 的兜底封装（保留给 ``select_dropdown_option`` 用，主路径已不依赖它）。"""
    try:
        result = await asyncio.wait_for(
            _tab.xpath(xp, timeout=timeout),
            timeout=timeout + 2,
        )
        return result or []
    except asyncio.TimeoutError:
        log.warning("xpath 超时: %s", xp[:80])
        return []
    except Exception as e:
        log.warning("xpath 出错: %s: %s", type(e).__name__, e)
        return []


# ---------- 业务 helper ----------


async def select_dropdown_option(label: str) -> None:
    """空 label 表示用 BOSS 默认推荐 feed，不主动选 tag。"""
    if not label:
        log.info("[select_dropdown_option] label 为空，沿用当前推荐 feed")
        return
    log.info("[select_dropdown_option] label=%r", label)

    log.info("  路径 1: 找推荐 tag chip ...")
    chip_xp = (
        "//*[contains(@class,'recommend-job-btn')"
        " and contains(@class,'has-tooltip')]"
    )
    chips = await _xpath_safe(chip_xp, timeout=3)
    log.info("    找到 %d 个 tag chip", len(chips))
    for el in chips:
        text = (el.text or "").strip()
        if label in text:
            log.info("    → 命中 %r，点击", text)
            await el.click()
            return

    log.info("  路径 2: 找下拉菜单触发器 ...")
    trigger = await _xpath_safe(
        "//*[@id='wrap']/div[2]/div[1]/div/div[1]/div", timeout=3
    )
    if trigger:
        log.info("    → 点开下拉")
        await trigger[0].click()
        await _xpath_safe(
            "//ul[contains(@class,'dropdown-expect-list')]", timeout=3
        )
        options = await _xpath_safe(
            f"//li[contains(text(), '{label}')]", timeout=3
        )
        if options:
            log.info("    → 命中下拉 option %r，点击", label)
            await options[0].click()
            return
        log.info("    下拉里没有 %r", label)
    else:
        log.info("    没找到下拉触发器")

    log.info("  路径 3: fallback —— 用 BOSS 默认的推荐 feed 继续（不主动选 tag）")


_PAGE_FILTER_LABELS = {
    "city": "城市",
    "education": "学历",
    "boss_active": "BOSS活跃",
    "experience": "经验",
    "salary": "薪资待遇",
    "company_scale": "公司规模",
    "industry": "行业",
}

_BOSS_ACTIVE_PATTERNS = (
    "刚刚活跃",
    "今日活跃",
    "3日内活跃",
    "本周活跃",
    "本月活跃",
    "3月内活跃",
    "刚刚在线",
)


def extract_boss_active_status(text: str) -> str:
    """从岗位卡片或详情文本里提取 BOSS 活跃状态。"""
    if not text:
        return ""
    for pattern in _BOSS_ACTIVE_PATTERNS:
        if pattern in text:
            return pattern
    match = re.search(r"\d+日内活跃|\d+月内活跃", text)
    return match.group(0) if match else ""


async def click_filter_value(group_name: str, value: str, timeout: float = 5) -> bool:
    """按页面筛选组和值文本尽力点击。

    BOSS 的筛选 DOM 经常变，这里只依赖可见文本：先点筛选组标题，再点具体值。
    找不到时返回 False，由 ``apply_page_filters`` 决定 warning 继续还是 strict 中止。
    """
    if _tab is None:
        return False
    group_label = _PAGE_FILTER_LABELS.get(group_name, group_name)
    try:
        group = await _tab.find(group_label, best_match=True, timeout=timeout)
        if group:
            await group.click()
            await asyncio.sleep(0.3)
    except Exception as e:
        log.debug("页面筛选组 %s 点击失败，继续尝试直接点击值：%s", group_label, e)

    try:
        option = await _tab.find(value, best_match=True, timeout=timeout)
        if not option:
            return False
        await option.click()
        log.info("页面筛选已点击：%s=%s", group_name, value)
        return True
    except Exception as e:
        log.warning("页面筛选值点击失败：%s=%s，%s", group_name, value, e)
        return False


async def apply_page_filters(
    filters: dict | None,
    *,
    emit_event: Callable[[dict], None] | None = None,
) -> None:
    """执行 profile.page_filters。

    默认 ``strict=false``：页面筛选点不上只记 warning，后续仍由本地规则兜底。
    """
    if not isinstance(filters, dict) or not filters:
        return
    strict = bool(filters.get("strict", False))
    clicked_any = False
    for group_name, config in filters.items():
        if group_name == "strict" or not isinstance(config, dict):
            continue
        if not bool(config.get("enabled", True)):
            continue
        values = [str(item).strip() for item in config.get("values") or [] if str(item).strip()]
        for value in values:
            ok = await click_filter_value(str(group_name), value)
            if ok:
                if emit_event:
                    emit_event(
                        {
                            "group": str(group_name),
                            "value": value,
                            "status": "success",
                            "message": f"页面筛选成功：{_PAGE_FILTER_LABELS.get(str(group_name), str(group_name))}={value}",
                        }
                    )
                clicked_any = True
                continue
            label = _PAGE_FILTER_LABELS.get(str(group_name), str(group_name))
            message = f"页面筛选失败：{label}={value}"
            if strict:
                raise CodedError("E-PAGE-001", message)
            detailed_message = f"{message}。已继续运行，本地规则继续兜底。"
            suggestion = "你可以在 BOSS 页面手动筛选到合适页面，再回到 GUI 直接点击开始运行。"
            log.warning("%s%s", detailed_message, suggestion)
            if emit_event:
                emit_event(
                    {
                        "group": str(group_name),
                        "value": value,
                        "status": "failed",
                        "message": detailed_message,
                        "suggestion": suggestion,
                    }
                )
    if clicked_any:
        await asyncio.sleep(1)


async def captcha_visible() -> bool:
    """保守检测验证码/安全校验页；命中时主流程停止，不做绕过。"""
    result = await _safe_evaluate(
        """
        JSON.stringify((() => {
          const text = document.body ? document.body.innerText || '' : '';
          return {text};
        })())
        """,
        timeout=5,
    )
    text = str(result.get("text") or "")
    return any(word in text for word in ("验证码", "安全验证", "拖动滑块", "完成验证"))


# BOSS 详情面板顶部的 UI 文字（按钮 / 区块标题），不是 JD 正文。innerText 会把它们
# 带在最前面（"举报\n微信扫码分享\n职位描述\n…"），剥掉让喂给匹配/LLM 的更纯。
_JD_NOISE_LINES = frozenset({"举报", "微信扫码分享", "微信分享", "分享", "职位描述", "立即沟通", "收藏"})


def _strip_jd_noise(text: str) -> str:
    """剥掉 JD 文本**开头连续**的页面 UI 噪声行。

    只剥开头那几行（举报 / 微信扫码分享 / 职位描述 …）；正文里万一再出现同样的词
    不动。纯函数，便于单测（见 tests/test_finding_jobs_text.py）。
    """
    lines = (text or "").split("\n")
    i = 0
    while i < len(lines) and lines[i].strip() in _JD_NOISE_LINES:
        i += 1
    return "\n".join(lines[i:]).strip()


def _parse_job_card_text(text: str, *, fallback_title: str = "") -> JobPosting:
    """从岗位卡片可见文本中尽力提取结构化字段。

    BOSS 卡片 DOM 会变，字段缺失时宁可返回空字符串，也不影响后续 JD 提取。
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    title = fallback_title or (lines[0] if lines else "")
    salary = _first_line_matching(lines, ("元/天", "K", "k", "薪"))
    location = _first_line_matching(lines, ("·", "广州", "深圳", "北京", "上海", "杭州", "成都"))
    education = _first_line_matching(lines, ("博士", "硕士", "本科", "大专", "学历不限"))
    company = _first_company_line(lines)
    boss_line = _first_line_matching(lines, ("活跃", "刚刚在线", "在线"))
    boss_name, boss_active_status = _split_boss_line(boss_line)
    boss_active_status = boss_active_status or extract_boss_active_status(text)
    known = {title, salary, location, education, company, boss_line}
    tags = [line for line in lines[1:] if line not in known]
    return JobPosting(
        title=title,
        description="",
        company=company,
        location=location,
        salary=salary,
        tags=tags,
        boss_name=boss_name,
        boss_active_status=boss_active_status,
        education=education,
    )


def _first_line_matching(lines: list[str], needles: tuple[str, ...]) -> str:
    return next((line for line in lines if any(needle in line for needle in needles)), "")


def _first_company_line(lines: list[str]) -> str:
    for line in lines:
        if any(word in line for word in ("公司", "科技", "网络", "信息", "智能", "软件")):
            return line
    return ""


def _split_boss_line(line: str) -> tuple[str, str]:
    if not line:
        return "", ""
    parts = line.split(maxsplit=1)
    if len(parts) == 1:
        return "", parts[0]
    return parts[0], parts[1]


def job_key(job: JobPosting) -> str:
    """生成岗位去重 key；详情 URL 优先，其次用标题/公司/地点/BOSS。"""
    if job.detail_url:
        return job.detail_url
    parts = [job.title, job.company, job.location, job.boss_name]
    if any(part.strip() for part in parts):
        return "|".join(parts)
    return (job.description or "").strip()[:120]


async def get_job_description_by_index(index: int) -> str | None:
    """点开第 N 个岗位卡（1-indexed），返回右侧 JD 详情面板的文本；失败返回 None。"""
    log.info("[get_job_description_by_index] index=%d", index)
    job = await get_job_by_index(index)
    return job.description if job else None


async def get_job_by_index(index: int) -> JobPosting | None:
    """点开第 N 个岗位卡（1-indexed），返回岗位标题和右侧 JD；失败返回 None。"""
    log.info("[get_job_by_index] index=%d", index)
    click_result = await _js_click_job_card_and_get_title(index)
    log.info("  点击 .job-card-box[%d]: %s", index, click_result)
    if not click_result.get("ok"):
        return None

    jd = await _js_wait_text(".job-detail-body", min_len=50, timeout_s=10)
    if jd is None:
        log.info("  10s 内 .job-detail-body 没出现或文本太短")
        return None
    jd = _strip_jd_noise(jd)
    title = (click_result.get("title") or "").strip()
    card = _parse_job_card_text(click_result.get("cardText") or "", fallback_title=title)
    log.info("  标题 %r，JD 长度 %d 字符", title, len(jd))
    return JobPosting(
        title=card.title,
        description=jd,
        company=card.company,
        location=card.location,
        salary=card.salary,
        tags=card.tags or [],
        boss_name=card.boss_name,
        boss_active_status=card.boss_active_status,
        education=card.education,
        detail_url=card.detail_url,
    )


async def get_loaded_job_count() -> int:
    """返回当前已加载的岗位卡数量。"""
    result = await _safe_evaluate(
        """
        JSON.stringify((() => {
          return {count: document.querySelectorAll('.job-card-box').length};
        })())
        """,
        timeout=5,
    )
    return int(result.get("count") or 0)


async def get_selected_job_index() -> int:
    """返回当前选中的岗位卡索引（1-indexed），无法识别时回退到 1。"""
    result = await _safe_evaluate(
        r"""
        JSON.stringify((() => {
          const cards = Array.from(document.querySelectorAll('.job-card-box'));
          if (!cards.length) return {index: 1, detected: false, reason: 'no_cards'};

          const normalize = (value) => (value || '').replace(/\s+/g, ' ').trim();
          const hasSelectedMarker = (element) => {
            if (!element) return false;
            if (element.getAttribute && (
              element.getAttribute('aria-selected') === 'true'
              || element.getAttribute('aria-current') === 'true'
            )) return true;
            const classes = normalize(
              typeof element.className === 'string' ? element.className : ''
            );
            return /(^|\s)(active|selected|current)(\s|$)/i.test(classes);
          };

          let selected = cards.findIndex((card) => {
            const parent = card.parentElement;
            const grandparent = parent && parent.parentElement;
            return [card, parent, grandparent].some(hasSelectedMarker);
          });
          if (selected >= 0) {
            return {index: selected + 1, detected: true, reason: 'active_marker'};
          }

          const detailTitleElement = document.querySelector(
            '.job-detail-box .job-name, .job-detail-info .job-name, '
            + '.job-detail-header .job-name, .job-detail-box [class*="job-name"], '
            + '.job-detail-box [class*="job-title"]'
          );
          const detailTitle = normalize(detailTitleElement && detailTitleElement.innerText);
          if (detailTitle) {
            selected = cards.findIndex((card) => {
              const titleElement = card.querySelector(
                '.job-name, .job-title, [class*="job-name"], [class*="job-title"]'
              );
              const title = normalize(
                (titleElement && titleElement.innerText)
                || (card.innerText || '').split('\n')[0]
              );
              return title === detailTitle;
            });
          }
          return selected >= 0
            ? {index: selected + 1, detected: true, reason: 'detail_title'}
            : {index: 1, detected: false, reason: 'not_detected'};
        })())
        """,
        timeout=5,
    )
    try:
        index = max(1, int(result.get("index") or 1))
    except (TypeError, ValueError):
        index = 1
    if result.get("detected"):
        log.info("检测到当前选中的岗位卡：第 %d 条", index)
    else:
        log.info("未识别到当前选中的岗位卡，从第 1 条开始")
    return index


async def scroll_to_load_more_jobs(timeout: float = 8.0) -> bool:
    """滚动左侧岗位列表并等待新岗位出现。成功返回 True，否则 False。

    BOSS 岗位页通常不是整个 window 滚动，而是左侧岗位列表容器滚动；同时它会
    复用固定数量的岗位卡 DOM，所以不能只用卡片数量增加判断是否加载成功。
    """
    before = await get_loaded_job_count()
    scroll_result = await _safe_evaluate(
        """
        JSON.stringify((() => {
          const firstCardText = () => {
            const card = document.querySelector('.job-card-box');
            return card ? (card.innerText || '').trim().slice(0, 120) : '';
          };
          const cards = Array.from(document.querySelectorAll('.job-card-box'));
          const candidates = [
            document.querySelector('.job-list-box'),
            document.querySelector('.job-list'),
            document.querySelector('.job-list-container'),
            document.querySelector('[class*="job-list"]'),
            cards[0] ? cards[0].closest('div') : null,
          ].filter(Boolean);
          const scrollable = candidates.find((el) => el.scrollHeight > el.clientHeight + 20);
          const target = scrollable || document.scrollingElement || document.documentElement || document.body;
          const beforeTop = target.scrollTop || window.scrollY || 0;
          const beforeFirst = firstCardText();
          target.scrollTop = beforeTop + Math.max(600, Math.floor((target.clientHeight || window.innerHeight || 600) * 0.85));
          if (target === document.scrollingElement || target === document.documentElement || target === document.body) {
            window.scrollBy(0, Math.max(600, Math.floor(window.innerHeight * 0.85)));
          }
          const afterTop = target.scrollTop || window.scrollY || 0;
          const afterFirst = firstCardText();
          return {
            ok: true,
            target: scrollable ? 'left-list' : 'window',
            beforeTop,
            afterTop,
            beforeFirst,
            afterFirst,
          };
        })())
        """,
        timeout=5,
    )
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        await asyncio.sleep(0.5)
        after = await get_loaded_job_count()
        if after > before:
            log.info(
                "滚动加载更多岗位：%d -> %d（target=%s）",
                before,
                after,
                scroll_result.get("target", ""),
            )
            return True
        if (
            scroll_result.get("afterTop") != scroll_result.get("beforeTop")
            or scroll_result.get("afterFirst") != scroll_result.get("beforeFirst")
        ):
            log.info(
                "岗位列表已滚动（target=%s，count=%d，DOM 数量未变，按虚拟列表继续）",
                scroll_result.get("target", ""),
                before,
            )
            return True
    log.info("滚动后岗位数量和可见内容均未变化：%d", before)
    return False


async def click_next_page_if_present(timeout: float = 3.0) -> bool:
    """列表滚动没有新岗位时，尝试点击分页里的“下一页”。"""
    next_xpaths = (
        "//*[normalize-space(text())='下一页']",
        "//*[contains(normalize-space(text()), '下一页')]",
        "//*[@aria-label='下一页' or @aria-label='Next']",
        "//*[contains(@class, 'next') and not(contains(@class, 'disabled'))]",
    )
    for xpath in next_xpaths:
        if await click_by_xpath(xpath, timeout=timeout):
            log.info("已点击岗位列表下一页")
            await asyncio.sleep(2)
            return True
    return False


async def get_text_by_css(selector: str, timeout: float = 5) -> str | None:
    """通用：返回 CSS 选择器命中元素的 text，找不到返回 None。"""
    try:
        el = await _tab.select(selector, timeout=timeout)
    except Exception:
        return None
    return el.text if el else None


async def click_by_xpath(xpath: str, timeout: float = 10) -> bool:
    """通过 xpath 找到元素并点击。成功返回 True。"""
    els = await _xpath_safe(xpath, timeout=timeout)
    if not els:
        return False
    await els[0].click()
    return True


async def click_stay_on_page_if_present(timeout: float = 3) -> bool:
    """BOSS 弹出跳转确认时，点击“留在此页”。

    点击“立即沟通”后有时会出现引导去 App / 新页跳转确认。这个弹窗不处理会导致
    后续找不到聊天输入框。找不到按钮时返回 False，表示没有弹窗，不算错误。
    """
    stay_xpaths = (
        "//*[normalize-space(text())='留在此页']",
        "//*[contains(normalize-space(text()), '留在此页')]",
    )
    for xpath in stay_xpaths:
        if await click_by_xpath(xpath, timeout=timeout):
            log.info("已点击“留在此页”")
            await asyncio.sleep(1)
            return True
    return False


async def dismiss_greeting_dialog(timeout: float = 5) -> bool:
    """关闭“立即沟通”后出现的默认招呼语确认框。

    BOSS 2026-08 改版后，点击“立即沟通”会先发送默认招呼语，再弹出
    “已向BOSS发送消息”确认框，需要点击“继续沟通”才能进入聊天页。
    旧版没有该弹窗时静默返回 False。
    """
    try:
        button = await _tab.find("继续沟通", best_match=True, timeout=timeout)
    except Exception:
        button = None
    if button:
        await button.click()
        log.info("已关闭默认招呼语弹窗（点击‘继续沟通’）")
        await asyncio.sleep(1)
        return True
    log.debug("未检测到默认招呼语弹窗，跳过")
    return False


async def wait_for_css(selector: str, timeout: float = 50) -> bool:
    """等 CSS 选择器命中。成功返回 True，超时返回 False。"""
    try:
        el = await _tab.select(selector, timeout=timeout)
    except Exception:
        return False
    return el is not None


async def send_chat_message(text: str) -> None:
    """把 text 打进 ``#chat-input``，优先点击发送按钮。"""
    chat = await _tab.select("#chat-input", timeout=10)
    if not chat:
        raise CodedError(
            "E-SEND-003",
            "发送消息失败：未找到聊天输入框（#chat-input），无法输入固定招呼语",
        )
    await chat.send_keys(text)
    await asyncio.sleep(3)
    # BOSS 2026-08 改版后回车不再稳定触发发送，优先点击页面发送按钮。
    try:
        send_button = await _tab.find("发送", best_match=True, timeout=5)
    except Exception:
        send_button = None
    if send_button:
        await send_button.click()
        log.info("已点击‘发送’按钮")
    else:
        log.warning("未找到‘发送’按钮，回退使用回车发送")
        await chat.send_keys("\n")
    await asyncio.sleep(1)


_CHAT_IMAGE_INPUT_SELECTOR = '.btn-sendimg input[type="file"]'
_SELF_CHAT_IMAGE_COUNT_JS = """
JSON.stringify((() => {
  const nodes = document.querySelectorAll(
    '.message-item.item-myself .message-image-content img.message-image'
  );
  return {count: nodes.length, total: document.querySelectorAll('.message-item').length};
})())
"""


async def _read_self_chat_image_state(
    timeout: float = 5.0,
) -> tuple[int | None, int | None]:
    result = await _safe_evaluate(_SELF_CHAT_IMAGE_COUNT_JS, timeout=timeout)
    if not isinstance(result, dict):
        return None, None
    if "count" not in result:
        # _safe_evaluate 在 evaluate 超时/异常时返回空 dict；不能把这种情况
        # 当成“0 张图片”，否则轮询会误判为超时。
        return None, None
    if result.get("count") is None:
        return None, None
    try:
        count = int(result["count"])
    except (TypeError, ValueError):
        return None, None
    try:
        total = int(result["total"]) if result.get("total") is not None else None
    except (TypeError, ValueError):
        total = None
    return count, total


async def send_chat_image(image_path: str, timeout: float = 30.0) -> None:
    """把预选图片发到当前 BOSS 聊天窗口。

    BOSS 的图片入口在 ``.btn-sendimg`` 按钮内，是一个隐藏的 ``input[type=file]``；
    选中文件后页面会自行上传并发送，没有额外的“发送图片”按钮。这里通过
    CDP ``DOM.setFileInputFiles``（nodriver 的 ``Element.send_file``）写入文件，
    然后以聊天区出现新的己方图片消息作为成功判据。
    """
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"发送图片不存在：{image_path}")
    if _tab is None:
        raise CodedError("E-BRW-004", "浏览器页面尚未打开，无法发送图片")

    baseline, total_messages = await _read_self_chat_image_state()
    if baseline is None:
        raise CodedError(
            "E-IMG-003",
            "无法读取当前聊天窗口的己方图片消息数，已中止发送图片（页面可能未加载完成）"
        )
    if baseline == 0 and total_messages:
        log.warning(
            "当前会话已有 %d 条消息但未发现己方图片消息；若历史中本应有图片，"
            "请检查 BOSS 聊天 DOM 是否改版",
            total_messages,
        )
    find_error: Exception | None = None
    try:
        upload_input = await _tab.select(_CHAT_IMAGE_INPUT_SELECTOR, timeout=10)
    except Exception as e:  # noqa: BLE001 - 转成可读的发送错误
        log.warning("查找聊天图片上传入口失败：%s", e)
        find_error = e
        upload_input = None
    if upload_input is None:
        if find_error is not None:
            raise CodedError(
                "E-IMG-001",
                f"查找 BOSS 聊天图片上传入口失败：{find_error}"
            ) from find_error
        raise CodedError(
            "E-IMG-001",
            f"未找到 BOSS 聊天图片上传入口（{_CHAT_IMAGE_INPUT_SELECTOR}）"
        )

    try:
        await upload_input.send_file(str(path.resolve()))
    except Exception as e:  # noqa: BLE001
        raise CodedError("E-IMG-002", f"触发图片上传失败：{type(e).__name__}: {e}") from e

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    last_state: str | None = None
    while loop.time() < deadline:
        await asyncio.sleep(0.5)
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        current, current_total = await _read_self_chat_image_state(
            timeout=min(5.0, remaining)
        )
        if current is None:
            # 读取失败/超时不等于 0 张图；在完整 timeout 内继续重试，避免把
            # 页面短暂卡顿误判成 DOM 改版。
            last_state = "unreadable"
            continue
        if current_total == 0:
            # 页面可能尚未渲染出聊天消息项，同样重试到 deadline。
            last_state = "empty_chat"
            continue
        last_state = "readable"
        if current > baseline:
            log.info(
                "已发送图片：%s（聊天区图片消息 %d -> %d）",
                path.name,
                baseline,
                current,
            )
            await asyncio.sleep(1)
            return
    if last_state == "unreadable":
        raise CodedError(
            "E-IMG-003",
            "无法读取聊天消息状态（页面未响应或 BOSS 聊天 DOM 可能已改版），"
            "无法确认图片是否已发送"
        )
    if last_state == "empty_chat":
        raise CodedError(
            "E-IMG-003",
            "未检测到聊天消息列表（.message-item）：页面可能未加载完成，"
            "或 BOSS 聊天 DOM 已改版，无法确认图片是否已发送"
        )
    raise CodedError(
        "E-IMG-004",
        f"发送图片超时（{timeout:g} 秒内未在聊天区看到新的图片消息）：{path.name}。"
        "请检查 BOSS 是否提示图片上限、格式受限或上传失败。"
    )


async def click_send_resume(timeout: float = 5) -> bool:
    """发送招呼语后尝试点击“发简历”。

    按钮不存在时静默返回 False，不影响已经完成的招呼语发送。
    """
    try:
        button = await _tab.find("发简历", best_match=True, timeout=timeout)
    except Exception:
        button = None
    if button:
        await button.click()
        log.info("已点击‘发简历’")
        await asyncio.sleep(2)
        return True
    log.debug("未找到‘发简历’按钮，跳过")
    return False


async def navigate_back() -> None:
    """``history.back()`` —— 浏览器返回上一页。"""
    await _tab.evaluate("history.back()")
    await asyncio.sleep(3)


async def return_to_job_list(timeout: float = 12.0, max_attempts: int = 2) -> bool:
    """尽量回到岗位列表页，并确认列表真的回来了。

    发送招呼语后 BOSS 可能停留在聊天页或详情页，单次 ``history.back()`` 不一定
    足够。这里会最多尝试 ``max_attempts`` 次，每次后都确认列表卡片是否出现。
    """
    for attempt in range(1, max_attempts + 1):
        await navigate_back()
        if await wait_for_css(".job-card-box", timeout=timeout):
            return True
        log.warning("返回岗位列表第 %d 次失败，继续重试", attempt)
    return False


# Variables（保持向后兼容）
RECOMMEND_URL = "https://www.zhipin.com/web/geek/job-recommend?ka=header-job-recommend"
url = RECOMMEND_URL
browser_type = "chrome"
