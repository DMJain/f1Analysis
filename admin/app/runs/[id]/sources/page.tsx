import { pipeline } from "../../../../lib/pipeline";

type Source = { url: string; tier: number; outlet: string; outlet_country: string | null; quote: string; flags: string[]; counted: boolean; rejected: string | null };
type Finding = {
  id: string;
  origin: "research" | "owner";
  kind: "fact" | "claim";
  statement: string;
  question: string | null;
  tier: number | null;
  status: "verified" | "unverified";
  reasons: string[];
  sources: Source[];
  used_by: { step: string; subject: string }[];
};

// Sources tab: every finding of a run. Unverified findings are listed here but never used in scoring or published.
export default async function Sources({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  if (!Number.isInteger(id)) throw new Error("bad run id");
  const { findings } = await pipeline<{ findings: Finding[] }>(`/runs/${id}/findings`);
  return (
    <main>
      <h1>Sources: run {id}</h1>
      {findings.length === 0 ? (
        <p>No findings.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Id</th>
              <th>Finding</th>
              <th>Kind</th>
              <th>Tier</th>
              <th>Status</th>
              <th>Sources</th>
              <th>Used by</th>
            </tr>
          </thead>
          <tbody>
            {findings.map((f) => (
              <tr key={f.id}>
                <td>{f.id}</td>
                <td>
                  {f.statement}
                  {f.origin === "owner" && <em> (owner observation)</em>}
                </td>
                <td>{f.kind}</td>
                <td>{f.tier ?? "?"}</td>
                <td>
                  {f.status}
                  {f.reasons.length > 0 && (
                    <ul>
                      {f.reasons.map((r) => (
                        <li key={r}>{r}</li>
                      ))}
                    </ul>
                  )}
                </td>
                <td>
                  <ul>
                    {f.sources.map((s) => (
                      <li key={s.url} style={s.counted ? undefined : { textDecoration: "line-through" }}>
                        <a href={s.url} rel="noreferrer">{s.outlet}</a> (Tier {s.tier}
                        {s.outlet_country && `, ${s.outlet_country}`}){s.flags.length > 0 && ` [${s.flags.join(", ")}]`}
                      </li>
                    ))}
                  </ul>
                </td>
                <td>{f.used_by.map((u) => `${u.step} ${u.subject}`).join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
