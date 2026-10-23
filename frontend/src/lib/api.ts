// All calls to the FastAPI backend go through here.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010";

export type Health = {
  status: string;
  llm_providers: Record<string, boolean>; // provider name -> API key configured
};

// Mirrors backend/app/schemas.py — keep the two in sync.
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

/** Error from the API. `fieldErrors` maps a TripRequest field (or "form") to a message. */
export class ApiError extends Error {
  constructor(
    message: string,
    public fieldErrors: Record<string, string> = {},
  ) {
    super(message);
  }
}

type ValidationDetail = { loc: (string | number)[]; msg: string };

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_URL}/api/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Backend responded ${res.status}`);
  return res.json();
}

export async function createPlan(trip: TripRequest): Promise<PlanStub> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(trip),
    });
  } catch {
    throw new ApiError("Can't reach the server. Is the backend running?");
  }

  if (res.status === 422) {
    // FastAPI validation error: loc is ["body", "<field>"], or just ["body"] for cross-field rules.
    const { detail } = (await res.json()) as { detail: ValidationDetail[] };
    const fieldErrors: Record<string, string> = {};
    for (const { loc, msg } of detail) {
      fieldErrors[String(loc[1] ?? "form")] = msg.replace(/^Value error, /, "");
    }
    throw new ApiError("Please fix the highlighted fields.", fieldErrors);
  }
  if (!res.ok) throw new ApiError(`Something went wrong on the server (${res.status}).`);
  return res.json();
}
