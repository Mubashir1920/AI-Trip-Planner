"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import TripForm from "@/components/TripForm";
import type { PlanStub } from "@/lib/api";

// Owns the form -> result flow. Phase 4 replaces the stub card with the real itinerary view.
export default function Planner() {
  const [plan, setPlan] = useState<PlanStub | null>(null);

  return (
    <AnimatePresence mode="wait">
      {plan ? (
        <motion.div
          key="result"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -12 }}
          className="w-full rounded-3xl border border-zinc-200 bg-white p-6 shadow-sm sm:p-8"
        >
          <p className="text-sm font-medium text-emerald-600">Request accepted</p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-zinc-900">
            {plan.trip.destination}
          </h2>
          <p className="mt-2 text-zinc-500">{plan.message}</p>

          <dl className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Stat label="Dates" value={`${plan.trip.start_date} → ${plan.trip.end_date}`} wide />
            <Stat label="Days" value={String(plan.days)} />
            <Stat label="Travelers" value={String(plan.trip.travelers)} />
            <Stat label="Budget" value={money(plan.trip.budget, plan.trip.currency)} />
            <Stat
              label="Per person / day"
              value={money(plan.budget_per_person_per_day, plan.trip.currency)}
            />
          </dl>

          <button
            onClick={() => setPlan(null)}
            className="mt-8 rounded-xl border border-zinc-300 px-5 py-2.5 font-medium text-zinc-700 transition-colors hover:bg-zinc-50"
          >
            Plan another trip
          </button>
        </motion.div>
      ) : (
        <motion.div
          key="form"
          className="w-full"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -12 }}
        >
          <TripForm onPlanned={setPlan} />
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function Stat({ label, value, wide }: { label: string; value: string; wide?: boolean }) {
  return (
    <div className={`rounded-2xl bg-zinc-50 p-4 ${wide ? "col-span-2" : ""}`}>
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-1 font-medium text-zinc-900">{value}</dd>
    </div>
  );
}

function money(amount: number, currency: string) {
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(amount);
}
