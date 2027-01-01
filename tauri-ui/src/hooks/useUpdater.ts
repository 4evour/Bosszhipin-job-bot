/** 应用内更新的状态机：启动自动检查、手动检查、更新弹窗、下载/安装/重启。
 *
 * 只在 get_app_info 返回 standalone=true 时启用；否则整个更新入口保持隐藏。
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { ipc } from "../lib/ipc";
import {
  applyDownloadEvent,
  createDownloadProgress,
  errorMessage,
  isWindowsUserAgent,
  type DownloadProgress,
  type UpdateSummary,
} from "../lib/update";
import {
  checkForUpdate,
  relaunchApp,
  type UpdaterHandle,
} from "../lib/updaterRuntime";

export type UpdatePhase =
  | "idle"
  | "checking"
  | "up-to-date"
  | "available"
  | "downloading"
  | "installing"
  | "relaunching"
  | "check-error"
  | "install-error"
  | "relaunch-error";

type UpdaterState = {
  appInfo: { version: string; standalone: boolean } | null;
  phase: UpdatePhase;
  update: UpdateSummary | null;
  progress: DownloadProgress;
  error: string | null;
  dialogOpen: boolean;
};

export type UpdaterActions = {
  /** 手动检查；发现新版本时直接打开更新弹窗。 */
  checkNow: () => void;
  /** 页头按钮：已有更新则打开弹窗，否则检查更新。 */
  headerAction: () => void;
  openDialog: () => void;
  closeDialog: () => void;
  install: () => void;
  /** 安装失败后重试安装；重启失败后重试重启。 */
  retry: () => void;
  dismissCheckError: () => void;
};

export type UpdaterController = {
  ready: boolean;
  version: string;
  phase: UpdatePhase;
  update: UpdateSummary | null;
  progress: DownloadProgress;
  error: string | null;
  dialogOpen: boolean;
  checking: boolean;
  busy: boolean;
  hasUpdate: boolean;
  isWindows: boolean;
  actions: UpdaterActions;
};

const INITIAL_STATE: UpdaterState = {
  appInfo: null,
  phase: "idle",
  update: null,
  progress: createDownloadProgress(),
  error: null,
  dialogOpen: false,
};

function summarize(update: UpdaterHandle): UpdateSummary {
  return {
    currentVersion: update.currentVersion,
    version: update.version,
    date: update.date,
    body: update.body,
  };
}

function isBusyPhase(phase: UpdatePhase): boolean {
  return phase === "downloading" || phase === "installing" || phase === "relaunching";
}

export function useUpdater(): UpdaterController {
  const [state, setState] = useState<UpdaterState>(INITIAL_STATE);
  const stateRef = useRef<UpdaterState>(INITIAL_STATE);
  const mountedRef = useRef(false);
  const handleRef = useRef<UpdaterHandle | null>(null);
  const busyRef = useRef(false);
  const checkSeqRef = useRef(0);
  const installSeqRef = useRef(0);
  const autoCheckRef = useRef(false);
  const isWindowsRef = useRef(false);

  const commit = useCallback(
    (next: UpdaterState | ((prev: UpdaterState) => UpdaterState)) => {
      const value =
        typeof next === "function"
          ? (next as (prev: UpdaterState) => UpdaterState)(stateRef.current)
          : next;
      stateRef.current = value;
      if (mountedRef.current) setState(value);
    },
    [],
  );

  const runCheck = useCallback(
    async (manual: boolean) => {
      if (busyRef.current) return;
      const seq = (checkSeqRef.current += 1);
      commit((prev) => ({
        ...prev,
        phase: "checking",
        error: null,
      }));
      let found: UpdaterHandle | null = null;
      try {
        found = await checkForUpdate();
      } catch (err) {
        if (!mountedRef.current || seq !== checkSeqRef.current) return;
        if (!manual) {
          // 启动自动检查失败不打扰用户：静默回到 idle，手动点「检查更新」时才展示可重试错误。
          commit((prev) => ({ ...prev, phase: "idle", error: null }));
          return;
        }
        commit((prev) => ({
          ...prev,
          phase: "check-error",
          error: errorMessage(err),
          dialogOpen: false,
        }));
        return;
      }
      if (!mountedRef.current || seq !== checkSeqRef.current) {
        if (found) void found.close().catch(() => {});
        return;
      }
      const previous = handleRef.current;
      handleRef.current = found;
      if (previous && previous !== found) void previous.close().catch(() => {});
      if (found) {
        commit((prev) => ({
          ...prev,
          phase: "available",
          update: summarize(found),
          progress: createDownloadProgress(),
          error: null,
          dialogOpen: manual || prev.dialogOpen,
        }));
      } else {
        commit((prev) => ({
          ...prev,
          phase: "up-to-date",
          update: null,
          progress: createDownloadProgress(),
          error: null,
          dialogOpen: false,
        }));
      }
    },
    [commit],
  );

  useEffect(() => {
    mountedRef.current = true;
    isWindowsRef.current = isWindowsUserAgent(
      typeof navigator === "undefined" ? "" : navigator.userAgent,
    );
    let cancelled = false;
    ipc
      .getAppInfo()
      .then((info) => {
        if (cancelled || !mountedRef.current) return;
        if (!info || typeof info.version !== "string" || info.standalone !== true) {
          // 非 standalone（wheel/dev）静默隐藏更新入口。
          return;
        }
        commit((prev) => ({
          ...prev,
          appInfo: { version: info.version, standalone: true },
        }));
        if (!autoCheckRef.current) {
          autoCheckRef.current = true;
          void runCheck(false);
        }
      })
      .catch(() => {
        // 后端不支持 get_app_info（旧版本 / 非 Tauri 环境）时静默隐藏，不影响主流程。
      });
    return () => {
      cancelled = true;
      mountedRef.current = false;
      checkSeqRef.current += 1;
      installSeqRef.current += 1;
      const handle = handleRef.current;
      handleRef.current = null;
      if (handle && !busyRef.current) void handle.close().catch(() => {});
    };
  }, [commit, runCheck]);

  const checkNow = useCallback(() => {
    if (stateRef.current.phase === "checking" || busyRef.current) return;
    void runCheck(true);
  }, [runCheck]);

  const openDialog = useCallback(() => {
    if (!stateRef.current.update) return;
    commit((prev) => ({ ...prev, dialogOpen: true }));
  }, [commit]);

  const headerAction = useCallback(() => {
    const snapshot = stateRef.current;
    if (snapshot.phase === "checking" || busyRef.current) return;
    if (snapshot.update) {
      commit((prev) => ({ ...prev, dialogOpen: true }));
      return;
    }
    void runCheck(true);
  }, [commit, runCheck]);

  const closeDialog = useCallback(() => {
    if (busyRef.current || isBusyPhase(stateRef.current.phase)) return;
    commit((prev) => ({ ...prev, dialogOpen: false }));
  }, [commit]);

  const retryRelaunch = useCallback(async () => {
    if (busyRef.current) return;
    const seq = (installSeqRef.current += 1);
    busyRef.current = true;
    commit((prev) => ({ ...prev, phase: "relaunching", error: null }));
    try {
      await relaunchApp();
    } catch (err) {
      if (!mountedRef.current || seq !== installSeqRef.current) {
        busyRef.current = false;
        return;
      }
      busyRef.current = false;
      commit((prev) => ({
        ...prev,
        phase: "relaunch-error",
        error: errorMessage(err),
      }));
      return;
    }
    busyRef.current = false;
  }, [commit]);

  const startInstall = useCallback(async () => {
    if (busyRef.current) return;
    const handle = handleRef.current;
    if (!handle) {
      // 更新句柄意外丢失时重新检查；若仍有更新，弹窗会回到可安装状态。
      void runCheck(true);
      return;
    }
    const seq = (installSeqRef.current += 1);
    busyRef.current = true;
    commit((prev) => ({
      ...prev,
      phase: "downloading",
      progress: createDownloadProgress(),
      error: null,
      dialogOpen: true,
    }));
    let installFailure: string | null = null;
    try {
      await handle.downloadAndInstall((event) => {
        if (!mountedRef.current || seq !== installSeqRef.current) return;
        commit((prev) => {
          const progress = applyDownloadEvent(prev.progress, event);
          if (event.event === "Finished") {
            return { ...prev, phase: "installing", progress };
          }
          return { ...prev, phase: "downloading", progress };
        });
      });
    } catch (err) {
      installFailure = errorMessage(err);
    }
    if (!mountedRef.current || seq !== installSeqRef.current) {
      busyRef.current = false;
      return;
    }
    if (installFailure !== null) {
      busyRef.current = false;
      commit((prev) => ({
        ...prev,
        phase: "install-error",
        error: installFailure,
      }));
      return;
    }
    // 下载与安装成功：已知 contentLength 时把进度补齐到 100%。
    const finishProgress = (progress: DownloadProgress): DownloadProgress =>
      applyDownloadEvent(progress, { event: "Finished" });
    if (isWindowsRef.current) {
      // Windows 上插件会启动 NSIS 安装器并退出当前进程（promise 可能不再 resolve）；
      // 若 promise 正常 resolve，只需保持“正在重启”状态，不能再次调用 relaunch()。
      busyRef.current = false;
      commit((prev) => ({
        ...prev,
        phase: "relaunching",
        progress: finishProgress(prev.progress),
      }));
      return;
    }
    commit((prev) => ({
      ...prev,
      phase: "relaunching",
      progress: finishProgress(prev.progress),
    }));
    try {
      await relaunchApp();
    } catch (err) {
      if (!mountedRef.current || seq !== installSeqRef.current) {
        busyRef.current = false;
        return;
      }
      busyRef.current = false;
      commit((prev) => ({
        ...prev,
        phase: "relaunch-error",
        error: errorMessage(err),
      }));
      return;
    }
    busyRef.current = false;
  }, [commit, runCheck]);

  const install = useCallback(() => {
    void startInstall();
  }, [startInstall]);

  const retry = useCallback(() => {
    if (busyRef.current) return;
    const phase = stateRef.current.phase;
    if (phase === "relaunch-error") {
      void retryRelaunch();
      return;
    }
    if (phase === "install-error") {
      if (handleRef.current) void startInstall();
      else void runCheck(true);
      return;
    }
    if (phase === "available") {
      void startInstall();
    }
  }, [retryRelaunch, runCheck, startInstall]);

  const dismissCheckError = useCallback(() => {
    if (stateRef.current.phase !== "check-error") return;
    commit((prev) => ({ ...prev, phase: "idle", error: null }));
  }, [commit]);

  const actions: UpdaterActions = {
    checkNow,
    headerAction,
    openDialog,
    closeDialog,
    install,
    retry,
    dismissCheckError,
  };

  return {
    ready: state.appInfo?.standalone === true,
    version: state.appInfo?.version ?? "",
    phase: state.phase,
    update: state.update,
    progress: state.progress,
    error: state.error,
    dialogOpen: state.dialogOpen,
    checking: state.phase === "checking",
    busy: isBusyPhase(state.phase),
    hasUpdate: state.update !== null,
    isWindows: isWindowsRef.current,
    actions,
  };
}
