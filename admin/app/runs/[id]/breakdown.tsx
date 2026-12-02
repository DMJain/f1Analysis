import type { ReactNode } from "react";
import { asNumber, rounded, signed } from "../../ui/numbers";
import css from "./breakdown.module.css";

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Obj = { [key: string]: Json };

const NAMES: Record<string, string> = {
  win: "Win", expected_win: "Expected win", beat_expected: "Beat Expected", matched_expected: "Matched Expected",
  below_expected: "Below Expected", tyre_energy: "Tyre & energy", racing_iq: "Racing IQ", race_operations: "Race operations",
  car_fit_upgrades: "Car fit & upgrades", pit_stops: "Pit stops", double_points: "double points", fastest_lap_point: "fastest-lap point",
};

export function humanise(key: string) {
  if (NAMES[key]) return NAMES[key];
  const words = key.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const isObj = (v: Json | undefined): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const range = (r: Json | undefined) => (Array.isArray(r) && r.length === 2 ? `${r[0]}–${r[1]}` : "");
const place = (r: Json | undefined) => (Array.isArray(r) && r.length === 2 ? (r[0] === r[1] ? `P${r[0]}` : `P${r[0]}–P${r[1]}`) : "");
const pct = (v: Json | undefined) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "?");

type Row = { kind: "step" | "sub" | "total"; label: string; detail?: ReactNode; value: string };

// A driver session (§1–§5, §9): start row, position adjustments, additions, cap, deductions, rounding, eye test, override.
function sessionRows(b: Obj, score: number | null): Row[] {
  const start = b.start as Obj;
  const rows: Row[] = [];
  const pos = asNumber(start.controlled_position);
  rows.push({
    kind: "step", label: `Start · ${humanise(String(start.row))}`,
    detail: <>{pos !== null && `P${pos}`}{place(start.expected) && `, Expected ${place(start.expected)}`}{asNumber(start.gap) !== null && `, ${start.gap} below`}</>,
    value: rounded(asNumber(start.value) ?? 0),
  });
  if (isObj(start.ceiling)) {
    const c = start.ceiling;
    rows.push({ kind: "sub", label: "Ceiling", detail: <>{place(c.range)}: {String(c.vs)}{c.exceptional ? ", exceptional conditions" : ""}; cap {rounded(asNumber(start.cap) ?? 0)}</>, value: "" });
  }
  for (const n of Array.isArray(b.neutralisations) ? b.neutralisations.filter(isObj) : []) {
    const adj = asNumber(n.adjust) ?? 0;
    rows.push({ kind: "sub", label: `Neutralisation · ${String(n.event ?? "")}`, detail: n.ref ? <span className={css.ref}>{String(n.ref)}</span> : undefined, value: `${signed(adj)} pl.` });
  }
  for (const a of Array.isArray(b.additions) ? b.additions.filter(isObj) : []) {
    rows.push({ kind: "step", label: humanise(String(a.name)), detail: <>range {range(a.range)}{a.ref ? <span className={css.ref}>{String(a.ref)}</span> : null}</>, value: signed(asNumber(a.value) ?? 0) });
  }
  if (asNumber(b.after_cap) !== null) rows.push({ kind: "total", label: "After cap", detail: <>cap {rounded(asNumber(start.cap) ?? 0)}</>, value: rounded(asNumber(b.after_cap)!) });
  for (const d of Array.isArray(b.deductions) ? b.deductions.filter(isObj) : []) {
    const reason = d.stakes_reason ? ` (${humanise(String(d.stakes_reason))})` : "";
    rows.push({
      kind: "step", label: `${humanise(String(d.id))} · ${humanise(String(d.band))}`,
      detail: <>impact {rounded(asNumber(d.applied_impact) ?? 0)} × fault {pct(d.fault_share)} × stakes {rounded(asNumber(d.stakes) ?? 1)}{reason} × (1 − allowance {rounded(asNumber(d.allowance) ?? 0)}){d.caused_loss ? "; caused the loss" : ""}{d.ref ? <span className={css.ref}>{String(d.ref)}</span> : null}</>,
      value: signed(-(asNumber(d.value) ?? 0)),
    });
  }
  if (asNumber(b.rounded) !== null) rows.push({ kind: "total", label: "Rounded", detail: asNumber(b.before_rounding) !== null ? <>from {rounded(asNumber(b.before_rounding)!)}</> : undefined, value: rounded(asNumber(b.rounded)!) });
  if (isObj(b.eye_test)) rows.push({ kind: "step", label: "Eye test", detail: String(b.eye_test.reason ?? ""), value: signed(asNumber(b.eye_test.value) ?? 0) });
  if (isObj(b.override)) rows.push({ kind: "step", label: "Override", detail: String(b.override.reason ?? ""), value: `= ${rounded(asNumber(b.override.score) ?? 0)}` });
  if (asNumber(b.distance_run) !== null) rows.push({ kind: "sub", label: "Distance run", detail: pct(b.distance_run), value: "" });
  rows.push({ kind: "total", label: "Score", value: score === null ? "—" : rounded(score) });
  return rows;
}

// A weighted mean (team §6, race §7, weekend §11): each part with its weight, then the mean.
function meanRows(parts: Obj[], b: Obj, score: number | null): Row[] {
  const rows: Row[] = parts.map((p) => {
    const w = asNumber(p.scaled_weight) ?? asNumber(p.weight);
    const off = p.status !== undefined && p.status !== "rated";
    return { kind: "step", label: humanise(String(p.name ?? p.session)), detail: off ? String(p.status) : `weight ${w === null ? "?" : rounded(w)}`, value: asNumber(p.score) === null ? "—" : rounded(asNumber(p.score)!) };
  });
  rows.push({ kind: "total", label: "Weighted mean", value: rounded(asNumber(b.mean) ?? 0) });
  rows.push({ kind: "total", label: "Score", value: score === null ? "—" : rounded(score) });
  return rows;
}

// A council score (ADR 0004): each member's score; an NR names its §11 reason.
function councilRows(council: Obj, b: Obj, score: number | null): Row[] {
  const rows: Row[] = Object.entries(council).map(([member, s]) => ({ kind: "step", label: humanise(member), value: asNumber(s) === null ? "NR" : rounded(asNumber(s)!) }));
  if (typeof b.nr_reason === "string") rows.push({ kind: "sub", label: "NR reason", detail: b.nr_reason, value: "" });
  rows.push({ kind: "total", label: "Score", value: score === null ? "NR" : rounded(score) });
  return rows;
}

export function Breakdown({ value, score, fallback }: { value: Json; score: number | null; fallback: ReactNode }) {
  if (!isObj(value)) return <>{fallback}</>;
  if (typeof value.reason === "string" && Object.keys(value).every((k) => k === "reason" || k === "distance_run")) {
    return <p className={css.reason}>Not rated: {value.reason}{asNumber(value.distance_run) !== null && ` (distance run ${pct(value.distance_run)})`}</p>;
  }
  const parts = Array.isArray(value.categories) ? value.categories : Array.isArray(value.sessions) ? value.sessions : null;
  const rows = isObj(value.council) ? councilRows(value.council, value, score)
    : isObj(value.start) && Array.isArray(value.additions) ? sessionRows(value, score)
    : parts && parts.every(isObj) && asNumber(value.mean) !== null ? meanRows(parts as Obj[], value, score) : null;
  if (!rows) return <>{fallback}</>;
  return (
    <table className={css.table}>
      <thead><tr><th scope="col">Step</th><th scope="col">Value</th></tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className={css[r.kind]}>
            <th scope="row"><span className={css.label}>{r.label}</span>{r.detail && <span className={css.detail}>{r.detail}</span>}</th>
            <td className={css.num}>{r.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
