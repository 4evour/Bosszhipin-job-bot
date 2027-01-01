/** Release notes（GitHub 生成的 markdown 变更说明）解析与清理。
 *
 * 这里只产出纯数据 AST，不拼接任何 HTML 字符串。React 组件逐节点渲染，
 * 因此更新说明里的原始 HTML / 危险链接不会被执行；所有函数都是纯函数，可单测。
 */

export type InlineNode =
  | { type: "text"; text: string }
  | { type: "strong"; children: InlineNode[] }
  | { type: "emphasis"; children: InlineNode[] }
  | { type: "strike"; children: InlineNode[] }
  | { type: "code"; text: string }
  | { type: "link"; href: string; children: InlineNode[] }
  | { type: "break" };

export type ListItemNode = {
  blocks: BlockNode[];
};

export type TableAlign = "left" | "center" | "right" | null;

export type BlockNode =
  | { type: "heading"; level: 1 | 2 | 3 | 4 | 5 | 6; children: InlineNode[] }
  | { type: "paragraph"; children: InlineNode[] }
  | { type: "list"; ordered: boolean; start: number; items: ListItemNode[] }
  | { type: "code"; language: string; text: string }
  | { type: "blockquote"; children: BlockNode[] }
  | { type: "rule" }
  | { type: "table"; align: TableAlign[]; header: InlineNode[][]; rows: InlineNode[][][] };

// ---------- changelog extraction ----------

const INSTALL_SECTION_RE =
  /^ {0,3}##[ \t]+(?:安装包|安装说明|Installation|Downloads?)[ \t]*$/im;
const THEMATIC_BREAK_RE = /^ {0,3}(?:-{3,}|\*{3,}|_{3,})[ \t]*$/m;
const CHANGELOG_HEADING_RE =
  /^ {0,3}##[ \t]+(?:What['’]s Changed|更新内容|变更说明|更新日志|Changelog|Release [Nn]otes)(?:[ \t].*)?$/im;

/**
 * 更新源里的 notes 可能只是 GitHub 自动生成的变更说明，也可能是完整 Release 正文
 * （固定安装说明 + 安装包表格 + SHA-256 + 末尾变更说明）。完整正文会先裁掉前面
 * 与「更新内容」无关的安装/校验段落；只包含变更说明时原样返回。
 */
export function extractChangelog(markdown: string): string {
  const text = (typeof markdown === "string" ? markdown : "").replace(/\r\n?/g, "\n").trim();
  if (!text) return "";
  const install = INSTALL_SECTION_RE.exec(text);
  if (!install) return text;
  const rest = text.slice(install.index + install[0].length);
  // 固定模板用一条 --- 分隔安装说明与自动生成的变更说明。
  const rule = THEMATIC_BREAK_RE.exec(rest);
  if (rule) {
    return rest.slice(rule.index + rule[0].length).trim();
  }
  // 模板结构变化时的兜底：从变更说明标题开始截取。
  const changelog = CHANGELOG_HEADING_RE.exec(rest);
  if (changelog) return rest.slice(changelog.index).trim();
  return text;
}

// ---------- block parsing ----------

type Fence = {
  char: string;
  length: number;
  info: string;
};

type ListMarker = {
  indent: number;
  ordered: boolean;
  start: number;
  content: string;
  contentIndent: number;
};

const RULE_RE = /^ {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$/;
const HEADING_RE = /^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$/;
const QUOTE_RE = /^ {0,3}> ?(.*)$/;
const LIST_ITEM_RE = /^([ \t]*)([-+*]|\d{1,9}[.)])(?:([ \t]+)(.*)|[ \t]*)$/;
const TABLE_DELIMITER_CELL_RE = /^:?-{1,}:?$/;

function isBlank(line: string): boolean {
  return /^[ \t]*$/.test(line);
}

function countIndent(line: string): number {
  const match = /^[ \t]*/.exec(line);
  return match ? match[0].length : 0;
}

function matchFence(line: string): Fence | null {
  const match = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line);
  if (!match) return null;
  const marker = match[1];
  const info = match[2].trim();
  if (marker[0] === "`" && info.includes("`")) return null;
  return { char: marker[0], length: marker.length, info };
}

function isFenceClose(line: string, fence: Fence): boolean {
  const match = /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(line);
  return (
    !!match &&
    match[1][0] === fence.char &&
    match[1].length >= fence.length
  );
}

function matchHeading(line: string): Extract<BlockNode, { type: "heading" }> | null {
  const match = HEADING_RE.exec(line);
  if (!match) return null;
  const level = match[1].length as 1 | 2 | 3 | 4 | 5 | 6;
  const text = (match[2] ?? "").replace(/[ \t]+#+[ \t]*$/, "").trim();
  return { type: "heading", level, children: parseInline(text) };
}

function matchListItem(line: string): ListMarker | null {
  // 分隔线（--- / * * *）优先按 rule 处理，不能被当成列表项。
  if (RULE_RE.test(line)) return null;
  const match = LIST_ITEM_RE.exec(line);
  if (!match) return null;
  const indent = match[1].length;
  const marker = match[2];
  const spaces = match[3]?.length ?? 0;
  const ordered = /\d/.test(marker[0]);
  const start = ordered ? Number.parseInt(marker, 10) : 1;
  return {
    indent,
    ordered,
    start: Number.isFinite(start) ? start : 1,
    content: match[4] ?? "",
    contentIndent: indent + marker.length + (spaces > 0 ? spaces : 1),
  };
}

function splitTableRow(line: string): string[] {
  let row = line.trim();
  if (row.startsWith("|")) row = row.slice(1);
  if (row.endsWith("|") && !row.endsWith("\\|")) row = row.slice(0, -1);
  const cells: string[] = [];
  let current = "";
  let codeTicks = 0;
  for (let i = 0; i < row.length; i += 1) {
    const ch = row[i];
    if (ch === "\\" && row[i + 1] === "|") {
      current += "|";
      i += 1;
      continue;
    }
    if (ch === "`") {
      let run = 0;
      while (row[i + run] === "`") run += 1;
      const ticks = row.slice(i, i + run);
      current += ticks;
      if (codeTicks === 0) codeTicks = run;
      else if (codeTicks === run) codeTicks = 0;
      i += run - 1;
      continue;
    }
    if (ch === "|" && codeTicks === 0) {
      cells.push(current.trim());
      current = "";
      continue;
    }
    current += ch;
  }
  cells.push(current.trim());
  return cells;
}

function parseTableDelimiter(line: string): TableAlign[] | null {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return null;
  const cells = splitTableRow(trimmed);
  if (cells.length === 0) return null;
  const align: TableAlign[] = [];
  for (const raw of cells) {
    const cell = raw.trim();
    if (!TABLE_DELIMITER_CELL_RE.test(cell)) return null;
    const left = cell.startsWith(":");
    const right = cell.endsWith(":");
    align.push(left && right ? "center" : right ? "right" : left ? "left" : null);
  }
  return align;
}

function isTableStart(lines: string[], index: number, end: number): boolean {
  if (index + 1 >= end) return false;
  const header = lines[index];
  const delimiter = lines[index + 1];
  if (!header.includes("|") || !delimiter.includes("|")) return false;
  if (!parseTableDelimiter(delimiter)) return false;
  if (
    matchFence(header) ||
    HEADING_RE.test(header) ||
    RULE_RE.test(header) ||
    QUOTE_RE.test(header) ||
    matchListItem(header)
  ) {
    return false;
  }
  return true;
}

function startsNewBlock(lines: string[], index: number, end: number): boolean {
  const line = lines[index];
  if (isBlank(line)) return true;
  if (matchFence(line)) return true;
  if (HEADING_RE.test(line)) return true;
  if (RULE_RE.test(line)) return true;
  if (QUOTE_RE.test(line)) return true;
  if (matchListItem(line)) return true;
  if (isTableStart(lines, index, end)) return true;
  return false;
}

function parseTable(
  lines: string[],
  start: number,
  end: number,
): { node: Extract<BlockNode, { type: "table" }>; next: number } {
  const align = parseTableDelimiter(lines[start + 1]) ?? [];
  const columnCount = align.length;
  const headerCells = splitTableRow(lines[start]);
  const header = Array.from({ length: columnCount }, (_, index) =>
    parseInline(headerCells[index] ?? ""),
  );
  const rows: InlineNode[][][] = [];
  let index = start + 2;
  while (index < end) {
    const line = lines[index];
    if (isBlank(line) || !line.includes("|")) break;
    if (
      matchFence(line) ||
      HEADING_RE.test(line) ||
      RULE_RE.test(line) ||
      QUOTE_RE.test(line) ||
      matchListItem(line)
    ) {
      break;
    }
    const cells = splitTableRow(line);
    rows.push(
      Array.from({ length: columnCount }, (_, cellIndex) =>
        parseInline(cells[cellIndex] ?? ""),
      ),
    );
    index += 1;
  }
  return {
    node: { type: "table", align, header, rows },
    next: index,
  };
}

function parseList(
  lines: string[],
  start: number,
  end: number,
  first: ListMarker,
): { node: Extract<BlockNode, { type: "list" }>; next: number } {
  const items: ListItemNode[] = [];
  let index = start;
  while (index < end) {
    const marker = matchListItem(lines[index]);
    if (!marker || marker.indent !== first.indent || marker.ordered !== first.ordered) break;
    const itemLines: string[] = [marker.content];
    index += 1;
    while (index < end) {
      const line = lines[index];
      if (isBlank(line)) {
        let next = index + 1;
        while (next < end && isBlank(lines[next])) next += 1;
        if (next >= end) {
          index = next;
          break;
        }
        // 空行后若仍是缩进内容，则属于当前列表项（可能是第二段或嵌套列表）。
        if (countIndent(lines[next]) > first.indent) {
          itemLines.push("");
          index += 1;
          continue;
        }
        index = next;
        break;
      }
      const nextMarker = matchListItem(line);
      if (nextMarker && nextMarker.indent <= first.indent) break;
      const indent = countIndent(line);
      if (indent > first.indent) {
        const strip = Math.min(marker.contentIndent, indent);
        itemLines.push(line.slice(strip));
        index += 1;
        continue;
      }
      // 列表项的惰性续行：普通文本归入当前列表项；新块则交给外层解析。
      if (!startsNewBlock(lines, index, end)) {
        itemLines.push(line.trim());
        index += 1;
        continue;
      }
      break;
    }
    items.push({ blocks: parseBlocks(itemLines, 0, itemLines.length) });
  }
  return {
    node: { type: "list", ordered: first.ordered, start: first.start, items },
    next: index,
  };
}

function parseBlocks(lines: string[], start: number, end: number): BlockNode[] {
  const blocks: BlockNode[] = [];
  let index = start;
  while (index < end) {
    const line = lines[index];
    if (isBlank(line)) {
      index += 1;
      continue;
    }
    const fence = matchFence(line);
    if (fence) {
      const codeLines: string[] = [];
      let next = index + 1;
      while (next < end && !isFenceClose(lines[next], fence)) {
        codeLines.push(lines[next]);
        next += 1;
      }
      if (next < end) next += 1;
      blocks.push({
        type: "code",
        language: fence.info.split(/\s+/)[0] ?? "",
        text: codeLines.join("\n"),
      });
      index = next;
      continue;
    }
    const heading = matchHeading(line);
    if (heading) {
      blocks.push(heading);
      index += 1;
      continue;
    }
    if (RULE_RE.test(line)) {
      blocks.push({ type: "rule" });
      index += 1;
      continue;
    }
    if (QUOTE_RE.test(line)) {
      const quoteLines: string[] = [];
      while (index < end) {
        const match = QUOTE_RE.exec(lines[index]);
        if (!match) break;
        quoteLines.push(match[1]);
        index += 1;
      }
      blocks.push({ type: "blockquote", children: parseBlocks(quoteLines, 0, quoteLines.length) });
      continue;
    }
    if (isTableStart(lines, index, end)) {
      const table = parseTable(lines, index, end);
      blocks.push(table.node);
      index = table.next;
      continue;
    }
    const item = matchListItem(line);
    if (item) {
      const list = parseList(lines, index, end, item);
      blocks.push(list.node);
      index = list.next;
      continue;
    }
    const paragraphStart = index;
    while (index < end) {
      if (isBlank(lines[index])) break;
      if (index > paragraphStart && startsNewBlock(lines, index, end)) break;
      index += 1;
    }
    const text = lines
      .slice(paragraphStart, index)
      .map((part) => part.trim())
      .join("\n");
    if (text) {
      blocks.push({ type: "paragraph", children: parseInline(text) });
    }
  }
  return blocks;
}

/** 把 markdown 文本解析为块级 AST；空输入返回空数组。 */
export function parseReleaseNotes(markdown: string): BlockNode[] {
  const source = (typeof markdown === "string" ? markdown : "")
    .replace(/\r\n?/g, "\n")
    .replace(/\t/g, "    ");
  if (!source.trim()) return [];
  const lines = source.split("\n");
  return parseBlocks(lines, 0, lines.length);
}

// ---------- inline parsing ----------

const ESCAPABLE_RE = /[\\`*_{}\[\]()#+\-.!~|>]/;
const SAFE_LINK_RE = /^https?:\/\//i;

/** 只接受 http(s) 链接；拒绝 javascript:/data:/file: 以及含空白或控制字符的 URL。 */
export function safeLinkHref(raw: string): string | null {
  const href = (typeof raw === "string" ? raw : "").trim();
  if (!href || !SAFE_LINK_RE.test(href)) return null;
  if (/[\u0000-\u001f\u007f\s]/.test(href)) return null;
  return href;
}

function runLength(source: string, start: number, char: string): number {
  let run = 0;
  while (source[start + run] === char) run += 1;
  return run;
}

function findClosingTicks(source: string, from: number, length: number): number {
  let index = from;
  while (index < source.length) {
    if (source[index] === "`") {
      const run = runLength(source, index, "`");
      if (run === length) return index;
      index += run;
      continue;
    }
    index += 1;
  }
  return -1;
}

function findClosingDelimiter(
  source: string,
  from: number,
  marker: string,
  length: number,
): number {
  let index = from;
  while (index < source.length) {
    if (source[index] === "\\") {
      index += 2;
      continue;
    }
    if (source[index] === "`") {
      const run = runLength(source, index, "`");
      const close = findClosingTicks(source, index + run, run);
      index = close === -1 ? index + run : close + run;
      continue;
    }
    if (source[index] === marker) {
      const run = runLength(source, index, marker);
      if (run === length) return index;
      index += run;
      continue;
    }
    index += 1;
  }
  return -1;
}

function isEmphasisContent(text: string): boolean {
  return text.length > 0 && !/^\s/.test(text) && !/\s$/.test(text);
}

function findClosingBracket(source: string, open: number): number {
  let depth = 0;
  let index = open;
  while (index < source.length) {
    const ch = source[index];
    if (ch === "\\") {
      index += 2;
      continue;
    }
    if (ch === "`") {
      const run = runLength(source, index, "`");
      const close = findClosingTicks(source, index + run, run);
      if (close !== -1) {
        index = close + run;
        continue;
      }
      index += run;
      continue;
    }
    if (ch === "[") {
      depth += 1;
      index += 1;
      continue;
    }
    if (ch === "]") {
      depth -= 1;
      if (depth === 0) return index;
      index += 1;
      continue;
    }
    index += 1;
  }
  return -1;
}

function findClosingParen(source: string, open: number): number {
  let depth = 0;
  let index = open;
  while (index < source.length) {
    const ch = source[index];
    if (ch === "\\") {
      index += 2;
      continue;
    }
    if (ch === "\n") return -1;
    if (ch === "(") depth += 1;
    if (ch === ")") {
      depth -= 1;
      if (depth === 0) return index;
    }
    index += 1;
  }
  return -1;
}

function parseLinkDestination(raw: string): string | null {
  const rest = raw.trim();
  if (!rest) return null;
  if (rest.startsWith("<")) {
    const end = rest.indexOf(">");
    if (end <= 0) return null;
    return safeLinkHref(rest.slice(1, end));
  }
  const token = rest.split(/\s+/)[0] ?? "";
  return safeLinkHref(token);
}

function parseLink(
  source: string,
  bracketIndex: number,
): { label: string; href: string | null; next: number } | null {
  if (source[bracketIndex] !== "[") return null;
  const close = findClosingBracket(source, bracketIndex);
  if (close === -1 || source[close + 1] !== "(") return null;
  const parenClose = findClosingParen(source, close + 1);
  if (parenClose === -1) return null;
  const label = source.slice(bracketIndex + 1, close);
  const rawDestination = source.slice(close + 2, parenClose);
  return {
    label,
    href: parseLinkDestination(rawDestination),
    next: parenClose + 1,
  };
}

function countChar(text: string, char: string): number {
  let count = 0;
  for (const current of text) {
    if (current === char) count += 1;
  }
  return count;
}

function matchBareUrl(source: string, start: number): { href: string; end: number } | null {
  const match = /^https?:\/\/[^\s<>"']+/i.exec(source.slice(start));
  if (!match) return null;
  let url = match[0];
  const trimTrailing = (chars: string) => {
    while (url.length > 0 && chars.includes(url[url.length - 1])) {
      url = url.slice(0, -1);
    }
  };
  trimTrailing(".,;:!?，。；：！？、");
  const closingPairs: [string, string][] = [
    [")", "("],
    ["]", "["],
    ["}", "{"],
    ["）", "（"],
    ["】", "【"],
    ["」", "「"],
    ["』", "『"],
    ["》", "《"],
  ];
  let changed = true;
  while (changed) {
    changed = false;
    for (const [close, open] of closingPairs) {
      if (url.endsWith(close) && countChar(url, open) < countChar(url, close)) {
        url = url.slice(0, -1);
        changed = true;
      }
    }
    trimTrailing(".,;:!?，。；：！？、");
  }
  const href = safeLinkHref(url);
  if (!href || href.length <= "https://".length) return null;
  return { href, end: start + href.length };
}

function isBareUrlStart(source: string, index: number): boolean {
  const prev = index > 0 ? source[index - 1] : "";
  if (!prev) return true;
  return !/[A-Za-z0-9_./@-]/.test(prev);
}

function parseEmphasis(
  source: string,
  start: number,
  marker: "*" | "_" | "~",
): { node: InlineNode; next: number } | null {
  const run = runLength(source, start, marker);
  if (marker === "~") {
    if (run < 2) return null;
    const innerStart = start + 2;
    const close = findClosingDelimiter(source, innerStart, "~", 2);
    if (close === -1) return null;
    const inner = source.slice(innerStart, close);
    if (!isEmphasisContent(inner)) return null;
    return { node: { type: "strike", children: parseInline(inner) }, next: close + 2 };
  }
  const prev = start > 0 ? source[start - 1] : "";
  if (marker === "_" && prev && /[A-Za-z0-9]/.test(prev)) return null;
  if (run >= 2) {
    const innerStart = start + 2;
    const close = findClosingDelimiter(source, innerStart, marker, 2);
    if (close !== -1) {
      const inner = source.slice(innerStart, close);
      const after = source[close + 2] ?? "";
      const underscoreBlocked = marker === "_" && /[A-Za-z0-9]/.test(after);
      if (isEmphasisContent(inner) && !underscoreBlocked) {
        return { node: { type: "strong", children: parseInline(inner) }, next: close + 2 };
      }
    }
  }
  if (run >= 1) {
    const innerStart = start + 1;
    const close = findClosingDelimiter(source, innerStart, marker, 1);
    if (close !== -1) {
      const inner = source.slice(innerStart, close);
      const after = source[close + 1] ?? "";
      const underscoreBlocked = marker === "_" && /[A-Za-z0-9]/.test(after);
      if (isEmphasisContent(inner) && !underscoreBlocked) {
        return { node: { type: "emphasis", children: parseInline(inner) }, next: close + 1 };
      }
    }
  }
  return null;
}

/** 解析行内 markdown（粗体、斜体、删除线、行内代码、链接、自动链接、换行）。 */
export function parseInline(source: string): InlineNode[] {
  const nodes: InlineNode[] = [];
  let buffer = "";
  let index = 0;
  const flush = () => {
    if (buffer) {
      nodes.push({ type: "text", text: buffer });
      buffer = "";
    }
  };
  while (index < source.length) {
    const ch = source[index];
    if (ch === "\\" && index + 1 < source.length && ESCAPABLE_RE.test(source[index + 1])) {
      buffer += source[index + 1];
      index += 2;
      continue;
    }
    if (ch === "\n") {
      flush();
      nodes.push({ type: "break" });
      index += 1;
      continue;
    }
    if (ch === "`") {
      const run = runLength(source, index, "`");
      const close = findClosingTicks(source, index + run, run);
      if (close !== -1) {
        flush();
        let code = source.slice(index + run, close).replace(/\n/g, " ");
        if (code.length >= 2 && code.startsWith(" ") && code.endsWith(" ") && /[^ ]/.test(code)) {
          code = code.slice(1, -1);
        }
        nodes.push({ type: "code", text: code });
        index = close + run;
        continue;
      }
      buffer += source.slice(index, index + run);
      index += run;
      continue;
    }
    if (ch === "<") {
      const match = /^<((?:https?:\/\/)[^\s<>]+)>/i.exec(source.slice(index));
      if (match) {
        const href = safeLinkHref(match[1]);
        if (href) {
          flush();
          nodes.push({
            type: "link",
            href,
            children: [{ type: "text", text: match[1] }],
          });
          index += match[0].length;
          continue;
        }
      }
    }
    if (ch === "!" && source[index + 1] === "[") {
      const parsed = parseLink(source, index + 1);
      if (parsed) {
        flush();
        const children = parseInline(parsed.label);
        if (parsed.href) {
          nodes.push({ type: "link", href: parsed.href, children });
        } else {
          nodes.push(...children);
        }
        index = parsed.next;
        continue;
      }
    }
    if (ch === "[") {
      const parsed = parseLink(source, index);
      if (parsed) {
        flush();
        const children = parseInline(parsed.label);
        if (parsed.href) {
          nodes.push({ type: "link", href: parsed.href, children });
        } else {
          nodes.push(...children);
        }
        index = parsed.next;
        continue;
      }
    }
    if (ch === "*" || ch === "_" || ch === "~") {
      const parsed = parseEmphasis(source, index, ch);
      if (parsed) {
        flush();
        nodes.push(parsed.node);
        index = parsed.next;
        continue;
      }
    }
    if ((ch === "h" || ch === "H") && isBareUrlStart(source, index)) {
      const parsed = matchBareUrl(source, index);
      if (parsed) {
        flush();
        nodes.push({
          type: "link",
          href: parsed.href,
          children: [{ type: "text", text: parsed.href }],
        });
        index = parsed.end;
        continue;
      }
    }
    buffer += ch;
    index += 1;
  }
  flush();
  return nodes;
}
