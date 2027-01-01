/** 应用内更新的纯逻辑：下载进度、大小/日期格式化、平台判断。
 *
 * 这里不 import Tauri 运行时，方便用 vitest 直接单测；真正的 check()/relaunch()
 * 调用集中在 updaterRuntime.ts。
 */

export type UpdateSummary = {
  currentVersion: string;
  version: string;
  date?: string;
  body?: string;
};

/** 与 @tauri-apps/plugin-updater 的 DownloadEvent 结构保持一致。 */
export type UpdateDownloadEvent =
  | { event: "Started"; data: { contentLength?: number } }
  | { event: "Progress"; data: { chunkLength: number } }
  | { event: "Finished" };

export type DownloadProgress = {
  phase: "idle" | "downloading" | "installing";
  downloadedBytes: number;
  /** contentLength 未知或非法时为 null，此时只展示已下载量。 */
  contentLength: number | null;
  percent: number | null;
};

export function createDownloadProgress(): DownloadProgress {
  return { phase: "idle", downloadedBytes: 0, contentLength: null, percent: null };
}

/** 统一展示成 vX.Y.Z；兼容后端 / 更新源是否带 v 前缀，空值返回空串。 */
export function versionLabel(version: string | null | undefined): string {
  const value = String(version ?? "").trim().replace(/^v/i, "");
  return value ? `v${value}` : "";
}

function normalizeLength(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null;
}

function computePercent(downloaded: number, total: number | null): number | null {
  if (total === null) return null;
  return Math.max(0, Math.min(100, Math.floor((downloaded / total) * 100)));
}

/** 消费插件的下载事件，返回新的不可变进度对象。 */
export function applyDownloadEvent(
  progress: DownloadProgress,
  event: UpdateDownloadEvent,
): DownloadProgress {
  if (event.event === "Started") {
    const total = normalizeLength(event.data?.contentLength);
    return {
      phase: "downloading",
      downloadedBytes: 0,
      contentLength: total,
      percent: total === null ? null : 0,
    };
  }
  if (event.event === "Progress") {
    const chunk =
      typeof event.data?.chunkLength === "number" &&
      Number.isFinite(event.data.chunkLength) &&
      event.data.chunkLength > 0
        ? event.data.chunkLength
        : 0;
    const rawDownloaded = progress.downloadedBytes + chunk;
    const total = progress.contentLength;
    const downloaded = total === null ? rawDownloaded : Math.min(rawDownloaded, total);
    return {
      phase: "downloading",
      downloadedBytes: downloaded,
      contentLength: total,
      percent: computePercent(downloaded, total),
    };
  }
  // Finished：插件随后进入安装阶段；已知总大小时补齐为 100%。
  const total = progress.contentLength;
  return {
    phase: "installing",
    downloadedBytes: total === null ? progress.downloadedBytes : total,
    contentLength: total,
    percent: total === null ? null : 100,
  };
}

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"] as const;

/** 1024 进制的大小展示：0 B / 512 B / 1.5 KB / 78.3 MB。 */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  if (unit === 0) return `${Math.round(value)} ${BYTE_UNITS[unit]}`;
  const decimals = value >= 100 ? 0 : 1;
  return `${value.toFixed(decimals)} ${BYTE_UNITS[unit]}`;
}

const EN_MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

/**
 * 把 latest.json 的 RFC3339 pub_date 格式化为发布日期。
 * 直接取日期部分，避免不同时区下把发布日期显示成前一天；格式确定，不依赖 ICU。
 */
export function formatReleaseDate(
  value: string | null | undefined,
  lang: "zh" | "en",
): string | null {
  if (typeof value !== "string") return null;
  const raw = value.trim();
  if (!raw) return null;
  let year: number;
  let month: number;
  let day: number;
  const iso = /^(\d{4})-(\d{2})-(\d{2})(?:[T\s]|$)/.exec(raw);
  if (iso) {
    year = Number(iso[1]);
    month = Number(iso[2]);
    day = Number(iso[3]);
  } else {
    const parsed = new Date(raw);
    if (Number.isNaN(parsed.getTime())) return null;
    year = parsed.getFullYear();
    month = parsed.getMonth() + 1;
    day = parsed.getDate();
  }
  const check = new Date(Date.UTC(year, month - 1, day));
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day
  ) {
    return null;
  }
  return lang === "zh"
    ? `${year}年${month}月${day}日`
    : `${EN_MONTHS[month - 1]} ${day}, ${year}`;
}

/** Windows 上插件安装后会退出并重启当前进程；其它平台需要调用 relaunch()。 */
export function isWindowsUserAgent(userAgent: string | null | undefined): boolean {
  return /windows|win32|win64|wow64/i.test(userAgent ?? "");
}

const MAX_ERROR_LENGTH = 500;

/** 把未知异常压成可展示的一行技术详情；空值回退到 Unknown error。 */
export function errorMessage(error: unknown): string {
  let text = "";
  if (error instanceof Error) {
    text = error.message.trim() || error.name || "";
  } else if (typeof error === "string") {
    text = error.trim();
  } else if (error !== null && error !== undefined) {
    if (typeof error === "object") {
      try {
        const serialized = JSON.stringify(error);
        text = serialized && serialized !== "{}" ? serialized : String(error);
      } catch {
        text = String(error);
      }
    } else {
      text = String(error);
    }
  }
  text = text.trim();
  if (!text) return "Unknown error";
  return text.length > MAX_ERROR_LENGTH ? `${text.slice(0, MAX_ERROR_LENGTH)}…` : text;
}
