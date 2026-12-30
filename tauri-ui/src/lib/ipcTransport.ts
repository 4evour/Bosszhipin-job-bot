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

const TAURI_IPC_URL_RE = /^(?:https?:\/\/ipc\.localhost|ipc:\/\/localhost)(?::\d+)?(?:\/|[?#]|$)/i;

export function isTauriIpcUrl(input: RequestInfo | URL): boolean {
  let url = "";
  if (typeof input === "string") {
    url = input;
  } else if (input instanceof URL) {
    url = input.href;
  } else if (input && typeof input === "object" && "url" in input) {
    url = String(input.url ?? "");
  }
  return TAURI_IPC_URL_RE.test(url);
}

type FetchLike = typeof fetch;
type RetryMarkedFetch = FetchLike & { __tauriIpcFetchRetryUninstall?: () => void };
export type FetchTarget = { fetch: FetchLike };

function isAbortError(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    (error as { name?: unknown }).name === "AbortError"
  );
}

function abortReason(signal: AbortSignal): unknown {
  if (signal.reason !== undefined) return signal.reason;
  const error = new Error("The operation was aborted.");
  error.name = "AbortError";
  return error;
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  if (!signal) return new Promise((resolve) => setTimeout(resolve, ms));
  if (signal.aborted) return Promise.reject(abortReason(signal));
  return new Promise((resolve, reject) => {
    const onAbort = () => {
      clearTimeout(timer);
      reject(abortReason(signal));
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

function hasReplayableBody(input: RequestInfo | URL, init?: RequestInit): boolean {
  // Request 每次尝试前会 clone()，body 可重放；init.body 只有在明确是
  // 单次消费的 ReadableStream 时才判定不可重放（无 ReadableStream 的环境视为可重放）。
  if (typeof Request !== "undefined" && input instanceof Request) return !input.bodyUsed;
  return typeof ReadableStream === "undefined" || !(init?.body instanceof ReadableStream);
}

/** 给全局 fetch 包一层 IPC 瞬时失败重试；返回卸载函数（主要给测试用）。 */
export function installIpcFetchRetry(
  options: { target?: FetchTarget; delaysMs?: readonly number[] } = {},
): () => void {
  const target = options.target ?? (globalThis as unknown as FetchTarget);
  if (typeof target.fetch !== "function") return () => {};
  const currentFetch = target.fetch as RetryMarkedFetch;
  // 入口可能被 Vite HMR 重新执行；先卸掉旧包装再装新的，避免重试层层叠加。
  currentFetch.__tauriIpcFetchRetryUninstall?.();

  const delays = options.delaysMs ?? IPC_RETRY_DELAYS_MS;
  const originalFetch = target.fetch;
  const boundOriginal = originalFetch.bind(target);

  const wrapped = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const canRetry = isTauriIpcUrl(input) && hasReplayableBody(input, init);
    // 只有 Request 会消费 body；每次尝试都要拿新 clone，否则重试必报
    // "Body has already been consumed"。
    const makeAttemptInput = () =>
      typeof Request !== "undefined" && input instanceof Request ? input.clone() : input;
    let attempt = 0;
    for (;;) {
      const attemptInput = canRetry ? makeAttemptInput() : input;
      try {
        // 只对 fetch 层的 reject 重试；HTTP 响应（含 5xx）交给 Tauri 的 IPC 协议层处理。
        return await boundOriginal(attemptInput, init);
      } catch (error) {
        if (!canRetry || isAbortError(error)) throw error;
        if (attempt >= delays.length) {
          console.warn(
            `[ipc] fetch failed after ${delays.length + 1} attempt(s); Tauri will fall back to postMessage`,
            error,
          );
          throw error;
        }
        await sleep(delays[attempt], init?.signal ?? undefined);
        attempt += 1;
      }
    }
  }) as RetryMarkedFetch;

  const uninstall = () => {
    if (target.fetch === wrapped) target.fetch = originalFetch;
    delete wrapped.__tauriIpcFetchRetryUninstall;
  };
  wrapped.__tauriIpcFetchRetryUninstall = uninstall;
  target.fetch = wrapped;
  return uninstall;
}
