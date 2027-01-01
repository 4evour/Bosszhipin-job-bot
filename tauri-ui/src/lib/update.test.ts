import { describe, expect, it } from "vitest";
import {
  applyDownloadEvent,
  createDownloadProgress,
  errorMessage,
  formatBytes,
  formatReleaseDate,
  isWindowsUserAgent,
  versionLabel,
  type DownloadProgress,
  type UpdateDownloadEvent,
} from "./update";

describe("formatBytes", () => {
  it("formats byte counts with binary units", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1023)).toBe("1023 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(10 * 1024 * 1024)).toBe("10.0 MB");
    expect(formatBytes(100 * 1024 * 1024)).toBe("100 MB");
    expect(formatBytes(5.5 * 1024 * 1024 * 1024)).toBe("5.5 GB");
  });

  it("returns zero for invalid or negative input", () => {
    expect(formatBytes(-1)).toBe("0 B");
    expect(formatBytes(Number.NaN)).toBe("0 B");
    expect(formatBytes(Number.POSITIVE_INFINITY)).toBe("0 B");
  });
});

describe("versionLabel", () => {
  it("always renders a single leading v", () => {
    expect(versionLabel("0.6.0")).toBe("v0.6.0");
    expect(versionLabel("v0.6.0")).toBe("v0.6.0");
    expect(versionLabel(" V1.2.3 ")).toBe("v1.2.3");
    expect(versionLabel("0.6.0-beta.1")).toBe("v0.6.0-beta.1");
  });

  it("returns an empty label for missing versions", () => {
    expect(versionLabel("")).toBe("");
    expect(versionLabel("   ")).toBe("");
    expect(versionLabel(null)).toBe("");
    expect(versionLabel(undefined)).toBe("");
  });
});

describe("applyDownloadEvent", () => {
  it("tracks a download with known contentLength and reaches 100% on Finished", () => {
    const initial = createDownloadProgress();
    expect(initial).toEqual({
      phase: "idle",
      downloadedBytes: 0,
      contentLength: null,
      percent: null,
    });

    const started = applyDownloadEvent(initial, {
      event: "Started",
      data: { contentLength: 1000 },
    });
    expect(started).toEqual({
      phase: "downloading",
      downloadedBytes: 0,
      contentLength: 1000,
      percent: 0,
    });

    const quarter = applyDownloadEvent(started, {
      event: "Progress",
      data: { chunkLength: 250 },
    });
    expect(quarter).toMatchObject({ downloadedBytes: 250, contentLength: 1000, percent: 25 });

    const half = applyDownloadEvent(quarter, {
      event: "Progress",
      data: { chunkLength: 250 },
    });
    expect(half).toMatchObject({ downloadedBytes: 500, percent: 50 });

    const finished = applyDownloadEvent(half, { event: "Finished" });
    expect(finished).toEqual({
      phase: "installing",
      downloadedBytes: 1000,
      contentLength: 1000,
      percent: 100,
    });
    // 不可变更新：旧对象保持原样。
    expect(half).toEqual({
      phase: "downloading",
      downloadedBytes: 500,
      contentLength: 1000,
      percent: 50,
    });
  });

  it("clamps progress to contentLength and never exceeds 100%", () => {
    const started = applyDownloadEvent(createDownloadProgress(), {
      event: "Started",
      data: { contentLength: 1000 },
    });
    const over = applyDownloadEvent(started, {
      event: "Progress",
      data: { chunkLength: 1500 },
    });
    expect(over).toEqual({
      phase: "downloading",
      downloadedBytes: 1000,
      contentLength: 1000,
      percent: 100,
    });
  });

  it("shows downloaded bytes only when contentLength is unknown", () => {
    const started = applyDownloadEvent(createDownloadProgress(), {
      event: "Started",
      data: {},
    });
    expect(started).toEqual({
      phase: "downloading",
      downloadedBytes: 0,
      contentLength: null,
      percent: null,
    });

    const first = applyDownloadEvent(started, {
      event: "Progress",
      data: { chunkLength: 300 },
    });
    const second = applyDownloadEvent(first, {
      event: "Progress",
      data: { chunkLength: 200 },
    });
    expect(second).toEqual({
      phase: "downloading",
      downloadedBytes: 500,
      contentLength: null,
      percent: null,
    });

    const finished = applyDownloadEvent(second, { event: "Finished" });
    expect(finished).toEqual({
      phase: "installing",
      downloadedBytes: 500,
      contentLength: null,
      percent: null,
    });
  });

  it("treats non-positive or non-finite contentLength as unknown", () => {
    for (const contentLength of [0, -10, Number.NaN, Number.POSITIVE_INFINITY]) {
      const started = applyDownloadEvent(createDownloadProgress(), {
        event: "Started",
        data: { contentLength },
      });
      expect(started.contentLength).toBeNull();
      expect(started.percent).toBeNull();
    }
  });

  it("handles progress before Started and ignores invalid chunk lengths", () => {
    const progress: DownloadProgress = createDownloadProgress();
    const beforeStart = applyDownloadEvent(progress, {
      event: "Progress",
      data: { chunkLength: 128 },
    });
    expect(beforeStart).toEqual({
      phase: "downloading",
      downloadedBytes: 128,
      contentLength: null,
      percent: null,
    });

    const events: UpdateDownloadEvent[] = [
      { event: "Progress", data: { chunkLength: -5 } },
      { event: "Progress", data: { chunkLength: Number.NaN } },
    ];
    const unchanged = events.reduce(applyDownloadEvent, beforeStart);
    expect(unchanged).toEqual(beforeStart);
  });

  it("floors intermediate percentages so 100% only appears when complete", () => {
    const started = applyDownloadEvent(createDownloadProgress(), {
      event: "Started",
      data: { contentLength: 3 },
    });
    const one = applyDownloadEvent(started, {
      event: "Progress",
      data: { chunkLength: 1 },
    });
    const two = applyDownloadEvent(one, {
      event: "Progress",
      data: { chunkLength: 1 },
    });
    expect(one.percent).toBe(33);
    expect(two.percent).toBe(66);
    expect(applyDownloadEvent(two, { event: "Finished" }).percent).toBe(100);
  });
});

describe("formatReleaseDate", () => {
  it("formats RFC3339 dates in Chinese and English without timezone drift", () => {
    expect(formatReleaseDate("2026-06-01T12:00:00Z", "zh")).toBe("2026年6月1日");
    expect(formatReleaseDate("2026-06-01T12:00:00Z", "en")).toBe("Jun 1, 2026");
    expect(formatReleaseDate("2026-12-31T23:30:00+08:00", "zh")).toBe("2026年12月31日");
    expect(formatReleaseDate("2026-12-31T23:30:00+08:00", "en")).toBe("Dec 31, 2026");
    expect(formatReleaseDate("2026-01-09", "zh")).toBe("2026年1月9日");
  });

  it("accepts common date strings as a fallback", () => {
    expect(formatReleaseDate("June 1, 2026", "en")).toBe("Jun 1, 2026");
  });

  it("returns null for empty, malformed or impossible dates", () => {
    expect(formatReleaseDate("", "zh")).toBeNull();
    expect(formatReleaseDate("   ", "en")).toBeNull();
    expect(formatReleaseDate(undefined, "zh")).toBeNull();
    expect(formatReleaseDate(null, "en")).toBeNull();
    expect(formatReleaseDate("not a date", "zh")).toBeNull();
    expect(formatReleaseDate("2026-02-30", "zh")).toBeNull();
    expect(formatReleaseDate("2026-13-01", "zh")).toBeNull();
  });
});

describe("isWindowsUserAgent", () => {
  it("detects Windows WebView user agents", () => {
    expect(
      isWindowsUserAgent(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
      ),
    ).toBe(true);
    expect(isWindowsUserAgent("Mozilla/4.0 (compatible; MSIE 8.0; Win32)")).toBe(true);
  });

  it("returns false for macOS, Linux and empty values", () => {
    expect(
      isWindowsUserAgent(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko)",
      ),
    ).toBe(false);
    expect(isWindowsUserAgent("Mozilla/5.0 (X11; Linux x86_64)")).toBe(false);
    expect(isWindowsUserAgent("")).toBe(false);
    expect(isWindowsUserAgent(undefined)).toBe(false);
  });
});

describe("errorMessage", () => {
  it("extracts messages from errors and strings", () => {
    expect(errorMessage(new Error("network unreachable"))).toBe("network unreachable");
    expect(errorMessage("  update signature invalid  ")).toBe("update signature invalid");
    expect(errorMessage(42)).toBe("42");
    expect(errorMessage({ code: "E_UPDATE", detail: "bad signature" })).toBe(
      '{"code":"E_UPDATE","detail":"bad signature"}',
    );
  });

  it("falls back to Unknown error for empty values", () => {
    expect(errorMessage(null)).toBe("Unknown error");
    expect(errorMessage(undefined)).toBe("Unknown error");
    expect(errorMessage("   ")).toBe("Unknown error");
    expect(errorMessage(new Error(""))).toBe("Error");
    expect(errorMessage({})).toBe("[object Object]");
  });

  it("caps very long technical details", () => {
    const long = "x".repeat(600);
    const message = errorMessage(long);
    expect(message).toHaveLength(501);
    expect(message.endsWith("…")).toBe(true);
  });
});
