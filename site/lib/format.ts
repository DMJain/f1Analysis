// Small display helpers shared by the pages.
export const fmt = (n: number | null | undefined) => (n === null || n === undefined ? "NR" : Number.isInteger(n * 2) ? n.toFixed(1) : String(n));
export const scoreOf = (r: { status: string | null; score: number | null }) => (r.status === "rated" ? r.score : null);
export const statusText = (r: { status: string | null; score: number | null }) => (r.status === "rated" ? fmt(r.score) : r.status ?? "NR");

export const longDate = (iso: string) => {
  const d = new Date(`${iso}T12:00:00Z`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
};

export function median(xs: number[]): number | null {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// The first paragraph of a story, for the front flap; the whole story sits further down the page.
export const opening = (story: string | null) => story?.split(/\n\s*\n/)[0]?.trim() ?? null;
export const paragraphs = (text: string | null) => (text ?? "").split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);

// A race score a run never made (an older run, before the council scored the race) is "not scored", never "NR": NR is a judgment.
export const unscored = (status: string | null | undefined, score: number | null) => score === null && status !== "NR";
export const raceText = (r: { status: string | null; score: number | null }) => (unscored(r.status, r.score) ? "not scored" : statusText(r));
