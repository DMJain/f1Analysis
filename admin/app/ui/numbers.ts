// Numbers as the review shows them: one rounding, one typographic minus (U+2212), one dash for "none".

/** A JSON value if it is a number, else null. */
export const asNumber = (v: unknown) => (typeof v === "number" ? v : null);

/** Rounded to at most two decimals, trailing zeros dropped: 0.3333 → "0.33", 2.5 → "2.5". */
export const rounded = (v: number) => String(Math.round(v * 100) / 100);

/** With its sign: "+1.5", "−0.5" (typographic minus), "0". */
export const signed = (v: number) => (v > 0 ? `+${rounded(v)}` : v < 0 ? `−${rounded(-v)}` : "0");

/** The number, or an em dash when there is none. */
export const orDash = (v: number | null) => (v === null ? "—" : String(v));
