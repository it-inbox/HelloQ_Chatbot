import { Fragment, useMemo } from "react";

import { parseMarkdown } from "./markdown.js";

function Inline({ nodes }) {
  return nodes.map((node, i) => {
    switch (node.type) {
      case "text":
        return <Fragment key={i}>{node.value}</Fragment>;
      case "code":
        return <code key={i}>{node.value}</code>;
      case "strong":
        return (
          <strong key={i}>
            <Inline nodes={node.children} />
          </strong>
        );
      case "em":
        return (
          <em key={i}>
            <Inline nodes={node.children} />
          </em>
        );
      case "link":
        return (
          <a key={i} href={node.href} target="_blank" rel="noopener noreferrer">
            <Inline nodes={node.children} />
          </a>
        );
      default:
        return null;
    }
  });
}

function Block({ block }) {
  switch (block.type) {
    case "heading": {
      const Tag = `h${Math.min(block.level + 1, 4)}`;
      return (
        <Tag>
          <Inline nodes={block.children} />
        </Tag>
      );
    }
    case "list": {
      const Tag = block.ordered ? "ol" : "ul";
      return (
        <Tag>
          {block.items.map((item, j) => (
            <li key={j}>
              <Inline nodes={item} />
            </li>
          ))}
        </Tag>
      );
    }
    case "code":
      return (
        <pre>
          <code>{block.value}</code>
        </pre>
      );
    case "quote":
      return (
        <blockquote>
          <Inline nodes={block.children} />
        </blockquote>
      );
    case "rule":
      return <hr />;
    case "table":
      return (
        <div className="hq-table">
        <table>
          <thead>
            <tr>
              {block.header.map((cell, c) => (
                <th key={c}>
                  <Inline nodes={cell} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, r) => (
              <tr key={r}>
                {block.header.map((_, c) => (
                  <td key={c}>
                    <Inline nodes={row[c] || []} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      );
    default:
      return (
        <p>
          {block.lines.map((nodes, j) => (
            <Fragment key={j}>
              {j > 0 && <br />}
              <Inline nodes={nodes} />
            </Fragment>
          ))}
        </p>
      );
  }
}

/** Renders model output as React elements. Never uses innerHTML, never renders images. */
export default function Markdown({ text }) {
  const blocks = useMemo(() => parseMarkdown(text), [text]);
  return (
    <div className="hq-md">
      {blocks.map((block, i) => (
        <Block key={i} block={block} />
      ))}
    </div>
  );
}
