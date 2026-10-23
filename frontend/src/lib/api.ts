// All calls to the FastAPI backend go through here.
import type { Health, TripPlan, TripRequest, ValidationDetail } from "@/lib/types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010";

/**
 * Error from the API. `fieldErrors` maps a TripRequest field (or "form") to a message.
 * `retryable` is true when sending the same request again might work (network / server errors),
 * false when the input itself must change (validation errors).
 */
export class ApiError extends Error {
  constructor(
    message: string,
    public fieldErrors: Record<string, string> = {},
    public retryable = true,
  ) {
    super(message);
  }
}

export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_URL}/api/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Backend responded ${res.status}`);
  return res.json();
}

export async function createPlan(trip: TripRequest): Promise<TripPlan> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(trip),
    });
  } catch {
    throw new ApiError("Couldn't reach the planner. Check that the backend is running, then try again.");
  }

  if (res.status === 422) {
    // FastAPI validation error: map each detail to its form field ("form" when it has none).
    const { detail } = (await res.json()) as { detail: ValidationDetail[] };
    const fieldErrors: Record<string, string> = {};
    for (const { loc, msg } of detail) {
      fieldErrors[String(loc[1] ?? "form")] = msg.replace(/^Value error, /, "");
    }
    throw new ApiError("Some details need fixing before we can plan.", fieldErrors, false);
  }
  if (!res.ok) {
    // The backend sends a user-facing message in `detail` (e.g. when the AI planner fails).
    const body = await res.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new ApiError(detail ?? `The planner hit an error (${res.status}). Try again in a moment.`);
  }
  return res.json();
}
