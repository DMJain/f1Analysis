import { notFound } from "next/navigation";
import { History } from "../../../lib/history";
import { ids, params, read, type Entry } from "../../../lib/data";

export const dynamicParams = false;
export const generateStaticParams = () => params("id", ids("drivers"));

export default async function DriverPage({ params: p }: { params: Promise<{ id: string }> }) {
  const d = read<{ driver: string; name: string; entries: Entry[] }>(`drivers/${(await p).id}.json`);
  if (!d) notFound();
  return (
    <main>
      <h1>{d.name}</h1>
      <p>Weekend scores in every published round.</p>
      <History entries={d.entries} team />
    </main>
  );
}
