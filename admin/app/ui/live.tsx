"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { Snapshot } from "./runs";

type Live = { snap: Snapshot; live: boolean };
const Ctx = createContext<Live | null>(null);

// One live queue connection for the whole admin: the app bar, the deck on the Calendar and the Runs page all read it.
export function LiveQueue({ initial, children }: { initial: Snapshot; children: React.ReactNode }) {
  const [snap, setSnap] = useState(initial);
  const [live, setLive] = useState(false);
  useEffect(() => {
    // EventSource reconnects by itself after a drop; each connection starts with the full current state.
    const source = new EventSource("/api/events");
    source.onopen = () => setLive(true);
    source.onerror = () => setLive(false);
    source.onmessage = (e) => setSnap(JSON.parse(e.data));
    return () => source.close();
  }, []);
  return <Ctx.Provider value={{ snap, live }}>{children}</Ctx.Provider>;
}

export function useLive(): Live {
  const v = useContext(Ctx);
  if (!v) throw new Error("useLive outside LiveQueue");
  return v;
}
