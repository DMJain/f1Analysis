// The admin talks to the local pipeline API from the server side only.
export const PIPELINE_URL = process.env.PIPELINE_URL ?? "http://127.0.0.1:8000";

export async function pipeline<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${PIPELINE_URL}${path}`, { cache: "no-store", ...init });
  if (!res.ok) throw new Error(`pipeline ${path}: ${res.status} ${await res.text()}`);
  return res.json();
}
