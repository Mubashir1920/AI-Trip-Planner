import { useSyncExternalStore } from "react";
import {
  MAX_TRIP_DAYS,
  type TripDetails,
  type TripDetailsErrors,
  type TripDetailsValues,
} from "@/lib/types";

/** Local date as YYYY-MM-DD (toISOString would give the UTC date). */
export function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const noSubscribe = () => () => {};

/** Today in the browser. "Today" doesn't exist during the server prerender, so it's "" there. */
export function useToday(): string {
  return useSyncExternalStore(noSubscribe, localToday, () => "");
}

/** Inclusive day count between two YYYY-MM-DD dates, or null if either is missing. */
export function tripDays(start: string, end: string): number | null {
  if (!start || !end) return null;
  const ms = Date.parse(end) - Date.parse(start);
  return Math.round(ms / 86_400_000) + 1;
}

/**
 * Checks the Trip details panel. Every field is optional, so only values that are filled in are
 * checked, with the same rules as TripRequest on the backend.
 */
export function validateDetails(v: TripDetailsValues, today: string): TripDetailsErrors {
  const errors: TripDetailsErrors = {};

  const destination = v.destination.trim();
  if (destination && destination.length < 2) errors.destination = "Enter a city or country.";
  else if (destination.length > 100) errors.destination = "Keep it under 100 characters.";

  if (v.start_date && today && v.start_date < today) errors.start_date = "Start date can't be in the past.";

  if (v.start_date && v.end_date) {
    if (v.end_date < v.start_date) errors.end_date = "End date must be on or after the start date.";
    else if ((tripDays(v.start_date, v.end_date) ?? 0) > MAX_TRIP_DAYS)
      errors.end_date = `Trips can be at most ${MAX_TRIP_DAYS} days.`;
  }

  if (v.travelers) {
    const travelers = Number(v.travelers);
    if (!Number.isInteger(travelers) || travelers < 1 || travelers > 20)
      errors.travelers = "Between 1 and 20 travelers.";
  }

  if (v.budget) {
    const budget = Number(v.budget);
    if (!Number.isFinite(budget) || budget <= 0) errors.budget = "Enter a budget above 0.";
  }

  return errors;
}

/** The panel's filled-in, valid values as the API expects them; blank or invalid ones are left out. */
export function toTripDetails(v: TripDetailsValues, errors: TripDetailsErrors): TripDetails {
  const keep = (field: keyof TripDetailsValues) => (v[field].trim() && !errors[field] ? v[field].trim() : "");
  return {
    destination: keep("destination"),
    start_date: keep("start_date") || null,
    end_date: keep("end_date") || null,
    travelers: keep("travelers") ? Number(v.travelers) : null,
    budget: keep("budget") ? Number(v.budget) : null,
  };
}

/** Panel values from saved details (when a conversation is restored). */
export function fromTripDetails(d: TripDetails): TripDetailsValues {
  return {
    destination: d.destination,
    start_date: d.start_date ?? "",
    end_date: d.end_date ?? "",
    travelers: d.travelers?.toString() ?? "",
    budget: d.budget?.toString() ?? "",
  };
}
