import type { PlanStub } from "@/lib/types";
import { money, shortDate } from "@/lib/format";

/** The finished plan. Phase 3/4 add the day-by-day itinerary and budget breakdown here. */
export default function PlanView({ plan }: { plan: PlanStub }) {
  const { trip } = plan;

  return (
    <section className="rounded-3xl bg-surface p-6 sm:p-8">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="text-sm font-medium text-ok">Your plan</p>
          <h2 className="mt-1 font-wide text-3xl font-bold tracking-tight sm:text-4xl">{trip.destination}</h2>
          <p className="mt-2 text-muted">
            {shortDate(trip.start_date)} to {shortDate(trip.end_date)}, {plan.days} day{plan.days === 1 ? "" : "s"},{" "}
            {trip.travelers} traveler{trip.travelers === 1 ? "" : "s"}
          </p>
        </div>
        <dl className="flex gap-6">
          <div>
            <dt className="text-sm text-muted">Budget</dt>
            <dd className="font-wide text-2xl font-semibold tabular-nums">{money(trip.budget, trip.currency)}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted">Per person, per day</dt>
            <dd className="font-wide text-2xl font-semibold tabular-nums">
              {money(plan.budget_per_person_per_day, trip.currency)}
            </dd>
          </div>
        </dl>
      </div>

      <p className="mt-8 border-t border-line pt-6 text-muted">{plan.message}</p>
    </section>
  );
}
