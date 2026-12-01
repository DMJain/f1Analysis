import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { Icons } from "@f1/ui";
import { pipeline } from "../../lib/pipeline";
import css from "./page.module.css";

type LLMSettings = {
  provider: string;
  model: string;
  agent_models: Record<string, string>;
  concurrency: number;
  providers: Record<string, { label: string; note: string }>;
};

async function saveLLM(formData: FormData) {
  "use server";
  // One "agent=model" per line.
  const agent_models = Object.fromEntries(
    String(formData.get("agent_models") ?? "")
      .split("\n")
      .map((l) => l.split("=").map((s) => s.trim()))
      .filter(([a, m]) => a && m),
  );
  await pipeline("/settings/llm", {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      provider: formData.get("provider"),
      model: formData.get("model"),
      agent_models,
      concurrency: Number(formData.get("concurrency")),
    }),
  });
  revalidatePath("/settings");
}

async function testPrompt() {
  "use server";
  const res = await pipeline<{ ok: boolean; error?: string }>("/settings/llm/test", { method: "POST" });
  redirect(`/settings?test=${encodeURIComponent(res.ok ? "ok" : (res.error ?? "failed"))}`);
}

export async function LLMSettingsForm({ test }: { test?: string }) {
  const s = await pipeline<LLMSettings>("/settings/llm");
  return (
    <>
      <h2 id="llm" className={css.h}>AI provider</h2>
      <form action={saveLLM} className={css.fields}>
        <label htmlFor="provider">Provider</label>
        <select id="provider" name="provider" defaultValue={s.provider}>
          {Object.entries(s.providers).map(([id, p]) => (
            <option key={id} value={id}>
              {p.label}
              {p.note && ` (${p.note})`}
            </option>
          ))}
        </select>
        <label htmlFor="model">Default model</label>
        <input id="model" name="model" defaultValue={s.model} required />
        <label htmlFor="concurrency">Concurrency</label>
        <input id="concurrency" name="concurrency" type="number" min={1} defaultValue={s.concurrency} className={css.short} />
        <label htmlFor="agent_models">Per-agent models</label>
        <div className={css.stack}>
          <textarea
            id="agent_models"
            name="agent_models"
            rows={4}
            placeholder="driver_judge=model-name"
            defaultValue={Object.entries(s.agent_models)
              .map(([a, m]) => `${a}=${m}`)
              .join("\n")}
          />
          <span className={css.small}>One <code>agent=model</code> per line; agents not listed use the default model.</span>
        </div>
        <span />
        <button type="submit" data-primary className={css.start}>Save</button>
      </form>
      <form action={testPrompt} className={css.inline}>
        <button type="submit">Test prompt</button>
        {test && (
          <span role="status" className={test === "ok" ? css.ok : css.alert}>
            {test === "ok" ? <><Icons.Check size={16} /> Provider works.</> : <><Icons.Warning size={16} /> {test}</>}
          </span>
        )}
      </form>
    </>
  );
}
