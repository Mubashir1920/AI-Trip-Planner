"use client";

import { useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import AgentActivity from "@/components/AgentActivity";
import PlanView from "@/components/PlanView";
import TripForm from "@/components/TripForm";
import { ApiError, createPlan } from "@/lib/api";
import type { PlanStatus, TripRequest } from "@/lib/types";

const reveal = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0 },
  transition: { duration: 0.25, ease: "easeOut" },
} as const;

/** Form on top; the planner's activity, then its plan, appear below it. */
export default function Planner() {
  const [status, setStatus] = useState<PlanStatus>({ kind: "idle" });
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const outputRef = useRef<HTMLDivElement>(null);

  async function run(trip: TripRequest) {
    setStatus({ kind: "working", trip });
    setFieldErrors({});
    // Bring the activity panel into view (it's below the fold on small screens).
    requestAnimationFrame(() => outputRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));

    try {
      setStatus({ kind: "done", plan: await createPlan(trip) });
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : new ApiError("Something unexpected went wrong.");
      const { form, ...fields } = apiErr.fieldErrors;
      setFieldErrors(fields); // shown under the matching form fields
      setStatus({ kind: "failed", trip, message: form ?? apiErr.message, retryable: apiErr.retryable });
    }
  }

  function clearFieldError(field: string) {
    setFieldErrors((errs) => {
      const next = { ...errs };
      delete next[field];
      return next;
    });
  }

  return (
    <div className="flex flex-col gap-6">
      <TripForm
        busy={status.kind === "working"}
        serverErrors={fieldErrors}
        onEdit={clearFieldError}
        onSubmit={run}
      />

      <div ref={outputRef} className="scroll-mt-6">
        <AnimatePresence mode="wait">
          {status.kind === "working" && (
            <motion.div key="working" {...reveal}>
              <AgentActivity trip={status.trip} />
            </motion.div>
          )}

          {status.kind === "failed" && (
            <motion.div
              key="failed"
              {...reveal}
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-danger-soft px-5 py-4 text-danger"
            >
              <span>{status.message}</span>
              {status.retryable && (
                <button
                  onClick={() => run(status.trip)}
                  className="rounded-lg border border-current px-3 py-1.5 text-sm font-medium transition-opacity hover:opacity-80"
                >
                  Try again
                </button>
              )}
            </motion.div>
          )}

          {status.kind === "done" && (
            <motion.div key="done" {...reveal}>
              <PlanView plan={status.plan} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
