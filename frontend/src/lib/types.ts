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

export type PlanItem = {
  time_of_day: "morning" | "afternoon" | "evening";
  category: "activity" | "food" | "transport";
  title: string;
  description: string;
  estimated_cost: number; // whole group, trip currency
};

export type DayPlan = {
  day: number;
  title: string;
  items: PlanItem[];
};

export type Accommodation = {
  area: string;
  suggestion: string;
  nightly_cost: number; // whole group, trip currency
};

export type Itinerary = {
  summary: string;
  accommodation: Accommodation;
  days: DayPlan[];
  tips: string[];
};

/** Calculated by the backend in Python from the itinerary's estimates. */
export type BudgetBreakdown = {
  accommodation: number;
  food: number;
  activities: number;
  transport: number;
  total: number;
  remaining: number; // negative when over budget
  over_budget: boolean;
};

export type TripPlan = {
  trip: TripRequest;
  itinerary: Itinerary;
  budget: BudgetBreakdown;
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
  | { kind: "done"; plan: TripPlan };

/** Result of the backend health check shown in the footer. */
export type HealthStatus = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "error" };
