import { describe, expect, it } from "vitest";
import { formatEventForDisplay } from "./eventDisplay";

describe("formatEventForDisplay", () => {
  it("formats skipped jobs with a local timestamp and readable reason", () => {
    const view = formatEventForDisplay({
      kind: "job_skipped",
      ts_local: "2026-06-30 18:30:00",
      payload: {
        index: 7,
        title: "销售实习",
        reason: "profile_filter",
        detail: "命中排除关键词「销售」",
      },
    });

    expect(view.time).toBe("2026-06-30 18:30:00");
    expect(view.title).toBe("跳过岗位 #7");
    expect(view.summary).toBe("销售实习：命中排除关键词「销售」");
    expect(view.severity).toBe("warning");
  });

  it("formats sent letters with match explanation", () => {
    const view = formatEventForDisplay({
      kind: "letter_sent",
      ts_local: "2026-06-30 18:31:00",
      payload: {
        index: 8,
        status: "sent",
        match_explanation: "只看岗位名称命中必须关键词「实习」",
      },
    });

    expect(view.title).toBe("已发送招呼语 #8");
    expect(view.summary).toBe("只看岗位名称命中必须关键词「实习」");
    expect(view.severity).toBe("success");
  });

  it("creates concise fallback details for unknown payloads", () => {
    const view = formatEventForDisplay({
      kind: "page_filter",
      payload: {
        group: "city",
        value: "深圳",
        status: "failed",
        message: "页面筛选失败",
      },
    }, "2026-06-30 18:32:00");

    expect(view.time).toBe("2026-06-30 18:32:00");
    expect(view.title).toBe("页面筛选");
    expect(view.summary).toBe("页面筛选失败");
    expect(view.details).toContain("city");
  });

  it("formats image-only sends without calling them greeting sends", () => {
    const view = formatEventForDisplay({
      kind: "letter_sent",
      ts_local: "2026-12-30 23:40:00",
      payload: {
        index: 9,
        status: "sent",
        image_mode: "image_only",
        image_file: "resume.png",
        match_explanation: "只看岗位名称命中关键词「AI」",
      },
    });

    expect(view.title).toBe("已发送图片 #9");
    expect(view.summary).toBe("仅图片：resume.png");
    expect(view.severity).toBe("success");
  });

  it("formats greeting-plus-image sends", () => {
    const view = formatEventForDisplay({
      kind: "letter_sent",
      ts_local: "2026-12-30 23:41:00",
      payload: {
        index: 10,
        status: "sent",
        image_mode: "with_greeting",
        image_file: "resume.png",
        match_explanation: "只看岗位名称命中关键词「AI」",
      },
    });

    expect(view.title).toBe("已发送招呼语与图片 #10");
    expect(view.summary).toBe("只看岗位名称命中关键词「AI」");
    expect(view.severity).toBe("success");
  });

  it("does not claim an image was sent when image_file is missing", () => {
    const view = formatEventForDisplay({
      kind: "letter_sent",
      ts_local: "2026-12-30 23:41:30",
      payload: {
        index: 13,
        status: "sent",
        image_mode: "image_only",
        image_file: "",
        match_explanation: "只看岗位名称命中关键词「AI」",
      },
    });

    expect(view.title).toBe("已发送招呼语 #13");
    expect(view.summary).not.toContain("resume.png");
    expect(view.summary).not.toContain("仅图片");
  });

  it("marks planned image in dry-run events", () => {
    const view = formatEventForDisplay({
      kind: "letter_sent",
      ts_local: "2026-12-30 23:42:00",
      payload: {
        index: 11,
        status: "dry_run",
        image_mode: "with_greeting",
        image_file: "resume.png",
      },
    });

    expect(view.title).toBe("Dry-run 命中 #11");
    expect(view.summary).toBe("招呼语 + 图片：resume.png");
  });

  it("does not claim an image was sent when a greeting-plus-image event failed", () => {
    const view = formatEventForDisplay({
      kind: "letter_sent",
      ts_local: "2026-12-30 23:43:00",
      payload: {
        index: 12,
        status: "failed",
        image_mode: "with_greeting",
        image_file: "resume.png",
        error: "upload timeout",
      },
    });

    expect(view.title).toBe("发送失败 #12");
    expect(view.summary).toContain("图片未发送：resume.png");
    expect(view.summary).toContain("upload timeout");
    expect(view.severity).toBe("warning");
  });

  it("labels run-ending reasons instead of showing raw English states", () => {
    const completed = formatEventForDisplay({
      kind: "loop_ended",
      ts_local: "2026-12-31 11:41:30",
      payload: { reason: "completed" },
    });
    expect(completed.summary).toBe("结束原因：正常完成");
    expect(completed.severity).toBe("info");

    const failed = formatEventForDisplay({
      kind: "loop_ended",
      ts_local: "2026-12-31 11:41:30",
      payload: { reason: "error" },
    });
    expect(failed.summary).toBe("结束原因：运行出错");
    expect(failed.severity).toBe("error");
  });
});
