"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { pipeline } from "../../lib/pipeline";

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

export async function saveObservations(formData: FormData) {
  const key = String(formData.get("obs_round"));
  const [season, round] = key.split("-").map(Number);
  if (!Number.isInteger(season) || !Number.isInteger(round)) throw new Error("bad round");
  const text = String(formData.get(`obs-${season}-${round}`) ?? "");
  await pipeline(`/calendar/${season}/${round}/observations`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ text }) });
  revalidatePath("/calendar");
}

// Server actions are callable from the browser, so only these fixed pipeline paths are reachable.
export async function queueControl(action: "pause" | "resume") {
  if (action !== "pause" && action !== "resume") throw new Error("bad queue action");
  await pipeline(`/queue/${action}`, { method: "POST" });
  revalidatePath("/runs");
}

export async function runControl(id: number, action: "cancel" | "resume") {
  if (!Number.isInteger(id) || (action !== "cancel" && action !== "resume")) throw new Error("bad run action");
  await pipeline(`/runs/${id}/${action}`, { method: "POST" });
  revalidatePath("/runs");
}
