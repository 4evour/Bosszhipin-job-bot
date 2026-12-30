import { describe, expect, it, vi } from "vitest";
import { installIpcFetchRetry, isTauriIpcUrl } from "./ipcTransport";

function targetWith(fetchMock: ReturnType<typeof vi.fn>) {
  return { fetch: fetchMock as unknown as typeof fetch };
}

describe("isTauriIpcUrl", () => {
  it("recognizes Tauri IPC URLs on every platform", () => {
    expect(isTauriIpcUrl("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc")).toBe(true);
    expect(isTauriIpcUrl("https://ipc.localhost/plugin%3Apytauri%7Cpyfunc")).toBe(true);
    expect(isTauriIpcUrl("ipc://localhost/plugin%3Apytauri%7Cpyfunc")).toBe(true);
    expect(isTauriIpcUrl(new URL("http://ipc.localhost/x"))).toBe(true);
    expect(isTauriIpcUrl(new Request("http://ipc.localhost/x"))).toBe(true);
  });

  it("does not match app assets or lookalike hosts", () => {
    expect(isTauriIpcUrl("http://localhost:1420/src/main.tsx")).toBe(false);
    expect(isTauriIpcUrl("http://ipc.localhost.evil.test/x")).toBe(false);
    expect(isTauriIpcUrl("https://example.test/ipc.localhost")).toBe(false);
  });
});

describe("installIpcFetchRetry", () => {
  it("retries an IPC fetch that fails transiently", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(new Response("ok"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });

    const response = await target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc", {
      method: "POST",
    });

    expect(response).toBeInstanceOf(Response);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    uninstall();
    expect(target.fetch).toBe(fetchMock);
  });

  it("does not retry non-IPC requests", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("network down"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0, 0, 0] });

    await expect(target.fetch("https://example.test/api")).rejects.toThrow("network down");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    uninstall();
  });

  it("gives up after the configured retries and rethrows the last error", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("still broken"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0, 0] });

    await expect(target.fetch("ipc://localhost/plugin%3Apytauri%7Cpyfunc")).rejects.toThrow(
      "still broken",
    );

    expect(fetchMock).toHaveBeenCalledTimes(3);
    uninstall();
  });

  it("passes a successful IPC request straight through", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("ok"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });

    await target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    uninstall();
  });
});
