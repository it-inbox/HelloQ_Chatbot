// A small, safe Markdown renderer. It builds DOM nodes with createElement/textContent, so
// model output can never inject HTML or images, and it needs no third-party library.
// Supported: paragraphs, headings, bold, italic, inline code, code blocks, lists,
// block quotes, rules, and https/http/mailto links (plus bare https URLs).

const SAFE_PROTOCOLS = ["https:", "http:", "mailto:"];

export function isSafeUrl(value) {
  try {
    return SAFE_PROTOCOLS.includes(new URL(value).protocol);
  } catch {
    return false;
  }
}

const INLINE = /\*\*([^*]+?)\*\*|\*([^*\s][^*]*?)\*|`([^`]+?)`|\[([^\]]+)\]\(([^)\s]+)\)|(https?:\/\/[^\s<>()]+)/;

export function parseInline(text) {
  const nodes = [];
  let rest = text;
  while (rest) {
    const match = INLINE.exec(rest);
    if (!match) {
      nodes.push({ type: "text", value: rest });
      break;
    }
    if (match.index > 0) nodes.push({ type: "text", value: rest.slice(0, match.index) });

    if (match[1] !== undefined) {
      nodes.push({ type: "strong", children: parseInline(match[1]) });
    } else if (match[2] !== undefined) {
      nodes.push({ type: "em", children: parseInline(match[2]) });
    } else if (match[3] !== undefined) {
      nodes.push({ type: "code", value: match[3] });
    } else if (match[4] !== undefined) {
      if (isSafeUrl(match[5])) {
        nodes.push({ type: "link", href: match[5], children: parseInline(match[4]) });
      } else {
        nodes.push({ type: "text", value: match[4] });
      }
    } else {
      let url = match[6];
      const trailing = url.match(/[.,;:!?]+$/);
      if (trailing) url = url.slice(0, -trailing[0].length);
      nodes.push({ type: "link", href: url, children: [{ type: "text", value: url }] });
      if (trailing) nodes.push({ type: "text", value: trailing[0] });
    }
    rest = rest.slice(match.index + match[0].length);
  }
  return nodes;
}

const BULLET = /^\s*[-*+]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
const HEADING = /^\s{0,3}(#{1,4})\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_DIVIDER = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/;
const MAX_TABLE_COLUMNS = 8;

function splitRow(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function isTableStart(lines, i) {
  return TABLE_ROW.test(lines[i]) && i + 1 < lines.length && TABLE_DIVIDER.test(lines[i + 1]);
}

export function parseMarkdown(source) {
  const lines = String(source ?? "").replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) { i += 1; continue; }

    if (line.trimStart().startsWith("```")) {
      const code = [];
      i += 1;
      while (i < lines.length && !lines[i].trimStart().startsWith("```")) code.push(lines[i++]);
      i += 1;
      blocks.push({ type: "code", value: code.join("\n") });
      continue;
    }

    if (isTableStart(lines, i)) {
      const header = splitRow(lines[i]).slice(0, MAX_TABLE_COLUMNS);
      const rows = [];
      i += 2;
      while (i < lines.length && TABLE_ROW.test(lines[i])) {
        rows.push(splitRow(lines[i]).slice(0, header.length));
        i += 1;
      }
      blocks.push({
        type: "table",
        header: header.map(parseInline),
        rows: rows.map((row) => row.map(parseInline)),
      });
      continue;
    }

    const heading = HEADING.exec(line);
    if (heading) {
      blocks.push({ type: "heading", level: heading[1].length, children: parseInline(heading[2]) });
      i += 1;
      continue;
    }

    if (RULE.test(line)) { blocks.push({ type: "rule" }); i += 1; continue; }

    const listPattern = BULLET.test(line) ? BULLET : NUMBERED.test(line) ? NUMBERED : null;
    if (listPattern) {
      const items = [];
      while (i < lines.length && listPattern.test(lines[i])) {
        items.push(parseInline(listPattern.exec(lines[i])[1]));
        i += 1;
      }
      blocks.push({ type: "list", ordered: listPattern === NUMBERED, items });
      continue;
    }

    if (line.trimStart().startsWith(">")) {
      const quote = [];
      while (i < lines.length && lines[i].trimStart().startsWith(">")) {
        quote.push(lines[i].replace(/^\s*>\s?/, ""));
        i += 1;
      }
      blocks.push({ type: "quote", children: parseInline(quote.join("\n")) });
      continue;
    }

    const paragraph = [];
    while (
      i < lines.length && lines[i].trim() &&
      !HEADING.test(lines[i]) && !BULLET.test(lines[i]) && !NUMBERED.test(lines[i]) &&
      !lines[i].trimStart().startsWith("```") && !lines[i].trimStart().startsWith(">") &&
      !isTableStart(lines, i)
    ) {
      paragraph.push(lines[i]);
      i += 1;
    }
    blocks.push({ type: "paragraph", lines: paragraph.map(parseInline) });
  }
  return blocks;
}

function appendInline(doc, parent, nodes) {
  for (const node of nodes) {
    if (node.type === "text") {
      parent.append(doc.createTextNode(node.value));
    } else if (node.type === "code") {
      const el = doc.createElement("code");
      el.textContent = node.value;
      parent.append(el);
    } else if (node.type === "link") {
      const el = doc.createElement("a");
      el.href = node.href;
      el.target = "_blank";
      el.rel = "noopener noreferrer";
      appendInline(doc, el, node.children);
      parent.append(el);
    } else {
      const el = doc.createElement(node.type === "strong" ? "strong" : "em");
      appendInline(doc, el, node.children);
      parent.append(el);
    }
  }
}

export function renderMarkdown(container, source, doc = document) {
  container.replaceChildren();
  for (const block of parseMarkdown(source)) {
    let el;
    switch (block.type) {
      case "heading":
        el = doc.createElement(`h${Math.min(block.level + 1, 4)}`);
        appendInline(doc, el, block.children);
        break;
      case "list":
        el = doc.createElement(block.ordered ? "ol" : "ul");
        for (const item of block.items) {
          const li = doc.createElement("li");
          appendInline(doc, li, item);
          el.append(li);
        }
        break;
      case "code": {
        el = doc.createElement("pre");
        const code = doc.createElement("code");
        code.textContent = block.value;
        el.append(code);
        break;
      }
      case "quote":
        el = doc.createElement("blockquote");
        appendInline(doc, el, block.children);
        break;
      case "rule":
        el = doc.createElement("hr");
        break;
      case "table": {
        const table = doc.createElement("table");
        const head = doc.createElement("thead");
        const headRow = doc.createElement("tr");
        for (const cell of block.header) {
          const th = doc.createElement("th");
          appendInline(doc, th, cell);
          headRow.append(th);
        }
        head.append(headRow);
        const body = doc.createElement("tbody");
        for (const row of block.rows) {
          const tr = doc.createElement("tr");
          for (let c = 0; c < block.header.length; c += 1) {
            const td = doc.createElement("td");
            appendInline(doc, td, row[c] || []);
            tr.append(td);
          }
          body.append(tr);
        }
        table.append(head, body);
        el = doc.createElement("div"); // scrolls sideways when the table is wider than the bubble
        el.className = "table-wrap";
        el.append(table);
        break;
      }
      default:
        el = doc.createElement("p");
        block.lines.forEach((nodes, index) => {
          if (index > 0) el.append(doc.createElement("br"));
          appendInline(doc, el, nodes);
        });
    }
    container.append(el);
  }
}
