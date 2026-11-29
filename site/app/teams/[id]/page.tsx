import { notFound } from "next/navigation";
import { History } from "../../../lib/history";
import { ids, params, read, type Entry, type Link } from "../../../lib/data";

export const dynamicParams = false;
export const generateStaticParams = () => params("id", ids("teams"));

// A renamed team is its own page (keyed by constructor id), linked to the team before and after through the lineage map.
export default async function TeamPage({ params: p }: { params: Promise<{ id: string }> }) {
  const t = read<{ team: string; entries: Entry[]; previous: Link[]; next: Link[] }>(`teams/${(await p).id}.json`);
  if (!t) notFound();
  const published = new Set(ids("teams"));
  const team = (id: string) => (published.has(id) ? <a href={`/teams/${id}`}>{id}</a> : id);
  return (
    <main>
      <h1>{t.team}</h1>
      {t.previous.map((l) => <p key={l.from}>Previously {team(l.from)} (renamed {l.season}).</p>)}
      {t.next.map((l) => <p key={l.to}>Became {team(l.to)} ({l.season}).</p>)}
      <History entries={t.entries} />
    </main>
  );
}
