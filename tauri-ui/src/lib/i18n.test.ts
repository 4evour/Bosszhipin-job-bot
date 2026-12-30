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
