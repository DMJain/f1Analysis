import { Icons } from "@f1/ui";
import s from "./Markdown.module.css";

// shortcut: a small renderer for the framework doc (headings, paragraphs, lists, tables, links, bold, italics, code); swap for a Markdown library if the doc grows nesting.
export const slug = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

const LINK = /^\[([^\]]+)\]\(([^)\s]+)\)$/;

function inline(text: string): React.ReactNode[] {
  return text.split(/(\[[^\]]+\]\([^)\s]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g).map((part, i) => {
    const link = part.match(LINK);
    // only web links render as anchors; anything else (javascript:, data:) stays as plain text
    if (link) return /^https?:\/\//.test(link[2]) ? <a key={i} href={link[2]} rel="noopener noreferrer">{link[1]}</a> : link[1];
    return part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={i}>{part.slice(2, -2)}</strong>
      : part.startsWith("`") && part.endsWith("`") && part.length > 2 ? <code key={i}>{part.slice(1, -1)}</code>
        : part.startsWith("*") && part.endsWith("*") && part.length > 2 ? <em key={i}>{part.slice(1, -1)}</em>
          : part;
  });
}

const cells = (row: string) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export type Block =
  | { kind: "h"; level: number; text: string }
  | { kind: "p"; text: string }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] }
  | { kind: "hr" };

export function parse(md: string): Block[] {
  const lines = md.replace(/\r/g, "").split("\n");
  const out: Block[] = [];
  for (let i = 0; i < lines.length;) {
    const line = lines[i];
    let m: RegExpMatchArray | null;
    if (!line.trim()) { i++; continue; }
    if ((m = line.match(/^(#{1,6})\s+(.*)$/))) { out.push({ kind: "h", level: m[1].length, text: m[2].trim() }); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { out.push({ kind: "hr" }); i++; continue; }
    if (line.trim().startsWith("|") && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1] ?? "") && (lines[i + 1] ?? "").includes("-")) {
      const head = cells(line), rows: string[][] = [];
      for (i += 2; i < lines.length && lines[i].trim().startsWith("|"); i++) rows.push(cells(lines[i]));
      out.push({ kind: "table", head, rows });
      continue;
    }
    const list = line.match(/^\s*([-*+]|\d+[.)])\s+/);
    if (list) {
      const kind = /\d/.test(list[1]) ? "ol" : "ul", items: string[] = [];
      for (; i < lines.length && lines[i].trim(); i++) {
        const item = lines[i].match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
        if (item) items.push(item[2]);
        else items[items.length - 1] += ` ${lines[i].trim()}`; // a wrapped line continues the item
      }
      out.push({ kind, items });
      continue;
    }
    const para: string[] = [];
    for (; i < lines.length && lines[i].trim() && !/^(#{1,6}\s|\s*\||\s*([-*+]|\d+[.)])\s)/.test(lines[i]); i++) para.push(lines[i].trim());
    out.push({ kind: "p", text: para.join(" ") });
  }
  return out;
}

export function Markdown({ source }: { source: string }) {
  return (
    <div className={s.md}>
      {parse(source).map((b, i) => {
        switch (b.kind) {
          case "h": {
            const H = `h${Math.min(b.level + 1, 6)}` as "h2";
            return <H key={i} id={slug(b.text)}>{inline(b.text)}</H>;
          }
          case "p": return <p key={i}>{inline(b.text)}</p>;
          case "ul": return <ul key={i}>{b.items.map((t, j) => <li key={j}>{inline(t)}</li>)}</ul>;
          case "ol": return <ol key={i}>{b.items.map((t, j) => <li key={j}>{inline(t)}</li>)}</ol>;
          case "hr": return <hr key={i} />;
          case "table": return (
            <figure key={i} className={s.figure}>
              <figcaption className={s.hint}>Scroll sideways <Icons.ArrowRight size={16} /></figcaption>
              <div className={s.scroll}><table>
                <thead><tr>{b.head.map((c, j) => <th key={j} scope="col">{inline(c)}</th>)}</tr></thead>
                <tbody>{b.rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}>{inline(c)}</td>)}</tr>)}</tbody>
              </table></div>
            </figure>
          );
        }
      })}
    </div>
  );
}
