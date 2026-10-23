"use client";

import { useEffect, useState } from "react";
import Spinner from "@/components/Spinner";
import type { TripRequest } from "@/lib/types";

// After this long, tell the user the planner is still working (LLM plans take a while).
const SLOW_AFTER_MS = 3000;

/**
 * What the planner is doing while the user waits.
 * For now the steps are what the browser knows; Phase 7 streams real steps from each graph node.
 */
export default function AgentActivity({ trip }: { trip: TripRequest }) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);

  const steps = [
    { label: `Sent your trip to ${trip.destination}`, done: true },
    { label: "Drafting your day-by-day plan", done: false },
  ];

  return (
    <section aria-live="polite" className="rounded-3xl bg-surface p-6 sm:p-8">
      <h2 className="font-wide text-xl font-semibold">Planning your trip</h2>
      <ol className="mt-4 flex flex-col gap-3">
        {steps.map((step) => (
          <li key={step.label} className={`flex items-center gap-3 ${step.done ? "text-muted" : ""}`}>
            {step.done ? (
              <span className="grid size-5 place-items-center rounded-full bg-ok text-xs text-surface">✓</span>
            ) : (
              <Spinner className="size-5 text-accent" />
            )}
            {step.label}
          </li>
        ))}
      </ol>
      {slow && (
        <p className="mt-4 text-sm text-muted">Still working. Detailed plans can take up to 30 seconds.</p>
      )}
    </section>
  );
}
