import { redirect } from "next/navigation";
import { Icons } from "@f1/ui";
import { pipeline } from "../../lib/pipeline";
import { Chip } from "../ui/chip";
import css from "./page.module.css";

type Role = {
  name: string;
  preset: string;
  model: string;
  effort: string;
  tools: string[];
  time_budget: number;
  concurrency: number;
  schema: "flag" | "prompt";
  output: string;
  command: string;
  health: { ok: boolean; at: string; error: string | null } | null; // its last check
};

const when = (at: string) => at.slice(0, 16).replace("T", " ");

function Health({ health }: { health: Role["health"] }) {
  if (!health) return <Chip tone="none">not checked yet</Chip>;
  return health.ok
    ? <><Chip status="pass">works</Chip> · checked {when(health.at)}</>
    : <><Chip status="fail">failed</Chip> {when(health.at)}: {health.error}</>;
}

async function checkRole(formData: FormData) {
  "use server";
  const role = String(formData.get("role") ?? "");
  const res = await pipeline<{ ok: boolean; error?: string }>(`/settings/roles/${encodeURIComponent(role)}/check`, { method: "POST" });
  redirect(`/settings?check=${encodeURIComponent(role)}&result=${encodeURIComponent(res.ok ? "ok" : (res.error ?? "failed"))}#roles`);
}

/** The AI roles from ai-roles.yaml, read-only (editing happens in the file), each with a health check. */
export async function AIRoles({ check, result }: { check?: string; result?: string }) {
  const { path, roles, error } = await pipeline<{ path: string; roles: Role[]; error: string | null }>("/settings/roles");
  return (
    <>
      <h2 id="roles" className={css.h}>AI roles</h2>
      <p className={css.small}>Edit <code>{path}</code> to move a role to another CLI or model; changes apply to the next call.</p>
      {error && <p className={css.alert} role="alert"><Icons.Warning size={16} /> {error}</p>}
      <ul className={css.roles} aria-label="AI roles">
        {roles.map((r) => (
          <li key={r.name}>
            <span className={css.checkName} data-role>{r.name}</span>
            <span>
              {r.preset} · {r.model} · effort {r.effort} · schema by {r.schema === "flag" ? "CLI" : "prompt"} · {r.time_budget}s · {r.concurrency} at once{r.tools.length > 0 && ` · tools ${r.tools.join(", ")}`}
              {" · "}<Health health={r.health} />
            </span>
            <form action={checkRole}>
              <input type="hidden" name="role" value={r.name} />
              <button type="submit">Check</button>
            </form>
            <code className={css.command}>{r.command}</code>
            {check === r.name && result && (
              <span role="status" className={result === "ok" ? css.ok : css.alert}>
                {result === "ok" ? <><Icons.Check size={16} /> {r.name} works.</> : <><Icons.Warning size={16} /> {result}</>}
              </span>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
