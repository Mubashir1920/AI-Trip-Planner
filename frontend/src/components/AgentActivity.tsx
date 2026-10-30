"use client";

import { useEffect, useState } from "react";
import Spinner from "@/components/Spinner";
import type { Step } from "@/lib/types";

// After this long, tell the user the agent is still working (full plans take a while).
const SLOW_AFTER_MS = 8000;

/**
 * The agent's real steps for the current turn, streamed from the graph. The last step is the
 * one running; the ones before it are done.
 */
export default function AgentActivity({ steps }: { steps: Step[] }) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);

  const shown = steps.length > 0 ? steps : [{ id: "send", label: "Sending your message" }];

  return (
    <section aria-live="polite" className="rounded-3xl bg-surface p-6 sm:p-8">
      <h2 className="font-wide text-lg font-semibold">Working on it</h2>
      <ol className="mt-4 flex flex-col gap-3">
        {shown.map((step, i) => {
          const done = i < shown.length - 1;
          return (
            // A step can run more than once (budget → rebalance → budget), so ids aren't unique.
            <li key={i} className={`flex items-center gap-3 ${done ? "text-muted" : ""}`}>
              {done ? (
                <span className="grid size-5 place-items-center rounded-full bg-ok text-xs text-surface">✓</span>
              ) : (
                <Spinner className="size-5 text-accent" />
              )}
              {step.label}
            </li>
          );
        })}
      </ol>
      {slow && (
        <p className="mt-4 text-sm text-muted">Still working. A full plan can take up to a minute.</p>
      )}
    </section>
  );
}
