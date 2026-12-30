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
    expect(isTauriIpcUrl("http://ipc.localhost")).toBe(true);
    expect(isTauriIpcUrl("http://ipc.localhost:1420?x=1")).toBe(true);
    expect(isTauriIpcUrl(new URL("http://ipc.localhost/x"))).toBe(true);
    expect(isTauriIpcUrl(new Request("http://ipc.localhost/x"))).toBe(true);
  });

  it("does not match app assets or lookalike hosts", () => {
    expect(isTauriIpcUrl("http://localhost:1420/src/main.tsx")).toBe(false);
    expect(isTauriIpcUrl("http://ipc.localhost.evil.test/x")).toBe(false);
    expect(isTauriIpcUrl("https://example.test/ipc.localhost")).toBe(false);
    expect(isTauriIpcUrl({} as unknown as RequestInfo)).toBe(false);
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
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("still broken"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0, 0] });

    await expect(target.fetch("ipc://localhost/plugin%3Apytauri%7Cpyfunc")).rejects.toThrow(
      "still broken",
    );

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(String(warnSpy.mock.calls[0][0])).toContain("3 attempt(s)");
    warnSpy.mockRestore();
    uninstall();
  });

  it("clones Request inputs so a retry still has a readable body", async () => {
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      bodies.push(await (input as Request).text());
      if (bodies.length === 1) throw new TypeError("Failed to fetch");
      return new Response("ok");
    });
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });
    const request = new Request("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc", {
      method: "POST",
      body: "payload",
    });

    await expect(target.fetch(request)).resolves.toBeInstanceOf(Response);

    expect(bodies).toEqual(["payload", "payload"]);
    uninstall();
  });

  it("does not retry aborted IPC requests", async () => {
    const abortError = Object.assign(new Error("aborted"), { name: "AbortError" });
    const fetchMock = vi.fn().mockRejectedValue(abortError);
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });

    await expect(target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc")).rejects.toBe(
      abortError,
    );

    expect(fetchMock).toHaveBeenCalledTimes(1);
    uninstall();
  });

  it("replaces an existing wrapper instead of stacking retries", async () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const target = targetWith(fetchMock);
    installIpcFetchRetry({ target, delaysMs: [0] });
    const secondUninstall = installIpcFetchRetry({ target, delaysMs: [0] });

    await expect(target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc")).rejects.toThrow(
      "Failed to fetch",
    );

    // 只有一层重试：初试 + 1 次重试；叠两层会变成 4 次请求。
    expect(fetchMock).toHaveBeenCalledTimes(2);
    secondUninstall();
    expect(target.fetch).toBe(fetchMock);
    warnSpy.mockRestore();
  });

  it("can be installed again after being uninstalled", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(new Response("ok"));
    const target = targetWith(fetchMock);
    installIpcFetchRetry({ target, delaysMs: [0] })();

    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });
    await expect(target.fetch("http://ipc.localhost/x")).resolves.toBeInstanceOf(Response);

    expect(fetchMock).toHaveBeenCalledTimes(2);
    uninstall();
    expect(target.fetch).toBe(fetchMock);
  });

  it("does not retry when init.body is a one-shot ReadableStream", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("x"));
        controller.close();
      },
    });

    await expect(
      target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc", { method: "POST", body }),
    ).rejects.toThrow("Failed to fetch");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    uninstall();
  });

  it("does not clone or retry a Request whose body was already consumed", async () => {
    const request = new Request("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc", {
      method: "POST",
      body: "payload",
    });
    await request.text();
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [0] });

    await expect(target.fetch(request)).rejects.toThrow("Failed to fetch");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe(request);
    uninstall();
  });

  it("stops waiting for a retry when the request is aborted", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [200] });
    const controller = new AbortController();

    const pending = target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc", {
      signal: controller.signal,
    });
    setTimeout(() => controller.abort(), 10);

    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    uninstall();
  });

  it("stops waiting for a retry when aborted with a custom reason", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const target = targetWith(fetchMock);
    const uninstall = installIpcFetchRetry({ target, delaysMs: [200] });
    const controller = new AbortController();

    const pending = target.fetch("http://ipc.localhost/plugin%3Apytauri%7Cpyfunc", {
      signal: controller.signal,
    });
    setTimeout(() => controller.abort("cancelled"), 10);

    await expect(pending).rejects.toBe("cancelled");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    uninstall();
  });

  it("is a no-op when fetch is unavailable", () => {
    const target = { fetch: undefined as unknown as typeof fetch };
    const uninstall = installIpcFetchRetry({ target });

    expect(target.fetch).toBeUndefined();
    expect(() => uninstall()).not.toThrow();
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
