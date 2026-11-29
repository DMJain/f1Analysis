import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { pipeline } from "../../lib/pipeline";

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
      <h2>AI provider</h2>
      <form action={saveLLM}>
        <label>
          Provider{" "}
          <select name="provider" defaultValue={s.provider}>
            {Object.entries(s.providers).map(([id, p]) => (
              <option key={id} value={id}>
                {p.label}
                {p.note && ` (${p.note})`}
              </option>
            ))}
          </select>
        </label>{" "}
        <label>
          Default model <input name="model" defaultValue={s.model} required />
        </label>{" "}
        <label>
          Concurrency <input name="concurrency" type="number" min={1} defaultValue={s.concurrency} />
        </label>
        <p>
          <label>
            Per-agent model overrides (one <code>agent=model</code> per line)
            <br />
            <textarea
              name="agent_models"
              rows={3}
              defaultValue={Object.entries(s.agent_models)
                .map(([a, m]) => `${a}=${m}`)
                .join("\n")}
            />
          </label>
        </p>
        <button type="submit">Save</button>
      </form>
      <form action={testPrompt}>
        <button type="submit">Test prompt</button>{" "}
        {test && <span role="status">{test === "ok" ? "Provider works." : test}</span>}
      </form>
    </>
  );
}
