import { revalidatePath } from "next/cache";
import { Icons } from "@f1/ui";
import { pipeline } from "../../lib/pipeline";
import { Chip } from "../ui/chip";
import { AIRoles } from "./roles";
import css from "./page.module.css";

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

export default async function Settings({ searchParams }: { searchParams: Promise<{ check?: string; result?: string }> }) {
  const { check, result } = await searchParams;
  const [{ checks }, framework, backup, { notes }] = await Promise.all([
    pipeline<{ checks: Check[] }>("/settings/health"),
    pipeline<FrameworkStatus>("/settings/framework"),
    pipeline<Backup>("/settings/backup"),
    pipeline<{ notes: Note[] }>("/settings/calibration-notes"),
  ]);
  const failing = checks.filter((c) => c.status !== "pass").length;
  return (
    <main className={css.page}>
      <h1 className={css.title}>Settings</h1>

      <div className={css.grid}>
        <section className={css.panel} aria-labelledby="health">
          <h2 id="health" className={css.h}>Health checks</h2>
          <p className={css.muted}>{failing ? `${failing} of ${checks.length} need attention` : `All ${checks.length} pass`}</p>
          <ul className={css.checks}>
            {checks.map((c) => (
              <li key={c.name}>
                <Chip status={c.status}>{c.status}</Chip>
                <span className={css.checkName}>{c.name}</span>
                {c.hint && <span className={css.hint}>{c.hint}</span>}
              </li>
            ))}
          </ul>
        </section>

        <section className={css.panel} aria-labelledby="roles">
          <AIRoles check={check} result={result} />
        </section>

        <section className={css.panel} aria-labelledby="backups">
          <h2 id="backups" className={css.h}>Backups</h2>
          <form action={saveBackupFolder} className={css.inline}>
            <label htmlFor="folder">Backup folder</label>
            <input id="folder" name="folder" defaultValue={backup.folder} />
            <button type="submit">Save</button>
          </form>
          <p className={css.muted}>
            The database is backed up here on every publish and once a day while the admin runs; the last 30 copies are kept.
            Last backup: {backup.last ?? "never"}.
          </p>
          {backup.error && <p className={css.alert} role="alert"><Icons.Warning size={16} /> {backup.error}</p>}
        </section>

        <section className={css.panel} aria-labelledby="sync">
          <h2 id="sync" className={css.h}>Framework sync</h2>
          {framework.warning ? (
            <form action={confirmInSync} className={css.stack}>
              <p className={css.warn} role="alert"><Icons.Warning size={16} /> {framework.warning}</p>
              <button type="submit" data-primary><Icons.Check size={14} /> Mark as in sync</button>
            </form>
          ) : (
            <p className={css.ok}><Icons.Check size={16} /> Framework doc and numbers file confirmed in sync.</p>
          )}
          <p className={css.small}>doc {framework.doc_sha256.slice(0, 12)} · numbers {framework.numbers_sha256.slice(0, 12)}</p>
        </section>

        <section className={`${css.panel} ${css.wide}`} aria-labelledby="notes">
          <h2 id="notes" className={css.h}>Calibration notes</h2>
          {notes.length === 0 ? <p className={css.muted}>No calibration notes yet: tick &ldquo;remember for future races&rdquo; on feedback.</p> : (
            <ul className={css.notes}>
              <li className={css.notesHead} aria-hidden>
                <span>Note</span><span>Text</span><span>Agent</span><span>Circuit</span><span>Team</span><span>Driver</span><span>On</span><span />
              </li>
              {notes.map((n) => (
                <li key={n.id} data-off={!n.active || undefined}>
                  <form action={saveNote} className={css.note}>
                    <input type="hidden" name="id" value={n.id} />
                    <span className={css.noteId}>#{n.id} <span className={css.muted}>run {n.from_run_id}</span></span>
                    <input name="text" aria-label="Note" defaultValue={n.text} required />
                    <input name="agent" aria-label="Agent" defaultValue={n.agent} required />
                    <input name="circuit" aria-label="Circuit" placeholder="any circuit" defaultValue={n.circuit ?? ""} />
                    <input name="team" aria-label="Team" placeholder="any team" defaultValue={n.team ?? ""} />
                    <input name="driver" aria-label="Driver" placeholder="any driver" defaultValue={n.driver ?? ""} />
                    <label className={css.on}><input type="checkbox" name="active" value="1" defaultChecked={n.active} /> <span className="visually-hidden">Note {n.id} is</span> on</label>
                    <button>Save</button>
                  </form>
                  {n.warning && <p className={css.alert} role="alert"><Icons.Warning size={16} /> Conflict: {n.warning}</p>}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </main>
  );
}
