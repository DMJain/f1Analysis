"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { PIPELINE_URL, pipeline } from "../../lib/pipeline";

export async function queueRounds(formData: FormData) {
  const all = formData.get("all") === "1";
  const ticked = formData.getAll(all ? "selectable" : "round").map(String);
  const rounds = ticked.map((v) => {
    const [season, round] = v.split("-").map(Number);
    return { season, round };
  });
  if (rounds.length) await pipeline("/runs", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ rounds }) });
  redirect("/runs");
}

// The round is bound to each tile's Save button: React replaces the name of a button whose formAction is a server action.
export async function saveObservations(key: string, formData: FormData) {
  const [season, round] = key.split("-").map(Number);
  if (!Number.isInteger(season) || !Number.isInteger(round)) throw new Error("bad round");
  const text = String(formData.get(`obs-${season}-${round}`) ?? "");
  await pipeline(`/calendar/${season}/${round}/observations`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ text }) });
  revalidatePath("/calendar");
}

// Research the season's dossier again (in the background); finished runs keep the copy in their round folder.
export async function rebuildSeasonDossier(season: number) {
  if (!Number.isInteger(season)) throw new Error("bad season");
  await pipeline(`/seasons/${season}/dossier/rebuild`, { method: "POST" });
  revalidatePath("/calendar");
}

// Server actions are callable from the browser, so only these fixed pipeline paths are reachable.
export async function queueControl(action: "pause" | "resume") {
  if (action !== "pause" && action !== "resume") throw new Error("bad queue action");
  await pipeline(`/queue/${action}`, { method: "POST" });
  revalidatePath("/", "layout");
}

export async function runControl(id: number, action: "cancel" | "resume") {
  if (!Number.isInteger(id) || (action !== "cancel" && action !== "resume")) throw new Error("bad run action");
  await pipeline(`/runs/${id}/${action}`, { method: "POST" });
  revalidatePath("/", "layout");
}

const KINDS = ["driver", "team", "race"];
const ACTIONS = ["override", "eye_test", "edit:one_liner", "edit:paragraph", "edit:headline", "edit:script", "edit:article"];
const json = (body: object): RequestInit => ({ method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

// Round review: override, eye test or edit text on one rating. A published run answers with a new version, opened instead.
export async function reviewAction(formData: FormData) {
  const id = Number(formData.get("run"));
  const kind = String(formData.get("kind"));
  const choice = String(formData.get("action"));
  if (!Number.isInteger(id) || !KINDS.includes(kind) || !ACTIONS.includes(choice)) throw new Error("bad review action");
  const [action, field] = choice.split(":");
  const raw = String(formData.get("value") ?? "");
  const { run_id } = await pipeline<{ run_id: number }>(`/runs/${id}/actions`, json({
    kind, subject: String(formData.get("subject")), session: String(formData.get("session")), action, field: field ?? null,
    value: action === "edit" ? raw : Number(raw), reason: String(formData.get("reason") ?? "") || null }));
  revalidatePath(`/runs/${run_id}`);
  if (run_id !== id) redirect(`/runs/${run_id}`);
}

// Feedback on one rating, reason or the race story: a feedback re-run, opened when queued. "remember" adds a calibration note.
export async function giveFeedback(formData: FormData) {
  const id = Number(formData.get("run"));
  const kind = String(formData.get("kind"));
  const field = String(formData.get("field"));
  if (!Number.isInteger(id) || !KINDS.includes(kind) || !["score", "one_liner", "paragraph"].includes(field)) throw new Error("bad feedback");
  const opt = (k: string) => String(formData.get(k) ?? "").trim() || null;
  const remember = formData.get("remember") === "1" ? { agent: opt("agent"), circuit: opt("circuit"), team: opt("team"), driver: opt("driver") } : null;
  const { run_id } = await pipeline<{ run_id: number }>(`/runs/${id}/feedback`, json({
    kind, subject: String(formData.get("subject")), session: String(formData.get("session")), field,
    text: String(formData.get("text") ?? ""), fact: formData.get("fact") === "1", remember }));
  redirect(`/runs/${run_id}`);
}

// Re-run one driver, one team or one step as a new version that copies every other output.
export async function rerun(formData: FormData) {
  const id = Number(formData.get("run"));
  const what = String(formData.get("what"));
  if (!Number.isInteger(id) || !["driver", "team", "step"].includes(what)) throw new Error("bad re-run");
  const { run_id } = await pipeline<{ run_id: number }>(`/runs/${id}/rerun`, json({ [what]: String(formData.get("name")) }));
  redirect(`/runs/${run_id}`);
}

// Export script: writes the round's Markdown video script from this run (draft or published) and shows where it went.
export async function exportScript(formData: FormData) {
  const id = Number(formData.get("run"));
  if (!Number.isInteger(id)) throw new Error("bad run");
  const { path } = await pipeline<{ path: string }>(`/runs/${id}/script`, json({}));
  redirect(`/runs/${id}?${new URLSearchParams({ script: path })}`);
}

// Publish: a 409 (older version, open audit issues) comes back as a question; publishing again with confirm goes ahead.
export async function publishRun(formData: FormData) {
  const id = Number(formData.get("run"));
  if (!Number.isInteger(id)) throw new Error("bad run");
  const res = await fetch(`${PIPELINE_URL}/runs/${id}/publish`, { cache: "no-store", ...json({ confirm: formData.get("confirm") === "1" }) });
  const body = await res.json();
  if (res.status === 409) redirect(`/runs/${id}?${new URLSearchParams({ confirm: body.detail })}`);
  if (!res.ok) throw new Error(`publish: ${res.status} ${JSON.stringify(body)}`);
  revalidatePath(`/runs/${id}`);
  redirect(`/runs/${id}?${new URLSearchParams({ published: body.build_command, backup: body.backup_warning ?? "" })}`);
}
