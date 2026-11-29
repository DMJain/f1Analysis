import { StatusBadge } from "@f1/ui";
import { revalidatePath } from "next/cache";
import { pipeline } from "../../lib/pipeline";
import { LLMSettingsForm } from "./llm";

type Check = { name: string; status: "pass" | "warn" | "fail"; hint: string };
type FrameworkStatus = { doc_sha256: string; numbers_sha256: string; confirmed_doc_sha256: string | null; warning: string | null };

type Note = { id: number; text: string; agent: string; circuit: string | null; team: string | null; driver: string | null; active: boolean; from_run_id: number; warning: string | null };

async function saveNote(formData: FormData) {
  "use server";
  const id = Number(formData.get("id"));
  if (!Number.isInteger(id)) throw new Error("bad note");
  const body = Object.fromEntries(["text", "agent", "circuit", "team", "driver"].map((k) => [k, String(formData.get(k) ?? "")]));
  await pipeline(`/settings/calibration-notes/${id}`, { method: "PATCH", headers: { "content-type": "application/json" },
    body: JSON.stringify({ ...body, active: formData.get("active") === "1" }) });
  revalidatePath("/settings");
}

async function confirmInSync() {
  "use server";
  await pipeline("/settings/framework/confirm", { method: "POST" });
  revalidatePath("/settings");
}

async function saveBackupFolder(formData: FormData) {
  "use server";
  const folder = String(formData.get("folder") ?? "");
  await pipeline("/settings/backup", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ folder }) });
  revalidatePath("/settings");
}

type Backup = { folder: string; last: string | null; error: string | null };

export default async function Settings({ searchParams }: { searchParams: Promise<{ test?: string }> }) {
  const { test } = await searchParams;
  const [{ checks }, framework, backup, { notes }] = await Promise.all([
    pipeline<{ checks: Check[] }>("/settings/health"),
    pipeline<FrameworkStatus>("/settings/framework"),
    pipeline<Backup>("/settings/backup"),
    pipeline<{ notes: Note[] }>("/settings/calibration-notes"),
  ]);
  return (
    <main>
      <h1>Settings</h1>

      <h2>Health checks</h2>
      <ul>
        {checks.map((c) => (
          <li key={c.name}>
            {c.name}: <StatusBadge status={c.status} /> {c.hint && <span>— {c.hint}</span>}
          </li>
        ))}
      </ul>

      <LLMSettingsForm test={test} />

      <h2>Backups</h2>
      <form action={saveBackupFolder}>
        <label>
          Backup folder <input name="folder" defaultValue={backup.folder} size={60} />
        </label>{" "}
        <button type="submit">Save</button>
      </form>
      <p>
        The database is backed up here on every publish and once a day while the admin runs; the last 30 copies are kept.
        Last backup: {backup.last ?? "never"}.
      </p>
      {backup.error && <p role="alert">{backup.error}</p>}

      <h2>Calibration notes</h2>
      {notes.length === 0 ? <p>No calibration notes yet: tick &ldquo;remember for future races&rdquo; on feedback.</p> : (
        <ul>
          {notes.map((n) => (
            <li key={n.id}>
              <form action={saveNote}>
                <input type="hidden" name="id" value={n.id} />
                #{n.id} (from run {n.from_run_id}) <input name="text" aria-label="Note" defaultValue={n.text} required size={60} />
                <input name="agent" aria-label="Agent" defaultValue={n.agent} required />
                <input name="circuit" aria-label="Circuit" placeholder="any circuit" defaultValue={n.circuit ?? ""} />
                <input name="team" aria-label="Team" placeholder="any team" defaultValue={n.team ?? ""} />
                <input name="driver" aria-label="Driver" placeholder="any driver" defaultValue={n.driver ?? ""} />
                <label><input type="checkbox" name="active" value="1" defaultChecked={n.active} /> on</label>
                <button>Save</button>
              </form>
              {n.warning && <p role="alert">Conflict: {n.warning}</p>}
            </li>
          ))}
        </ul>
      )}

      <h2>Framework sync</h2>
      {framework.warning ? (
        <form action={confirmInSync}>
          <p role="alert">{framework.warning}</p>
          <button type="submit">Confirmed in sync</button>
        </form>
      ) : (
        <p>Framework doc and numbers file confirmed in sync.</p>
      )}
      <p>
        <small>
          doc {framework.doc_sha256.slice(0, 12)} · numbers {framework.numbers_sha256.slice(0, 12)}
        </small>
      </p>
    </main>
  );
}
