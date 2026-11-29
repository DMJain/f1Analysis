import { PIPELINE_URL } from "../../../lib/pipeline";

export const dynamic = "force-dynamic";

// Relays the pipeline's server-sent events so the browser never talks to the pipeline directly.
export async function GET(request: Request) {
  const upstream = await fetch(`${PIPELINE_URL}/events`, { cache: "no-store", signal: request.signal });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: { "content-type": "text/event-stream", "cache-control": "no-cache" },
  });
}
