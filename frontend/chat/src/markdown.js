// Safe Markdown parser shared by the dashboard and the website chat. Produces a plain tree; React renders it,
// so model output can never inject HTML or images. Supported: paragraphs, headings, bold,
// italic, inline code, code blocks, lists, tables, quotes, rules, and https/http/mailto links.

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
