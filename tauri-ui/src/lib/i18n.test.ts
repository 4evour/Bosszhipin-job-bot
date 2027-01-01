import { describe, expect, it } from "vitest";
import { optionLabel, translate } from "./i18n";

describe("optionLabel", () => {
  it("uses Chinese labels for rule options", () => {
    expect(optionLabel("zh", "match.contains")).toBe("包含关键词");
    expect(optionLabel("zh", "match.regex")).toBe("正则匹配");
    expect(optionLabel("zh", "scope.title_description")).toBe("岗位名称 + 正文");
  });

  it("uses English labels for rule options", () => {
    expect(optionLabel("en", "match.contains")).toBe("Contains");
    expect(optionLabel("en", "match.regex")).toBe("Regular expression");
    expect(optionLabel("en", "scope.title_description")).toBe("Title + description");
  });

  it("uses English labels for the main dashboard controls", () => {
    expect(translate("en", "panel.run")).toBe("Run Panel");
    expect(translate("en", "button.start")).toBe("Start");
    expect(translate("en", "button.openManualBrowser")).toBe("Open BOSS page");
    expect(translate("en", "field.requiredKeywords")).toBe("Required keywords (optional)");
    expect(translate("en", "field.startUrl")).toBe("Start page URL");
  });

  it("interpolates runtime status labels", () => {
    expect(translate("zh", "status.runningIndex", { index: 3 })).toBe("运行中，第 3 个岗位");
    expect(translate("en", "status.runningIndex", { index: 3 })).toBe("Running, job #3");
  });

  it("provides image sending labels in both languages", () => {
    expect(translate("zh", "panel.sendImage")).toBe("发送图片");
    expect(translate("en", "panel.sendImage")).toBe("Send Image");
    expect(translate("zh", "validation.imageMissing")).toBe("已启用发送图片，请先上传图片");
    expect(translate("en", "sendImage.review.imageOnlyLabel")).toBe("Image only (no greeting)");
    expect(translate("zh", "sendImage.review.previewUnavailable", { name: "a.png" })).toBe(
      "图片预览不可用：a.png",
    );
    expect(translate("zh", "message.saved")).toBe("profile 和招呼语已保存");
    expect(translate("zh", "message.savedWithImage")).toBe(
      "profile、招呼语和图片设置已保存",
    );
    expect(translate("en", "sendImage.switchBlocked")).toContain("Image upload");
  });
});

describe("update labels", () => {
  const updateKeys = [
    "update.versionLabel",
    "update.currentVersion",
    "update.check",
    "update.checking",
    "update.viewUpdate",
    "update.upToDate",
    "update.bannerTitle",
    "update.bannerMeta",
    "update.bannerMetaNoDate",
    "update.bannerAction",
    "update.checkErrorTitle",
    "update.checkErrorBody",
    "update.retry",
    "update.dismiss",
    "update.dialogKicker",
    "update.dialogTitle",
    "update.currentVersionLabel",
    "update.newVersionLabel",
    "update.releasedOn",
    "update.whatsNew",
    "update.whatsNewHint",
    "update.notesRegion",
    "update.emptyNotes",
    "update.later",
    "update.closeAction",
    "update.installNow",
    "update.close",
    "update.hintWindows",
    "update.hintOther",
    "update.runningBlocked",
    "update.downloading",
    "update.installing",
    "update.relaunching",
    "update.progressPreparing",
    "update.progressDownloaded",
    "update.downloadComplete",
    "update.progressLabel",
    "update.stepsLabel",
    "update.stepDownload",
    "update.stepInstall",
    "update.stepRestart",
    "update.keepOpen",
    "update.percent",
    "update.installErrorTitle",
    "update.installErrorBody",
    "update.relaunchErrorTitle",
    "update.relaunchErrorBody",
    "update.retryInstall",
    "update.retryRelaunch",
    "update.errorDetails",
  ];

  it("defines every update label in both Chinese and English", () => {
    for (const key of updateKeys) {
      for (const lang of ["zh", "en"] as const) {
        const value = translate(lang, key);
        expect(value, `${lang}:${key}`).not.toBe(key);
        expect(value.trim().length, `${lang}:${key}`).toBeGreaterThan(0);
      }
    }
  });

  it("renders the manual-check and update-flow copy", () => {
    expect(translate("zh", "update.check")).toBe("检查更新");
    expect(translate("en", "update.check")).toBe("Check for updates");
    expect(translate("zh", "update.upToDate")).toBe("已是最新版本");
    expect(translate("en", "update.upToDate")).toBe("Up to date");
    expect(translate("zh", "update.installNow")).toBe("立即更新");
    expect(translate("en", "update.installNow")).toBe("Update now");
    expect(translate("zh", "update.retry")).toBe("重试");
    expect(translate("en", "update.retry")).toBe("Retry");
    expect(translate("zh", "update.whatsNew")).toBe("更新内容");
    expect(translate("en", "update.whatsNew")).toBe("What's new");
    expect(translate("zh", "update.runningBlocked")).toBe(
      "当前有任务正在运行，请先停止当前任务再更新。",
    );
    expect(translate("en", "update.runningBlocked")).toBe(
      "A task is running. Please stop the current task before updating.",
    );
  });

  it("interpolates version, date and progress values", () => {
    expect(translate("zh", "update.bannerTitle", { version: "v0.6.0" })).toBe(
      "发现新版本 v0.6.0",
    );
    expect(translate("en", "update.bannerTitle", { version: "v0.6.0" })).toBe(
      "New version v0.6.0 available",
    );
    expect(
      translate("en", "update.bannerMeta", { current: "v0.5.0", date: "Jun 1, 2026" }),
    ).toBe("Current version v0.5.0 · Released Jun 1, 2026");
    expect(translate("zh", "update.dialogTitle", { version: "v0.6.0" })).toBe(
      "新版本 v0.6.0 已就绪",
    );
    expect(translate("zh", "update.percent", { percent: 42 })).toBe("42%");
    expect(translate("en", "update.progressDownloaded", { size: "1.5 MB" })).toBe(
      "1.5 MB downloaded",
    );
    expect(translate("zh", "update.progressDownloaded", { size: "1.5 MB" })).toBe(
      "已下载 1.5 MB",
    );
  });
});
