/** 保护 Tauri 自定义协议 IPC 的 fetch。
 *
 * Tauri 的 IPC 先 fetch 自定义协议（Windows: http://ipc.localhost，
 * macOS/Linux: ipc://localhost）。任意一次 fetch 失败都会把当前页面永久切到
 * postMessage 回退：回退会丢失 `pyfunc` 请求头，还会把二进制 body 变成 JSON
 * 数组，导致 PyTauri 命令报 "There is no pyfunc header" 或拒绝 raw body。
 *
 * 启动阶段偶发的 fetch 失败（WebView 访问控制、启动时序抖动等）确实出现过。
 * 这种瞬时抖动不应该让整个页面永久失去 IPC，所以对 IPC URL 做几次短重试；
 * 非 IPC 请求保持原样，失败也照常抛出。
 */

export const IPC_RETRY_DELAYS_MS = [100, 250, 500, 1000] as const;

const TAURI_IPC_URL_RE = /^(?:https?:\/\/ipc\.localhost(?::\d+)?\/|ipc:\/\/localhost(?::\d+)?\/)/i;

export function isTauriIpcUrl(input: RequestInfo | URL): boolean {
  let url: string;
  if (typeof input === "string") {
    url = input;
  } else if (input instanceof URL) {
    url = input.href;
  } else {
    url = input.url;
  }
  return TAURI_IPC_URL_RE.test(url);
}

type FetchLike = typeof fetch;
type RetryMarkedFetch = FetchLike & { __tauriIpcFetchRetryInstalled?: boolean };
export type FetchTarget = { fetch: FetchLike };

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    (error as { name?: unknown }).name === "AbortError"
  );
}

/** 给全局 fetch 包一层 IPC 瞬时失败重试；返回卸载函数（主要给测试用）。 */
export function installIpcFetchRetry(
  options: { target?: FetchTarget; delaysMs?: readonly number[] } = {},
): () => void {
  const target = options.target ?? (globalThis as unknown as FetchTarget);
  const currentFetch = target.fetch as RetryMarkedFetch;
  // 入口可能被 Vite HMR 重新执行；已装过就直接复用，避免重试层层层叠加。
  if (currentFetch.__tauriIpcFetchRetryInstalled) {
    return () => {};
  }

  const delays = options.delaysMs ?? IPC_RETRY_DELAYS_MS;
  const originalFetch = target.fetch;
  const boundOriginal = originalFetch.bind(target);

  const wrapped = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const isIpc = isTauriIpcUrl(input);
    // 只有 Request 会消费 body；每次尝试都要拿新 clone，否则重试必报
    // "Body has already been consumed"。
    const makeAttemptInput = () =>
      typeof Request !== "undefined" && input instanceof Request ? input.clone() : input;
    let attempt = 0;
    for (;;) {
      const attemptInput = makeAttemptInput();
      try {
        return await boundOriginal(attemptInput, init);
      } catch (error) {
        if (!isIpc || isAbortError(error) || attempt >= delays.length) throw error;
        await sleep(delays[attempt]);
        attempt += 1;
      }
    }
  }) as RetryMarkedFetch;
  wrapped.__tauriIpcFetchRetryInstalled = true;

  target.fetch = wrapped;
  return () => {
    if (target.fetch === wrapped) target.fetch = originalFetch;
  };
}
