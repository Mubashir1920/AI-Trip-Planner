"use client";

import { useState, useSyncExternalStore } from "react";
import { AnimatePresence, motion } from "motion/react";
import Spinner from "@/components/Spinner";
import Ticket from "@/components/Ticket";
import { money } from "@/lib/format";
import {
  CURRENCIES,
  type Currency,
  type TripFormField,
  type TripFormValues,
  type TripRequest,
} from "@/lib/types";
import { localToday, toTripRequest, tripDays, validateTrip } from "@/lib/validate";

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

/** Collects and validates trip details. Sending the request is the parent's job. */
export default function TripForm({
  busy,
  serverErrors,
  onEdit,
  onSubmit,
}: {
  busy: boolean;
  serverErrors: Record<string, string>; // field -> message from the API's validation
  onEdit: (field: TripFormField) => void;
  onSubmit: (trip: TripRequest) => void;
}) {
  const today = useSyncExternalStore(noSubscribe, localToday, () => "");
  const [values, setValues] = useState<TripFormValues>(EMPTY);
  const [touched, setTouched] = useState<Partial<Record<TripFormField, boolean>>>({});
  const [submitted, setSubmitted] = useState(false);

  const clientErrors = validateTrip(values, today);
  // Show a field's error once the user has left it or tried to submit; server errors always show.
  const errorFor = (field: TripFormField) =>
    serverErrors[field] ?? ((touched[field] || submitted) && clientErrors[field]) ?? undefined;

  const set = (field: TripFormField) => (value: string) => {
    setValues((v) => ({ ...v, [field]: value }));
    onEdit(field);
  };
  const blur = (field: TripFormField) => () => setTouched((t) => ({ ...t, [field]: true }));

  const days = tripDays(values.start_date, values.end_date);
  const datesValid = days !== null && !clientErrors.start_date && !clientErrors.end_date;
  const perDay =
    datesValid && !clientErrors.budget && !clientErrors.travelers
      ? Number(values.budget) / Number(values.travelers) / days
      : null;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        setSubmitted(true);
        if (Object.keys(clientErrors).length === 0) onSubmit(toTripRequest(values));
      }}
      noValidate
      aria-busy={busy}
    >
      <fieldset disabled={busy} className="contents">
        <Ticket
          main={
            <div className="grid grid-cols-1 gap-x-5 gap-y-4 sm:grid-cols-2">
              <FormField
                label="Destination"
                hint="A city or a country, like Istanbul or Japan"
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
                  className={`${inputClass(errorFor("destination"))} font-wide text-xl font-semibold`}
                />
              </FormField>

              <FormField label="Depart" hint="Your first day there" error={errorFor("start_date")}>
                <input
                  type="date"
                  value={values.start_date}
                  min={today || undefined}
                  onChange={(e) => set("start_date")(e.target.value)}
                  onBlur={blur("start_date")}
                  className={inputClass(errorFor("start_date"))}
                />
              </FormField>

              <FormField
                label="Return"
                hint={datesValid ? `${days} day${days === 1 ? "" : "s"} in total` : "Trips of up to 30 days"}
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
              </FormField>

              <FormField label="Travelers" hint="Everyone sharing the budget, 1 to 20" error={errorFor("travelers")}>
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
              </FormField>
            </div>
          }
          stub={
            <div className="flex flex-1 flex-col gap-4">
              <FormField label="Total budget" hint="Stay, food, activities and local transport" error={errorFor("budget")}>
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
                    className={`${inputClass(errorFor("budget"))} min-w-0 flex-1 tabular-nums`}
                  />
                  <select
                    aria-label="Currency"
                    value={values.currency}
                    onChange={(e) => set("currency")(e.target.value as Currency)}
                    className={`${inputClass(errorFor("currency"))} w-22 shrink-0`}
                  >
                    {CURRENCIES.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </div>
              </FormField>

              <div className="rounded-2xl bg-accent-soft px-4 py-3">
                <p className="text-sm text-muted">Per person, per day</p>
                <p className="font-wide text-2xl font-semibold tabular-nums">
                  {perDay !== null ? money(perDay, values.currency) : "—"}
                </p>
              </div>

              <motion.button
                type="submit"
                whileTap={{ scale: 0.98 }}
                className="mt-auto flex items-center justify-center gap-2 rounded-xl bg-accent px-5 py-3 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-accent/30 disabled:cursor-wait disabled:opacity-70"
              >
                {busy && <Spinner />}
                {busy ? "Planning…" : "Plan my trip"}
              </motion.button>
            </div>
          }
        />
      </fieldset>
    </form>
  );
}

function inputClass(error?: string | false) {
  // No width here: inputs stretch to fill the FormField column; the budget row sets its own widths.
  return `rounded-xl border bg-surface px-3.5 py-2.5 text-ink outline-none transition placeholder:text-muted/70 focus:ring-4 disabled:opacity-60 ${
    error ? "border-danger focus:ring-danger/20" : "border-line focus:border-accent focus:ring-accent/20"
  }`;
}

function FormField({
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
      <span className="text-sm font-medium text-muted">{label}</span>
      {children}
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={error ? `e:${error}` : `h:${hint}`}
          initial={{ opacity: 0, y: -3 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className={`min-h-5 text-xs ${error ? "text-danger" : "text-muted"}`}
        >
          {error || hint}
        </motion.span>
      </AnimatePresence>
    </label>
  );
}
