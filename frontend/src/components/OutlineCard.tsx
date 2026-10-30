"use client";

import { useId, useState } from "react";
import { motion } from "motion/react";
import SourceLink from "@/components/SourceLink";
import { money, shortDate } from "@/lib/format";
import type { TripOutline } from "@/lib/types";

/**
 * The trip's outline (where to stay, a theme per day), shown before the slow day-by-day planning
 * (human in the loop). The user plans the days as they are, or says what to change.
 * With `onSubmit` the card takes that decision ("" = plan the days); without it, it shows the
 * decision made (`decision`: "" = approved, text = the change asked for, null = none yet).
 */
export default function OutlineCard({
  outline,
  decision,
  onSubmit,
}: {
  outline: TripOutline;
  decision: string | null;
  onSubmit?: (change: string) => void;
}) {
  const id = useId();
  const [change, setChange] = useState("");
  const { trip, overview } = outline;
  const days = overview.day_themes.length;
  const active = Boolean(onSubmit) && decision === null;

  return (
    <section className="rounded-3xl border border-accent/25 bg-surface p-6 sm:p-8">
      <p className="text-sm font-medium text-accent">{active ? "Check the outline" : "Outline"}</p>
      <h3 className="mt-2 font-wide text-2xl font-semibold">{trip.destination}</h3>
      <p className="mt-1 text-muted">
        {shortDate(trip.start_date)} to {shortDate(trip.end_date)}, {days} day{days === 1 ? "" : "s"}
      </p>
      <p className="mt-4 max-w-prose text-pretty">{overview.summary}</p>

      <div className="mt-6 grid gap-6 sm:grid-cols-2">
        <div>
          <h4 className="font-semibold">Where to stay</h4>
          <p className="mt-1">{overview.accommodation.area}</p>
          <p className="mt-1 text-sm text-muted">
            About {money(overview.accommodation.nightly_cost, trip.currency)} a night for the group ·{" "}
            <SourceLink url={overview.accommodation.source_url} />
          </p>
        </div>
        <div>
          <h4 className="font-semibold">Day by day</h4>
          <ol className="mt-1 flex flex-col gap-1.5">
            {overview.day_themes.map((theme) => (
              <li key={theme.day} className="flex gap-3">
                <span className="w-12 shrink-0 text-sm leading-6 text-muted tabular-nums">Day {theme.day}</span>
                <span className="text-pretty">{theme.title}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>

      {active ? (
        <form
          className="mt-6 flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            onSubmit?.(change.trim());
          }}
        >
          <label htmlFor={id} className="text-sm text-muted">
            Want something different? Say what to change, or plan the days as they are.
          </label>
          <input
            id={id}
            type="text"
            autoComplete="off"
            value={change}
            onChange={(e) => setChange(e.target.value)}
            placeholder="What to change (optional)"
            className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-ink outline-none transition placeholder:text-muted/70 focus:border-accent focus:ring-4 focus:ring-accent/20"
          />
          <motion.button
            type="submit"
            whileTap={{ scale: 0.98 }}
            className="cursor-pointer self-start rounded-xl bg-accent px-5 py-3 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
          >
            {change.trim() ? "Change the outline" : "Plan the days"}
          </motion.button>
        </form>
      ) : (
        decision !== null && (
          <p className="mt-6 text-sm text-muted">{decision ? `You asked: ${decision}` : "You planned the days from this outline."}</p>
        )
      )}
    </section>
  );
}
