import { Value, type Json } from "@f1/ui";
import { read } from "../../lib/data";

export default function Methodology() {
  const fw = read<{ doc: string; numbers: Json; doc_sha256: string; numbers_sha256: string }>("framework.json");
  if (!fw) return <main><h1>Methodology</h1><p>Nothing published yet.</p></main>;
  return (
    <main>
      <h1>Methodology</h1>
      <p><small>framework {fw.doc_sha256.slice(0, 12)} · numbers {fw.numbers_sha256.slice(0, 12)}</small></p>
      {/* shortcut: the framework Markdown is shown as plain text; render it as HTML if readers find it hard going */}
      <div style={{ whiteSpace: "pre-wrap" }}>{fw.doc}</div>
      <h2>Numbers</h2>
      <Value value={fw.numbers} />
    </main>
  );
}
