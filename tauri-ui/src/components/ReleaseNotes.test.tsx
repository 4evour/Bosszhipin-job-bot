import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import ReleaseNotes from "./ReleaseNotes";

describe("ReleaseNotes", () => {
  it("renders GitHub generated notes as readable, safe UI", () => {
    const markdown = [
      "## What's Changed",
      "* **Auto update** with `progress` by @dev in https://github.com/example/app/pull/42",
      "* Fix [crash](https://github.com/example/app/issues/7) and _typo_",
      "",
      "**Full Changelog**: https://github.com/example/app/compare/v0.5.0...v0.6.0",
    ].join("\n");
    const html = renderToStaticMarkup(
      <ReleaseNotes markdown={markdown} emptyText="EMPTY_NOTES" />,
    );
    expect(html).toContain('<h3 class="release-heading release-heading-2">');
    expect(html).toContain('class="release-heading-marker"');
    expect(html).toContain("<strong class=\"release-strong\">Auto update</strong>");
    expect(html).toContain('<code class="release-inline-code">progress</code>');
    expect(html).toContain('<ul class="release-list">');
    // 链接只作为不可点击文字展示，避免 Tauri WebView 被导航离开应用。
    expect(html).not.toContain("<a ");
    expect(html).not.toContain("href=");
    expect(html).not.toContain("target=");
    // 裸 URL 保留完整文字；markdown 链接保留 label，并把 URL 放在 title 里方便查看/复制。
    expect(html).toContain("https://github.com/example/app/pull/42");
    expect(html).toContain(
      '<span class="release-link" title="https://github.com/example/app/issues/7">crash</span>',
    );
    expect(html).not.toContain("EMPTY_NOTES");
  });

  it("escapes raw HTML instead of injecting it", () => {
    const html = renderToStaticMarkup(
      <ReleaseNotes
        markdown={'<script>alert("xss")</script>\n\n<img src=x onerror="alert(1)">'}
        emptyText="EMPTY_NOTES"
      />,
    );
    expect(html).not.toContain("<script>");
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;script&gt;");
    expect(html).toContain("&lt;img src=x onerror=");
  });

  it("does not render unsafe links as anchors", () => {
    const html = renderToStaticMarkup(
      <ReleaseNotes
        markdown="[click](javascript:alert(1)) and [data](data:text/html,boom)"
        emptyText="EMPTY_NOTES"
      />,
    );
    expect(html).not.toContain("<a ");
    expect(html).not.toContain("javascript:");
    expect(html).not.toContain("data:text/html");
    expect(html).toContain("click");
    expect(html).toContain("data");
  });

  it("extracts only the changelog when given a full release body", () => {
    const template = [
      "# BOSS 直聘助手 v0.6.0",
      "",
      "## 安装包",
      "",
      "| 平台 | 文件 |",
      "| --- | --- |",
      "| Windows | setup.exe |",
      "",
      "### SHA-256 校验值",
      "",
      "```text",
      "deadbeef  setup.exe",
      "```",
      "",
      "---",
      "",
      "## What's Changed",
      "* Real change by @dev in https://github.com/example/app/pull/99",
    ].join("\n");
    const html = renderToStaticMarkup(
      <ReleaseNotes markdown={template} emptyText="EMPTY_NOTES" />,
    );
    expect(html).toContain("Real change");
    expect(html).not.toContain("安装包");
    expect(html).not.toContain("SHA-256");
    expect(html).not.toContain("setup.exe");
  });

  it("renders tables, code blocks and blockquotes safely", () => {
    const markdown = [
      "> quoted",
      "",
      "```text",
      "<b>raw</b>",
      "```",
      "",
      "| Name | Size |",
      "| --- | ---: |",
      "| a | 1 |",
    ].join("\n");
    const html = renderToStaticMarkup(
      <ReleaseNotes markdown={markdown} emptyText="EMPTY_NOTES" />,
    );
    expect(html).toContain('<blockquote class="release-quote">');
    expect(html).toContain('<pre class="release-code">');
    expect(html).toContain("&lt;b&gt;raw&lt;/b&gt;");
    expect(html).toContain('<table class="release-table">');
    expect(html).toContain('style="text-align:right"');
  });

  it("does not render anchors and escapes ampersands in retained link URLs", () => {
    const html = renderToStaticMarkup(
      <ReleaseNotes
        markdown="[link](https://example.com/?a=1&b=2)"
        emptyText="EMPTY_NOTES"
      />,
    );
    expect(html).not.toContain("<a ");
    expect(html).toContain(
      '<span class="release-link" title="https://example.com/?a=1&amp;b=2">link</span>',
    );
  });

  it("shows the empty-state text when no notes are provided", () => {
    expect(
      renderToStaticMarkup(<ReleaseNotes markdown="" emptyText="EMPTY_NOTES" />),
    ).toBe('<p class="release-notes-empty">EMPTY_NOTES</p>');
    expect(
      renderToStaticMarkup(<ReleaseNotes markdown={"  \n  "} emptyText="EMPTY_NOTES" />),
    ).toBe('<p class="release-notes-empty">EMPTY_NOTES</p>');
  });
});
