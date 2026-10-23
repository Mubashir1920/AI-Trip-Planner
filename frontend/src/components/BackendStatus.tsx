"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { getHealth, type Health } from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; health: Health }
  | { kind: "error"; message: string };

export default function BackendStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    getHealth()
      .then((health) => setState({ kind: "ok", health }))
      .catch((err: Error) => setState({ kind: "error", message: err.message }));
  }, []);

  const dot =
    state.kind === "ok" ? "bg-emerald-500" : state.kind === "error" ? "bg-rose-500" : "bg-zinc-400";

  return (
    <div className="inline-flex items-center gap-2.5 rounded-full border border-zinc-200 bg-white/70 px-4 py-2 text-sm text-zinc-600 backdrop-blur">
      <span className="relative flex size-2">
        {state.kind === "loading" && (
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-zinc-400 opacity-75" />
        )}
        <span className={`relative inline-flex size-2 rounded-full ${dot}`} />
      </span>
      <AnimatePresence mode="wait">
        <motion.span
          key={state.kind}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.2 }}
        >
          {state.kind === "loading" && "Connecting to backend…"}
          {state.kind === "ok" &&
            `Backend connected · ${Object.entries(state.health.llm_providers)
              .map(([name, configured]) => `${name} ${configured ? "✓" : "(no key)"}`)
              .join(" · ")}`}
          {state.kind === "error" && `Backend unreachable — ${state.message}`}
        </motion.span>
      </AnimatePresence>
    </div>
  );
}
