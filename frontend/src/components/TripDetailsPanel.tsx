"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { useCurrency } from "@/lib/currency";
import { money, shortDate } from "@/lib/format";
import type { TripDetailsErrors, TripDetailsField, TripDetailsValues } from "@/lib/types";
import { tripDays, validateDetails } from "@/lib/validate";

/**
 * The user's own trip settings, under the chat input. All optional: whatever is set here is
 * sent with every message as fixed, and the agent asks about the rest. Currency is app-wide.
 */
export default function TripDetailsPanel({
  values,
  today,
  onChange,
}: {
  values: TripDetailsValues;
  today: string;
  onChange: (values: TripDetailsValues) => void;
}) {
  const [open, setOpen] = useState(false);
  const currency = useCurrency();
  const errors = validateDetails(values, today);
  const summary = summarize(values, errors, currency);

  const set = (field: TripDetailsField) => (e: React.ChangeEvent<HTMLInputElement>) =>
    onChange({ ...values, [field]: e.target.value });
  const days = tripDays(values.start_date, values.end_date);

  return (
    <div className="min-w-0 flex-1">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="inline-flex max-w-full cursor-pointer items-center gap-2 rounded-full border border-line bg-surface px-4 py-2 text-sm transition-colors hover:border-accent focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
      >
        <span className="font-medium">Trip details</span>
        <span className="truncate text-muted">{summary || "Optional"}</span>
        <svg
          aria-hidden
          viewBox="0 0 12 12"
          className={`size-3 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}
        >
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="overflow-hidden"
          >
            <div className="mt-3 rounded-3xl bg-surface p-6 sm:p-8">
              <p className="text-sm text-muted text-pretty">
                Set anything you already know. The agent uses these as they are and asks about the rest.
              </p>
              <div className="mt-5 grid grid-cols-1 gap-x-5 gap-y-4 sm:grid-cols-2">
                <Field label="Destination" error={errors.destination} className="sm:col-span-2">
                  <input
                    type="text"
                    value={values.destination}
                    onChange={set("destination")}
                    placeholder="Anywhere"
                    autoComplete="off"
                    className={inputClass(errors.destination)}
                  />
                </Field>
                <Field label="Depart" error={errors.start_date}>
                  <input
                    type="date"
                    value={values.start_date}
                    min={today || undefined}
                    onChange={set("start_date")}
                    className={inputClass(errors.start_date)}
                  />
                </Field>
                <Field
                  label="Return"
                  hint={days && !errors.end_date && !errors.start_date ? `${days} day${days === 1 ? "" : "s"}` : undefined}
                  error={errors.end_date}
                >
                  <input
                    type="date"
                    value={values.end_date}
                    min={values.start_date || today || undefined}
                    onChange={set("end_date")}
                    className={inputClass(errors.end_date)}
                  />
                </Field>
                <Field label="Travelers" error={errors.travelers}>
                  <input
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={20}
                    value={values.travelers}
                    onChange={set("travelers")}
                    placeholder="2"
                    className={inputClass(errors.travelers)}
                  />
                </Field>
                <Field label={`Total budget (${currency})`} error={errors.budget}>
                  <input
                    type="number"
                    inputMode="decimal"
                    min={0}
                    step="any"
                    value={values.budget}
                    onChange={set("budget")}
                    placeholder="Not set"
                    className={`${inputClass(errors.budget)} tabular-nums`}
                  />
                </Field>
              </div>
              <div className="mt-6 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="cursor-pointer rounded-xl bg-accent px-5 py-2.5 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
                >
                  Done
                </button>
                {summary && (
                  <button
                    type="button"
                    onClick={() =>
                      onChange({ destination: "", start_date: "", end_date: "", travelers: "", budget: "" })
                    }
                    className="cursor-pointer rounded-xl border border-line px-5 py-2.5 font-medium transition-colors hover:border-accent focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
                  >
                    Clear all
                  </button>
                )}
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/** The set, valid values in one line, e.g. "Istanbul · Tue, 10 Dec to Sat, 14 Dec · 2 travelers". */
function summarize(v: TripDetailsValues, errors: TripDetailsErrors, currency: string) {
  const ok = (field: TripDetailsField) => v[field].trim() && !errors[field];
  const parts: string[] = [];
  if (ok("destination")) parts.push(v.destination.trim());
  if (ok("start_date") && ok("end_date")) parts.push(`${shortDate(v.start_date)} to ${shortDate(v.end_date)}`);
  else if (ok("start_date")) parts.push(`from ${shortDate(v.start_date)}`);
  if (ok("travelers")) parts.push(`${v.travelers} traveler${v.travelers === "1" ? "" : "s"}`);
  if (ok("budget")) parts.push(money(Number(v.budget), currency));
  return parts.join(" · ");
}

function inputClass(error?: string) {
  return `w-full rounded-xl border bg-surface px-3.5 py-2.5 text-ink outline-none transition placeholder:text-muted/70 focus:ring-4 ${
    error ? "border-danger focus:ring-danger/20" : "border-line focus:border-accent focus:ring-accent/20"
  }`;
}

function Field({
  label,
  hint,
  error,
  className = "",
  children,
}: {
  label: string;
  hint?: string;
  error?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={`flex min-w-0 flex-col gap-1.5 ${className}`}>
      <span className="text-sm font-medium text-muted">{label}</span>
      {children}
      {(error || hint) && <span className={`text-xs ${error ? "text-danger" : "text-muted"}`}>{error || hint}</span>}
    </label>
  );
}
