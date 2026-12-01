"use client";

import { useState } from "react";
import { Icons } from "@f1/ui";
import { giveFeedback } from "../actions";
import css from "./feedback.module.css";

const AGENTS: Record<string, string> = { driver: "driver_judge", team: "team_judge", race: "race_judge" };

// Plain-English feedback on a rating, its reason or the race story: only the agent behind it re-runs, as a new version.
// "Remember" shows the calibration note and its scope for confirmation before it is saved.
export function FeedbackForm({ run, kind, subject, session }: { run: number; kind: string; subject: string; session: string }) {
  const [text, setText] = useState("");
  const [field, setField] = useState("score");
  const [remember, setRemember] = useState(false);
  const agent = field === "score" ? AGENTS[kind] : "writer";
  return (
    <form action={giveFeedback} className={css.form}>
      <input type="hidden" name="run" value={run} />
      <input type="hidden" name="kind" value={kind} />
      <input type="hidden" name="subject" value={subject} />
      <input type="hidden" name="session" value={session} />
      <select name="field" aria-label="Feedback on" value={field} onChange={(e) => setField(e.target.value)}>
        <option value="score">On the rating</option>
        <option value="one_liner">On the one-liner</option>
        <option value="paragraph">{kind === "race" ? "On the race story" : "On the paragraph"}</option>
      </select>
      <textarea name="text" aria-label="Feedback" rows={3} placeholder="feedback, e.g. he was told to hold position" value={text}
        onChange={(e) => setText(e.target.value)} required />
      <div className={css.checks}>
        <label><input type="checkbox" name="fact" value="1" /> It&apos;s a fact (research checks it)</label>
        <label><input type="checkbox" name="remember" value="1" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Remember for future races</label>
      </div>
      {remember && (
        <fieldset className={css.scope}>
          <legend>Calibration note: check its scope before saving</legend>
          <p className={css.quote}>&ldquo;{text || "your feedback"}&rdquo;</p>
          <label>Agent <input name="agent" defaultValue={agent} key={agent} required /></label>
          <label>Circuit <input name="circuit" placeholder="any (circuit id, e.g. monza)" /></label>
          <label>Team <input name="team" defaultValue={kind === "team" ? subject : ""} placeholder="any team" /></label>
          <label>Driver <input name="driver" defaultValue={kind === "driver" ? subject : ""} placeholder="any driver" /></label>
        </fieldset>
      )}
      <button data-primary><Icons.Retry size={14} /> {remember ? "Save note and re-run with feedback" : "Re-run with feedback"}</button>
    </form>
  );
}
