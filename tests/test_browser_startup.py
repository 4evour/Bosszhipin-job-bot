from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from nodriver import Config

from boss_zhipin.website_oper import finding_jobs


class _FakeProcess:
    def __init__(self, pid: int = 1234, returncode: int | None = None) -> None:
        self.pid = pid
        self.returncode = returncode
        self.terminated = False

    def terminate(self) -> None:
        self.terminated = True
        if self.returncode is None:
            self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9

    async def wait(self) -> int | None:
        return self.returncode


def _config(tmp_path) -> Config:
    executable = tmp_path / "browser"
    executable.write_text("", encoding="utf-8")
    return Config(
        user_data_dir=str(tmp_path / "profile"),
        browser_executable_path=str(executable),
        headless=False,
    )


def test_wait_for_cdp_ready_keeps_waiting_for_slow_browser(monkeypatch):
    """冷启动超过 nodriver 自带的 ~3 秒窗口时，不能第一轮检查就放弃。"""
    monkeypatch.setattr(finding_jobs, "_CDP_POLL_INTERVAL", 0.001)
    checks: list[tuple[str, int]] = []

    async def fake_ready(host: str, port: int) -> bool:
        checks.append((host, port))
        return len(checks) == 3

    monkeypatch.setattr(finding_jobs, "_cdp_ready", fake_ready)

    ready = asyncio.run(
        finding_jobs._wait_for_cdp_ready("127.0.0.1", 9222, _FakeProcess(), timeout=1.0)
    )

    assert ready is True
    assert checks == [("127.0.0.1", 9222)] * 3


def test_read_cdp_version_requires_websocket_endpoint(monkeypatch):
    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    payload = {"Browser": "Chrome/149", "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/x"}
    monkeypatch.setattr(
        finding_jobs.urllib.request, "urlopen", lambda *args, **kwargs: FakeResponse(payload)
    )
    assert finding_jobs._read_cdp_version("127.0.0.1", 9222) == payload

    monkeypatch.setattr(
        finding_jobs.urllib.request,
        "urlopen",
        lambda *args, **kwargs: FakeResponse({"Browser": "Chrome/149"}),
    )
    assert finding_jobs._read_cdp_version("127.0.0.1", 9222) is None


def test_wait_for_cdp_ready_stops_when_browser_exits(monkeypatch):
    calls = 0

    async def fake_ready(host: str, port: int) -> bool:
        nonlocal calls
        calls += 1
        return False

    monkeypatch.setattr(finding_jobs, "_cdp_ready", fake_ready)

    ready = asyncio.run(
        finding_jobs._wait_for_cdp_ready(
            "127.0.0.1", 9222, _FakeProcess(returncode=1), timeout=5.0
        )
    )

    assert ready is False
    assert calls == 0


def test_start_browser_waits_then_attaches_process(monkeypatch, tmp_path):
    config = _config(tmp_path)
    process = _FakeProcess(pid=4242)
    created: dict = {}
    reaped: list[str] = []

    async def fake_create(*args, **kwargs):
        created["args"] = args
        created["kwargs"] = kwargs
        return process

    async def fake_ready(host, port, proc, timeout):
        assert host == "127.0.0.1"
        assert port == config.port
        assert proc is process
        assert timeout == 1.25
        return True

    async def fake_start(*, config):
        return SimpleNamespace()

    monkeypatch.setattr(finding_jobs.asyncio, "create_subprocess_exec", fake_create)
    monkeypatch.setattr(finding_jobs, "_wait_for_cdp_ready", fake_ready)
    monkeypatch.setattr(
        finding_jobs, "_reap_profile_chrome", lambda profile: reaped.append(profile)
    )
    monkeypatch.setattr(finding_jobs.uc, "start", fake_start)

    browser = asyncio.run(
        finding_jobs._start_browser_with_retry(
            config, attempts=2, startup_timeout=1.25, retry_delay=0
        )
    )

    assert browser._process is process
    assert browser._process_pid == 4242
    assert created["args"][0] == str(config.browser_executable_path)
    assert f"--remote-debugging-port={config.port}" in created["args"]
    assert created["kwargs"]["stderr"] is not None
    assert config.host == "127.0.0.1"
    assert config.port != 0
    assert reaped == []


def test_start_browser_retries_after_early_exit(monkeypatch, tmp_path):
    config = _config(tmp_path)
    first = _FakeProcess(pid=11, returncode=1)
    second = _FakeProcess(pid=22)
    created = iter([first, second])
    waits = iter([False, True])
    ports = iter([1111, 2222])
    created_ports: list[str] = []
    reaped: list[str] = []

    async def fake_create(*args, **kwargs):
        created_ports.append(next(arg for arg in args if arg.startswith("--remote-debugging-port=")))
        return next(created)

    async def fake_ready(*args):
        return next(waits)

    async def fake_start(*, config):
        return SimpleNamespace()

    monkeypatch.setattr(finding_jobs.asyncio, "create_subprocess_exec", fake_create)
    monkeypatch.setattr(finding_jobs, "_wait_for_cdp_ready", fake_ready)
    monkeypatch.setattr(finding_jobs.uc.util, "free_port", lambda: next(ports))
    monkeypatch.setattr(
        finding_jobs, "_reap_profile_chrome", lambda profile: reaped.append(profile)
    )
    monkeypatch.setattr(finding_jobs.uc, "start", fake_start)

    browser = asyncio.run(
        finding_jobs._start_browser_with_retry(
            config, attempts=2, startup_timeout=1.0, retry_delay=0
        )
    )

    assert browser._process is second
    assert browser._process_pid == 22
    assert created_ports == [
        "--remote-debugging-port=1111",
        "--remote-debugging-port=2222",
    ]
    assert reaped == [config.user_data_dir]


def test_start_browser_failure_includes_stderr_and_cleans_up(monkeypatch, tmp_path):
    config = _config(tmp_path)
    process = _FakeProcess(pid=77)
    reaped: list[str] = []

    async def fake_create(*args, stderr, **kwargs):
        stderr.write(b"FATAL: cannot create profile\n")
        stderr.flush()
        return process

    async def never_ready(*args):
        return False

    monkeypatch.setattr(finding_jobs.asyncio, "create_subprocess_exec", fake_create)
    monkeypatch.setattr(finding_jobs, "_wait_for_cdp_ready", never_ready)
    monkeypatch.setattr(
        finding_jobs, "_reap_profile_chrome", lambda profile: reaped.append(profile)
    )

    with pytest.raises(RuntimeError) as excinfo:
        asyncio.run(
            finding_jobs._start_browser_with_retry(
                config, attempts=1, startup_timeout=0.01, retry_delay=0
            )
        )

    message = str(excinfo.value)
    assert "FATAL: cannot create profile" in message
    assert str(config.browser_executable_path) in message
    assert "等待 0.01 秒后浏览器调试端口仍未就绪" in message
    assert "Failed to connect to browser" not in message
    assert process.terminated is True
    assert reaped == [config.user_data_dir]


def test_start_browser_rejects_missing_executable(tmp_path):
    config = Config(
        user_data_dir=str(tmp_path / "profile"),
        browser_executable_path=str(tmp_path / "missing-browser"),
        headless=False,
    )

    with pytest.raises(FileNotFoundError, match="浏览器可执行文件不存在"):
        asyncio.run(
            finding_jobs._start_browser_with_retry(
                config, attempts=1, startup_timeout=0.01, retry_delay=0
            )
        )
