"use client";

import { useEffect, useState } from "react";
import { Icons } from "@f1/ui";

const BOXES = 'input[name="round"]:not(:disabled)';

// Select all and Run selected (n) for the wall's tick boxes; both submit the calendar's queue form by id.
export function RunSelected({ form }: { form: string }) {
  const [ticked, setTicked] = useState(0);
  useEffect(() => {
    const el = document.getElementById(form) as HTMLFormElement | null;
    if (!el) return;
    const count = () => setTicked(el.querySelectorAll(`${BOXES}:checked`).length);
    count();
    el.addEventListener("change", count);
    return () => el.removeEventListener("change", count);
  }, [form]);
  const selectAll = () => {
    const el = document.getElementById(form);
    const boxes = [...(el?.querySelectorAll<HTMLInputElement>(BOXES) ?? [])];
    const on = boxes.some((b) => !b.checked);
    boxes.forEach((b) => (b.checked = on));
    setTicked(on ? boxes.length : 0);
  };
  return (
    <>
      <button type="button" onClick={selectAll}><Icons.Check size={14} /> Select all</button>
      <button type="submit" form={form} data-primary disabled={ticked === 0}><Icons.Play size={14} /> Run selected ({ticked})</button>
    </>
  );
}
