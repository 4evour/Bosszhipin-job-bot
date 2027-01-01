/** 安全渲染 release notes：markdown → AST → React 节点，全程不用 innerHTML。 */
import { Fragment, useMemo, type CSSProperties, type ReactNode } from "react";
import {
  extractChangelog,
  parseReleaseNotes,
  type BlockNode,
  type InlineNode,
} from "../lib/releaseNotes";

export default function ReleaseNotes({
  markdown,
  emptyText,
}: {
  markdown: string;
  emptyText: string;
}) {
  const blocks = useMemo(
    () => parseReleaseNotes(extractChangelog(markdown)),
    [markdown],
  );
  if (blocks.length === 0) {
    return <p className="release-notes-empty">{emptyText}</p>;
  }
  return <div className="release-notes">{blocks.map((block, index) => renderBlock(block, index))}</div>;
}

function alignStyle(align: "left" | "center" | "right" | null): CSSProperties | undefined {
  return align ? { textAlign: align } : undefined;
}

function renderListItemBlocks(blocks: BlockNode[]): ReactNode {
  if (blocks.length === 1 && blocks[0].type === "paragraph") {
    return renderInline(blocks[0].children);
  }
  return blocks.map((block, index) => renderBlock(block, index));
}

function renderBlock(block: BlockNode, index: number): ReactNode {
  switch (block.type) {
    case "heading":
      return (
        <h3 key={index} className={`release-heading release-heading-${block.level}`}>
          <span className="release-heading-marker" aria-hidden="true">
            {"#".repeat(block.level)}
          </span>
          <span className="release-heading-text">{renderInline(block.children)}</span>
        </h3>
      );
    case "paragraph":
      return (
        <p key={index} className="release-paragraph">
          {renderInline(block.children)}
        </p>
      );
    case "list": {
      const items = block.items.map((item, itemIndex) => (
        <li key={itemIndex} className="release-list-item">
          {renderListItemBlocks(item.blocks)}
        </li>
      ));
      return block.ordered ? (
        <ol
          key={index}
          className="release-list release-list-ordered"
          start={block.start !== 1 ? block.start : undefined}
        >
          {items}
        </ol>
      ) : (
        <ul key={index} className="release-list">
          {items}
        </ul>
      );
    }
    case "code":
      return (
        <pre key={index} className="release-code">
          <code>{block.text}</code>
        </pre>
      );
    case "blockquote":
      return (
        <blockquote key={index} className="release-quote">
          {block.children.map((child, childIndex) => renderBlock(child, childIndex))}
        </blockquote>
      );
    case "rule":
      return <hr key={index} className="release-rule" />;
    case "table":
      return (
        <div key={index} className="release-table-wrap">
          <table className="release-table">
            <thead>
              <tr>
                {block.header.map((cell, cellIndex) => (
                  <th key={cellIndex} style={alignStyle(block.align[cellIndex] ?? null)}>
                    {renderInline(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, cellIndex) => (
                    <td key={cellIndex} style={alignStyle(block.align[cellIndex] ?? null)}>
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

function renderInline(nodes: InlineNode[]): ReactNode {
  return nodes.map((node, index) => {
    switch (node.type) {
      case "text":
        return <Fragment key={index}>{node.text}</Fragment>;
      case "break":
        return <br key={index} />;
      case "strong":
        return (
          <strong key={index} className="release-strong">
            {renderInline(node.children)}
          </strong>
        );
      case "emphasis":
        return (
          <em key={index} className="release-emphasis">
            {renderInline(node.children)}
          </em>
        );
      case "strike":
        return (
          <del key={index} className="release-strike">
            {renderInline(node.children)}
          </del>
        );
      case "code":
        return (
          <code key={index} className="release-inline-code">
            {node.text}
          </code>
        );
      case "link": {
        // Tauri WebView 未接 opener 插件时，<a target="_blank"> 可能把整个应用导航走
        // 或无法打开；这里只展示不可点击的文字（title 保留链接地址方便复制/查看）。
        // 解析阶段已过滤非 http(s) 链接，危险 URL 不会进入 title。
        return (
          <span key={index} className="release-link" title={node.href}>
            {renderInline(node.children)}
          </span>
        );
      }
    }
  });
}
