// Every shared type in the frontend lives here.
// API types mirror backend/app/schemas.py — keep the two in sync.

// ---- API: request / response ----

export const CURRENCIES = ["USD", "EUR", "GBP", "PKR", "AED", "SAR", "INR", "TRY", "JPY"] as const;
export type Currency = (typeof CURRENCIES)[number];
export const MAX_TRIP_DAYS = 30;

export type TripRequest = {
  destination: string;
  start_date: string; // YYYY-MM-DD
  end_date: string;
  travelers: number;
  budget: number;
  currency: Currency;
};

export type PlanStub = {
  message: string;
  trip: TripRequest;
  days: number;
  budget_per_person_per_day: number;
};

export type Health = {
  status: string;
  llm_providers: Record<string, boolean>; // provider name -> API key configured
};

/** One entry of FastAPI's 422 response: loc is ["body", "<field>"], or ["body"] for cross-field rules. */
export type ValidationDetail = { loc: (string | number)[]; msg: string };

// ---- Trip form ----

/** Raw form state: every input is a string until it's validated. */
export type TripFormValues = {
  destination: string;
  start_date: string;
  end_date: string;
  travelers: string;
  budget: string;
  currency: Currency;
};

export type TripFormField = keyof TripFormValues;

export type TripFormErrors = Partial<Record<TripFormField | "form", string>>;

// ---- UI state ----

/** Where a planning request is: drives what Planner shows under the form. */
export type PlanStatus =
  | { kind: "idle" }
  | { kind: "working"; trip: TripRequest }
  | { kind: "failed"; trip: TripRequest; message: string; retryable: boolean }
  | { kind: "done"; plan: PlanStub };

/** Result of the backend health check shown in the footer. */
export type HealthStatus = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "error" };
