"use client";

import { useState, useSyncExternalStore } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ApiError, CURRENCIES, createPlan, type Currency, type PlanStub } from "@/lib/api";
import {
  localToday,
  toTripRequest,
  tripDays,
  validateTrip,
  type TripFormErrors,
  type TripFormValues,
} from "@/lib/validate";

const EMPTY: TripFormValues = {
  destination: "",
  start_date: "",
  end_date: "",
  travelers: "2",
  budget: "",
  currency: "USD",
};

// "Today" only exists in the browser; during server prerender it is "" (no min date yet).
const noSubscribe = () => () => {};

export default function TripForm({ onPlanned }: { onPlanned: (plan: PlanStub) => void }) {
  const today = useSyncExternalStore(noSubscribe, localToday, () => "");
  const [values, setValues] = useState<TripFormValues>(EMPTY);
  const [touched, setTouched] = useState<Partial<Record<keyof TripFormValues, boolean>>>({});
  const [submitted, setSubmitted] = useState(false);
  const [serverErrors, setServerErrors] = useState<TripFormErrors>({});
  const [submitting, setSubmitting] = useState(false);

  const clientErrors = validateTrip(values, today);
  // Show a field's error once the user has left it or tried to submit; server errors always show.
  const errorFor = (field: keyof TripFormValues) =>
    serverErrors[field] ?? ((touched[field] || submitted) && clientErrors[field]) ?? undefined;

  const set = (field: keyof TripFormValues) => (value: string) => {
    setValues((v) => ({ ...v, [field]: value }));
    // Editing a field clears the server's error for it (and the general form error).
    setServerErrors((errs) => ({ ...errs, [field]: undefined, form: undefined }));
  };
  const blur = (field: keyof TripFormValues) => () => setTouched((t) => ({ ...t, [field]: true }));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (Object.keys(clientErrors).length > 0) return;

    setSubmitting(true);
    setServerErrors({});
    try {
      onPlanned(await createPlan(toTripRequest(values)));
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : new ApiError("Unexpected error. Please try again.");
      setServerErrors({ form: apiErr.message, ...apiErr.fieldErrors });
    } finally {
      setSubmitting(false);
    }
  }

  const days = tripDays(values.start_date, values.end_date);
  const showDays = days !== null && !clientErrors.start_date && !clientErrors.end_date;

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="w-full rounded-3xl border border-zinc-200 bg-white p-6 shadow-sm sm:p-8"
    >
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        <Field
          label="Destination"
          hint="City or country, e.g. Istanbul or Japan"
          error={errorFor("destination")}
          className="sm:col-span-2"
        >
          <input
            type="text"
            value={values.destination}
            onChange={(e) => set("destination")(e.target.value)}
            onBlur={blur("destination")}
            placeholder="Where to?"
            autoComplete="off"
            className={inputClass(errorFor("destination"))}
          />
        </Field>

        <Field label="Start date" hint="Your first day there" error={errorFor("start_date")}>
          <input
            type="date"
            value={values.start_date}
            min={today || undefined}
            onChange={(e) => set("start_date")(e.target.value)}
            onBlur={blur("start_date")}
            className={inputClass(errorFor("start_date"))}
          />
        </Field>

        <Field
          label="End date"
          hint={showDays ? `${days} day${days === 1 ? "" : "s"}` : "Up to 30 days"}
          error={errorFor("end_date")}
        >
          <input
            type="date"
            value={values.end_date}
            min={values.start_date || today || undefined}
            onChange={(e) => set("end_date")(e.target.value)}
            onBlur={blur("end_date")}
            className={inputClass(errorFor("end_date"))}
          />
        </Field>

        <Field label="Travelers" hint="1 to 20 people" error={errorFor("travelers")}>
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={20}
            value={values.travelers}
            onChange={(e) => set("travelers")(e.target.value)}
            onBlur={blur("travelers")}
            className={inputClass(errorFor("travelers"))}
          />
        </Field>

        <Field label="Total budget" hint="For the whole group, all costs" error={errorFor("budget")}>
          <div className="flex gap-2">
            <input
              type="number"
              inputMode="decimal"
              min={0}
              step="any"
              value={values.budget}
              onChange={(e) => set("budget")(e.target.value)}
              onBlur={blur("budget")}
              placeholder="2000"
              className={`${inputClass(errorFor("budget"))} min-w-0 flex-1`}
            />
            <select
              aria-label="Currency"
              value={values.currency}
              onChange={(e) => set("currency")(e.target.value as Currency)}
              className={`${inputClass(errorFor("currency"))} w-24`}
            >
              {CURRENCIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </div>
        </Field>
      </div>

      <AnimatePresence>
        {serverErrors.form && (
          <motion.p
            role="alert"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            className="mt-5 overflow-hidden rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700"
          >
            {serverErrors.form}
          </motion.p>
        )}
      </AnimatePresence>

      <motion.button
        type="submit"
        disabled={submitting}
        whileTap={{ scale: 0.98 }}
        className="mt-6 w-full rounded-xl bg-zinc-900 px-5 py-3 font-medium text-white transition-colors hover:bg-zinc-700 disabled:cursor-wait disabled:opacity-60"
      >
        {submitting ? "Planning…" : "Plan my trip"}
      </motion.button>
    </form>
  );
}

function inputClass(error?: string | false) {
  // No width here: inputs stretch to fill the Field column; the budget row sets its own widths.
  return `rounded-xl border bg-white px-3.5 py-2.5 text-zinc-900 outline-none transition placeholder:text-zinc-400 focus:ring-4 ${
    error
      ? "border-rose-400 focus:ring-rose-100"
      : "border-zinc-300 focus:border-zinc-900 focus:ring-zinc-100"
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
  error?: string | false;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={`flex min-w-0 flex-col gap-1.5 ${className}`}>
      <span className="text-sm font-medium text-zinc-700">{label}</span>
      {children}
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={error ? `e:${error}` : `h:${hint}`}
          initial={{ opacity: 0, y: -3 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className={`min-h-5 text-xs ${error ? "text-rose-600" : "text-zinc-500"}`}
        >
          {error || hint}
        </motion.span>
      </AnimatePresence>
    </label>
  );
}
