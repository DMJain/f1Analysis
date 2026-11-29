import { StatusBadge } from "@f1/ui";
import { revalidatePath } from "next/cache";
import { pipeline } from "../../lib/pipeline";
import { LLMSettingsForm } from "./llm";

type Check = { name: string; status: "pass" | "warn" | "fail"; hint: string };
type FrameworkStatus = { doc_sha256: string; numbers_sha256: string; confirmed_doc_sha256: string | null; warning: string | null };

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
  const [{ checks }, framework, backup] = await Promise.all([
    pipeline<{ checks: Check[] }>("/settings/health"),
    pipeline<FrameworkStatus>("/settings/framework"),
    pipeline<Backup>("/settings/backup"),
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
