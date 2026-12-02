// The site's only input: the published JSON export (schema_version 2; 1 still renders) the pipeline writes on publish.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Json, SeasonViewData } from "@f1/ui";

const DIR = process.env.SITE_DATA_DIR ?? join(process.cwd(), "data");

export function read<T>(path: string): T | null {
  const file = join(DIR, path);
  return existsSync(file) ? JSON.parse(readFileSync(file, "utf-8")) : null;
}

export function ids(folder: string): string[] {
  const dir = join(DIR, folder);
  return existsSync(dir) ? readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5)) : [];
}

// Export mode needs at least one param per dynamic route; with nothing published the placeholder renders "not found".
export const params = <K extends string>(key: K, values: string[]) =>
  (values.length ? values : ["none"]).map((v) => ({ [key]: v }) as Record<K, string>);

export type Review = {
  computed?: { status: string; score: number | null };
  override?: { score: number; reason: string };
  eye_test?: { value: number; reason: string };
};
// Fields added in schema 2 are optional: an older export lacks them, a newer one has null where a run never made them.
export type Split = { median: number; min: number; max: number; big: boolean };
export type Rating = { status: string; score: number | null; confidence: string | null; breakdown: { review?: Review } & Record<string, Json>; one_liner: string | null;
  why?: string | null; split?: Split | null };
export type Driver = { driver: string; name: string; team: string | null; confidence: string | null; one_liner: string | null; paragraph: string | null; sessions: Record<string, Rating> };
export type Team = Rating & { team: string; paragraph: string | null; categories: Record<string, Json> };
export type Round = {
  season: number; round: number; name: string; date: string; circuit: string; locality?: string; country: string; version: number; data_confidence: string | null;
  headline?: string | null; integrity_flag?: string | null;
  framework: { doc_sha256: string; numbers_sha256: string };
  race: { status: string | null; score: number | null; confidence: string | null; one_liner: string | null; story: string | null;
    categories: Record<string, { score: number; note?: string; one_liner: string | null }> | null; breakdown: Json; split?: Split | null };
  drivers: Driver[]; teams: Team[]; stewarding: Json[]; benchmark: Json;
  sources: { id: string; kind: string; statement: string; tier: number; sources: { url: string; outlet?: string }[] }[];
};
export type Season = { season: number; rounds: { round: number; name: string; date: string; circuit: string; country: string;
  published: { version: number; race_score: number | null; data_confidence: string | null; race_status?: string | null; headline?: string | null } | null }[];
  view: SeasonViewData };
export type Entry = { season: number; round: number; race: string; team?: string; status: string | null; score: number | null; one_liner: string | null };
export type Link = { from: string; to: string; season: number };

export const seasonsIndex = () => [...(read<{ seasons: { season: number; published: number }[] }>("index.json")?.seasons ?? [])].sort((a, b) => a.season - b.season);
export const readSeason = (season: number | string) => read<Season>(`seasons/${season}.json`);
export const shortName = (name: string) => name.replace(/ Grand Prix$/, "");
