import { MAX_TRIP_DAYS, type Currency, type TripRequest } from "@/lib/api";

// Raw form state: every input is a string until it's validated.
export type TripFormValues = {
  destination: string;
  start_date: string;
  end_date: string;
  travelers: string;
  budget: string;
  currency: Currency;
};

export type TripFormErrors = Partial<Record<keyof TripFormValues | "form", string>>;

/** Local date as YYYY-MM-DD (toISOString would give the UTC date). */
export function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Inclusive day count between two YYYY-MM-DD dates, or null if either is missing. */
export function tripDays(start: string, end: string): number | null {
  if (!start || !end) return null;
  const ms = Date.parse(end) - Date.parse(start);
  return Math.round(ms / 86_400_000) + 1;
}

/** Same rules as TripRequest on the backend, so most mistakes are caught before a request. */
export function validateTrip(v: TripFormValues, today: string): TripFormErrors {
  const errors: TripFormErrors = {};

  const destination = v.destination.trim();
  if (destination.length < 2) errors.destination = "Enter a city or country.";
  else if (destination.length > 100) errors.destination = "Keep it under 100 characters.";

  if (!v.start_date) errors.start_date = "Pick a start date.";
  else if (v.start_date < today) errors.start_date = "Start date can't be in the past.";

  if (!v.end_date) errors.end_date = "Pick an end date.";
  else if (v.start_date && v.end_date < v.start_date)
    errors.end_date = "End date must be on or after the start date.";
  else if ((tripDays(v.start_date, v.end_date) ?? 0) > MAX_TRIP_DAYS)
    errors.end_date = `Trips can be at most ${MAX_TRIP_DAYS} days.`;

  const travelers = Number(v.travelers);
  if (!Number.isInteger(travelers) || travelers < 1 || travelers > 20)
    errors.travelers = "Between 1 and 20 travelers.";

  const budget = Number(v.budget);
  if (!v.budget || !Number.isFinite(budget) || budget <= 0) errors.budget = "Enter a budget above 0.";

  return errors;
}

export function toTripRequest(v: TripFormValues): TripRequest {
  return {
    destination: v.destination.trim(),
    start_date: v.start_date,
    end_date: v.end_date,
    travelers: Number(v.travelers),
    budget: Number(v.budget),
    currency: v.currency,
  };
}
