import { Fragment, useMemo } from "react";

import { parseMarkdown } from "../lib/markdown.js";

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

/** Renders model output as React elements. Never uses innerHTML, never renders images. */
export default function Markdown({ text }) {
  const blocks = useMemo(() => parseMarkdown(text), [text]);
  return blocks.map((block, i) => {
    switch (block.type) {
      case "heading": {
        const Tag = `h${Math.min(block.level + 2, 5)}`;
        return (
          <Tag key={i}>
            <Inline nodes={block.children} />
          </Tag>
        );
      }
      case "list": {
        const Tag = block.ordered ? "ol" : "ul";
        return (
          <Tag key={i}>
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
          <pre key={i}>
            <code>{block.value}</code>
          </pre>
        );
      case "quote":
        return (
          <blockquote key={i}>
            <Inline nodes={block.children} />
          </blockquote>
        );
      case "rule":
        return <hr key={i} />;
      default:
        return (
          <p key={i}>
            {block.lines.map((nodes, j) => (
              <Fragment key={j}>
                {j > 0 && <br />}
                <Inline nodes={nodes} />
              </Fragment>
            ))}
          </p>
        );
    }
  });
}
