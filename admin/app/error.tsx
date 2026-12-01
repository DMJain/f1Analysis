"use client";

import { Problem } from "./ui/problem";

// Any page whose pipeline call failed. In production Next hides the message, so the fix is named regardless.
export default function PageError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const unreachable = /fetch failed|ECONNREFUSED/i.test(error.message);
  return (
    <Problem title={unreachable ? "The pipeline isn't answering" : "This page couldn't load"}>
      {error.message && <p><code>{error.message}</code></p>}
      <p>
        If the pipeline stopped, start it again with <code>pnpm dev</code> from the repo root. If it is running, its terminal shows the
        error for this request.
      </p>
      <button type="button" onClick={reset}>Try again</button>
    </Problem>
  );
}
