"use client";

import { useState } from "react";
import { giveFeedback } from "../actions";

const AGENTS: Record<string, string> = { driver: "driver_judge", team: "team_judge", race: "race_judge" };

// Plain-English feedback on a rating, its reason or the race story: only the agent behind it re-runs, as a new version.
// "Remember" shows the calibration note and its scope for confirmation before it is saved.
export function FeedbackForm({ run, kind, subject, session }: { run: number; kind: string; subject: string; session: string }) {
  const [text, setText] = useState("");
  const [field, setField] = useState("score");
  const [remember, setRemember] = useState(false);
  const agent = field === "score" ? AGENTS[kind] : "writer";
  return (
    <form action={giveFeedback}>
      <input type="hidden" name="run" value={run} />
      <input type="hidden" name="kind" value={kind} />
      <input type="hidden" name="subject" value={subject} />
      <input type="hidden" name="session" value={session} />
      <select name="field" aria-label="Feedback on" value={field} onChange={(e) => setField(e.target.value)}>
        <option value="score">On the rating</option>
        <option value="one_liner">On the one-liner</option>
        <option value="paragraph">{kind === "race" ? "On the race story" : "On the paragraph"}</option>
      </select>
      <input name="text" aria-label="Feedback" placeholder="feedback, e.g. he was told to hold position" value={text} onChange={(e) => setText(e.target.value)} required />
      <label><input type="checkbox" name="fact" value="1" /> it's a fact (research checks it)</label>
      <label><input type="checkbox" name="remember" value="1" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> remember for future races</label>
      {remember && (
        <fieldset>
          <legend>Calibration note (check before saving)</legend>
          <p>&ldquo;{text}&rdquo;</p>
          <label>Agent <input name="agent" defaultValue={agent} key={agent} required /></label>
          <label>Circuit <input name="circuit" placeholder="any (circuit id, e.g. monza)" /></label>
          <label>Team <input name="team" defaultValue={kind === "team" ? subject : ""} /></label>
          <label>Driver <input name="driver" defaultValue={kind === "driver" ? subject : ""} /></label>
        </fieldset>
      )}
      <button>{remember ? "Confirm note and send feedback" : "Send feedback"}</button>
    </form>
  );
}
