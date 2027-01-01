import { describe, expect, it } from "vitest";
import {
  extractChangelog,
  parseReleaseNotes,
  safeLinkHref,
  type BlockNode,
  type InlineNode,
} from "./releaseNotes";

type ListBlock = Extract<BlockNode, { type: "list" }>;
type ParagraphBlock = Extract<BlockNode, { type: "paragraph" }>;
type TableBlock = Extract<BlockNode, { type: "table" }>;

const FULL_RELEASE_TEMPLATE = [
  "# BOSS 直聘助手 v0.6.0",
  "",
  "## 安装包",
  "",
  "按你的电脑选择**一个**文件下载：",
  "",
  "| 平台 | 要下载的文件 | 大小 |",
  "| --- | --- | ---: |",
  "| Windows 10/11 x64 | setup.exe | 40 MB |",
  "",
  "### SHA-256 校验值",
  "",
  "```text",
  "abc123  setup.exe",
  "```",
  "",
  "---",
  "",
  "## What's Changed",
  "* 应用内检查更新 by @dev in https://github.com/example/app/pull/1",
  "",
  "**Full Changelog**: https://github.com/example/app/compare/v0.5.0...v0.6.0",
].join("\n");

describe("extractChangelog", () => {
  it("keeps GitHub generated release notes untouched", () => {
    const notes = [
      "## What's Changed",
      "* Fix crash by @dev in https://github.com/example/app/pull/8",
      "",
      "**Full Changelog**: https://github.com/example/app/compare/v0.5.0...v0.6.0",
    ].join("\n");
    expect(extractChangelog(notes)).toBe(notes);
  });

  it("strips the install/checksum boilerplate from a full release body", () => {
    const result = extractChangelog(FULL_RELEASE_TEMPLATE);
    expect(result.startsWith("## What's Changed")).toBe(true);
    expect(result).toContain("应用内检查更新");
    expect(result).not.toContain("安装包");
    expect(result).not.toContain("SHA-256");
    expect(result).not.toContain("setup.exe");
  });

  it("falls back to the changelog heading when the template separator is missing", () => {
    const body = ["## 安装包", "", "说明", "", "## What's Changed", "* one change"].join("\n");
    expect(extractChangelog(body)).toBe("## What's Changed\n* one change");
  });

  it("normalizes CRLF and trims", () => {
    expect(extractChangelog("  ## What's Changed\r\n* one  \r\n")).toBe(
      "## What's Changed\n* one",
    );
  });

  it("returns empty string for empty input", () => {
    expect(extractChangelog("")).toBe("");
    expect(extractChangelog("   \n  ")).toBe("");
  });

  it("keeps placeholder notes that contain no install section", () => {
    expect(extractChangelog("_暂无自动生成的更新说明。_")).toBe(
      "_暂无自动生成的更新说明。_",
    );
  });
});

describe("parseReleaseNotes blocks", () => {
  it("parses headings, paragraphs and rules", () => {
    const blocks = parseReleaseNotes("## What's Changed\n\nFirst paragraph.\n\n---\n\nSecond.");
    expect(blocks).toEqual([
      {
        type: "heading",
        level: 2,
        children: [{ type: "text", text: "What's Changed" }],
      },
      { type: "paragraph", children: [{ type: "text", text: "First paragraph." }] },
      { type: "rule" },
      { type: "paragraph", children: [{ type: "text", text: "Second." }] },
    ]);
  });

  it("does not treat hashtags without a space as headings", () => {
    const blocks = parseReleaseNotes("#hashtag stays text");
    expect(blocks).toHaveLength(1);
    expect(blocks[0].type).toBe("paragraph");
  });

  it("parses unordered lists with bold, inline code, links and autolinks", () => {
    const blocks = parseReleaseNotes(
      [
        "- **Auto update** with `progress` by @dev in https://github.com/example/app/pull/12",
        "- Fix [crash](https://github.com/example/app/issues/7) and _typo_",
      ].join("\n"),
    );
    expect(blocks).toHaveLength(1);
    const list = blocks[0] as ListBlock;
    expect(list).toMatchObject({ type: "list", ordered: false, start: 1 });
    expect(list.items).toHaveLength(2);

    const firstParagraph = list.items[0].blocks[0] as ParagraphBlock;
    expect(firstParagraph.children[0]).toEqual({
      type: "strong",
      children: [{ type: "text", text: "Auto update" }],
    });
    expect(firstParagraph.children.find((node) => node.type === "code")).toEqual({
      type: "code",
      text: "progress",
    });
    const bareLink = firstParagraph.children.find((node) => node.type === "link");
    expect(bareLink).toEqual({
      type: "link",
      href: "https://github.com/example/app/pull/12",
      children: [{ type: "text", text: "https://github.com/example/app/pull/12" }],
    });

    const secondParagraph = list.items[1].blocks[0] as ParagraphBlock;
    expect(
      secondParagraph.children.find(
        (node): node is Extract<InlineNode, { type: "link" }> => node.type === "link",
      ),
    ).toEqual({
      type: "link",
      href: "https://github.com/example/app/issues/7",
      children: [{ type: "text", text: "crash" }],
    });
    expect(secondParagraph.children.find((node) => node.type === "emphasis")).toEqual({
      type: "emphasis",
      children: [{ type: "text", text: "typo" }],
    });
  });

  it("keeps ordered list start numbers", () => {
    const blocks = parseReleaseNotes("3. third\n4. fourth");
    const list = blocks[0] as ListBlock;
    expect(list).toMatchObject({ type: "list", ordered: true, start: 3 });
    expect(list.items).toHaveLength(2);
  });

  it("parses nested lists and items with multiple paragraphs", () => {
    const blocks = parseReleaseNotes(
      ["- parent", "  - child one", "  - child two", "", "  second paragraph", "", "- sibling"].join(
        "\n",
      ),
    );
    expect(blocks).toHaveLength(1);
    const list = blocks[0] as ListBlock;
    expect(list.items).toHaveLength(2);
    const firstItemTypes = list.items[0].blocks.map((block) => block.type);
    expect(firstItemTypes).toEqual(["paragraph", "list", "paragraph"]);
    const nested = list.items[0].blocks[1] as ListBlock;
    expect(nested.items).toHaveLength(2);
    expect(list.items[1].blocks[0]).toEqual({
      type: "paragraph",
      children: [{ type: "text", text: "sibling" }],
    });
  });

  it("supports task-like bracket text without swallowing following paragraphs", () => {
    const blocks = parseReleaseNotes("- [x] done\n- [ ] todo\n\nAfter list.");
    expect(blocks.map((block) => block.type)).toEqual(["list", "paragraph"]);
    const list = blocks[0] as ListBlock;
    expect(list.items).toHaveLength(2);
  });

  it("does not treat thematic breaks as list items", () => {
    const blocks = parseReleaseNotes("- item\n\n* * *\n\nAfter.");
    expect(blocks.map((block) => block.type)).toEqual(["list", "rule", "paragraph"]);
  });

  it("preserves fenced code blocks verbatim", () => {
    const blocks = parseReleaseNotes(
      ["```text", "*not emphasis* <b>raw</b>", "line two", "```"].join("\n"),
    );
    expect(blocks).toEqual([
      {
        type: "code",
        language: "text",
        text: "*not emphasis* <b>raw</b>\nline two",
      },
    ]);
  });

  it("collects an unclosed fence until the end of input", () => {
    const blocks = parseReleaseNotes("```\ncode\nmore");
    expect(blocks).toEqual([{ type: "code", language: "", text: "code\nmore" }]);
  });

  it("parses blockquotes recursively", () => {
    const blocks = parseReleaseNotes("> quoted **bold**\n> second line");
    expect(blocks[0]).toMatchObject({ type: "blockquote" });
    const quote = blocks[0] as Extract<BlockNode, { type: "blockquote" }>;
    expect(quote.children).toHaveLength(1);
    const paragraph = quote.children[0] as ParagraphBlock;
    expect(paragraph.children).toContainEqual({
      type: "strong",
      children: [{ type: "text", text: "bold" }],
    });
  });

  it("parses GFM tables with alignment and inline formatting", () => {
    const blocks = parseReleaseNotes(
      [
        "| 平台 | 大小 | 备注 |",
        "| :--- | ---: | :---: |",
        "| Windows | **40 MB** | `x64` |",
        "| macOS | 12 MB | |",
      ].join("\n"),
    );
    expect(blocks).toHaveLength(1);
    const table = blocks[0] as TableBlock;
    expect(table.align).toEqual(["left", "right", "center"]);
    expect(table.header).toHaveLength(3);
    expect(table.rows).toHaveLength(2);
    expect(table.rows[0][1]).toEqual([
      { type: "strong", children: [{ type: "text", text: "40 MB" }] },
    ]);
    expect(table.rows[0][2]).toEqual([{ type: "code", text: "x64" }]);
  });

  it("does not split table cells on pipes inside inline code", () => {
    const blocks = parseReleaseNotes("| Expr | Note |\n| --- | --- |\n| `a|b` | ok |");
    const table = blocks[0] as TableBlock;
    expect(table.header).toHaveLength(2);
    expect(table.rows[0]).toHaveLength(2);
    expect(table.rows[0][0]).toEqual([{ type: "code", text: "a|b" }]);
  });

  it("returns no blocks for empty input", () => {
    expect(parseReleaseNotes("")).toEqual([]);
    expect(parseReleaseNotes("  \n\t\n")).toEqual([]);
  });
});

describe("inline parsing and safety", () => {
  it("parses emphasis, strong, strikethrough, code and escapes", () => {
    const children = (parseReleaseNotes("*em* **strong** ~~gone~~ `**code**` \\*literal\\*")[0] as ParagraphBlock)
      .children;
    expect(children).toEqual([
      { type: "emphasis", children: [{ type: "text", text: "em" }] },
      { type: "text", text: " " },
      { type: "strong", children: [{ type: "text", text: "strong" }] },
      { type: "text", text: " " },
      { type: "strike", children: [{ type: "text", text: "gone" }] },
      { type: "text", text: " " },
      { type: "code", text: "**code**" },
      { type: "text", text: " *literal*" },
    ]);
  });

  it("does not treat underscores inside snake_case identifiers as emphasis", () => {
    const children = (parseReleaseNotes("send_image_file stays plain")[0] as ParagraphBlock).children;
    expect(children).toEqual([{ type: "text", text: "send_image_file stays plain" }]);
  });

  it("renders raw HTML as plain text nodes", () => {
    const blocks = parseReleaseNotes('<img src=x onerror="alert(1)">\n\n<script>alert(1)</script>');
    expect(blocks).toHaveLength(2);
    expect(blocks[0]).toEqual({
      type: "paragraph",
      children: [{ type: "text", text: '<img src=x onerror="alert(1)">' }],
    });
    expect(blocks[1]).toEqual({
      type: "paragraph",
      children: [{ type: "text", text: "<script>alert(1)</script>" }],
    });
  });

  it("drops unsafe markdown link destinations but keeps the label", () => {
    const children = (
      parseReleaseNotes(
        "[click](javascript:alert(1)) [data](data:text/html,boom) [file](file:///etc/passwd) [ok](https://example.com/path?x=1&y=2)",
      )[0] as ParagraphBlock
    ).children;
    expect(children.filter((node) => node.type === "link")).toEqual([
      {
        type: "link",
        href: "https://example.com/path?x=1&y=2",
        children: [{ type: "text", text: "ok" }],
      },
    ]);
    expect(children[0]).toEqual({ type: "text", text: "click" });
    expect(children).toContainEqual({ type: "text", text: "data" });
    expect(children).toContainEqual({ type: "text", text: "file" });
  });

  it("supports angle autolinks and trims trailing punctuation on bare URLs", () => {
    const children = (
      parseReleaseNotes("See https://example.com/a. Also <https://example.com/b> and (https://example.com/c)")[0] as ParagraphBlock
    ).children;
    const links = children.filter(
      (node): node is Extract<InlineNode, { type: "link" }> => node.type === "link",
    );
    expect(links.map((link) => link.href)).toEqual([
      "https://example.com/a",
      "https://example.com/b",
      "https://example.com/c",
    ]);
    expect(children[children.length - 1]).toEqual({ type: "text", text: ")" });
  });

  it("keeps balanced parentheses inside bare URLs", () => {
    const children = (parseReleaseNotes("https://en.wikipedia.org/wiki/Foo_(bar)")[0] as ParagraphBlock)
      .children;
    expect(children).toEqual([
      {
        type: "link",
        href: "https://en.wikipedia.org/wiki/Foo_(bar)",
        children: [{ type: "text", text: "https://en.wikipedia.org/wiki/Foo_(bar)" }],
      },
    ]);
  });

  it("keeps markdown-looking content inside inline code literal", () => {
    const children = (parseReleaseNotes("`**not bold** [x](https://e.com)`")[0] as ParagraphBlock)
      .children;
    expect(children).toEqual([
      { type: "code", text: "**not bold** [x](https://e.com)" },
    ]);
  });

  it("turns single newlines inside paragraphs into break nodes", () => {
    const blocks = parseReleaseNotes("first line\nsecond line");
    expect(blocks[0]).toEqual({
      type: "paragraph",
      children: [
        { type: "text", text: "first line" },
        { type: "break" },
        { type: "text", text: "second line" },
      ],
    });
  });

  it("safeLinkHref only accepts http(s) URLs without whitespace", () => {
    expect(safeLinkHref("https://example.com/a?b=1")).toBe("https://example.com/a?b=1");
    expect(safeLinkHref("HTTP://example.com")).toBe("HTTP://example.com");
    expect(safeLinkHref("javascript:alert(1)")).toBeNull();
    expect(safeLinkHref("data:text/html,hi")).toBeNull();
    expect(safeLinkHref("ftp://example.com")).toBeNull();
    expect(safeLinkHref("//example.com")).toBeNull();
    expect(safeLinkHref("https://example.com/a b")).toBeNull();
    expect(safeLinkHref("https://example.com/\nfoo")).toBeNull();
    expect(safeLinkHref("")).toBeNull();
  });
});
