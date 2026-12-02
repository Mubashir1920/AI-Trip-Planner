// Every shared type in the frontend lives here.
// API types mirror backend/app/schemas.py — keep the two in sync.

// ---- API: the trip and its plan ----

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
  origin: string; // where the group starts from; "" when unknown
  transport: string; // how the group gets there and around, from where
  transport_assumed: boolean; // true when transport is the usual way: the user didn't say how they travel
  journey_hours: number; // one way, door to door; 0 when unknown
  journey_source: string; // the web page journey_hours comes from; "" when it's an AI estimate
  journey_km: number; // by road, one way; 0 when unknown or not by road
  journey_km_source: string; // the web page journey_km comes from
  cars: number; // cars the group drives there; 0 when not their own car
  preferences: string; // interests, pace, needs, requests from the chat
  budget_is_estimate: boolean; // true when the agent assumed the minimum budget
  spend_less: boolean; // true when the user asked to spend less: the budget is only a ceiling
};

export type PlanItem = {
  time_of_day: "morning" | "afternoon" | "evening";
  category: "activity" | "food" | "transport";
  title: string;
  description: string;
  estimated_cost: number; // whole group, trip currency
  source_url: string; // the web page the price comes from; "" when it's an AI estimate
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
  source_url: string; // the web page the price comes from; "" when it's an AI estimate
};

export type DayTheme = { day: number; title: string };

/** The agent's outline of the trip, before the days are planned. */
export type TripOverview = {
  summary: string;
  accommodation: Accommodation;
  day_themes: DayTheme[];
  tips: string[];
};

/** A live hotel offer (Google Hotels). */
export type HotelOption = {
  name: string;
  nightly_cost: number; // whole group (all its rooms), trip currency
  rooms: number; // rooms of two
  rating: number; // Google rating out of 5; 0 when it has none
  reviews: number;
  location_rating: number; // Google's rating of where it is, out of 5; 0 when it has none
  nearby: string[]; // places near it, e.g. "Hagia Sophia (5 min walking)"
  review_summary: string; // what travelers say on the web; "" when no reviews were found
  review_url: string; // the page review_summary comes from
  link: string; // the hotel's site, or its Google Hotels search
};

/** A live round-trip flight offer (Google Flights). Not part of the budget. */
export type FlightOption = {
  airline: string; // every airline on the way there
  price: number; // round trip, whole group, trip currency
  stops: number; // on the way there
  hours: number; // on the way there
  departs: string; // local time, "2026-12-10 08:15"
  arrives: string; // local time at the destination
  link: string; // the search on Google Flights
};

/** The outline the agent asks the user to check: pick a hotel and flight, plan the days, or say what to change. */
export type TripOutline = {
  trip: TripRequest;
  overview: TripOverview;
  hotels: HotelOption[]; // live offers; empty without live prices
  flights: FlightOption[]; // live offers when the group flies
  hotel: number; // the hotel picked so far, by its place in hotels
  flight: number;
  hotels_note: string; // why the hotels didn't change as the user asked, e.g. none cheaper were found
};

export type Itinerary = {
  summary: string;
  accommodation: Accommodation;
  days: DayPlan[];
  tips: string[];
};

/** The drive there and back in the group's own car(s), worked out in Python from the road distance and today's petrol price. */
export type Drive = {
  km: number; // one way, by road
  km_per_litre: number; // what a car is assumed to do
  cars: number;
  litres: number; // there and back, all cars
  price_per_litre: number; // petrol, trip currency
  price_date: string; // YYYY-MM-DD the price applies from; "" when the source doesn't say
  cost: number; // there and back, all cars, trip currency
  km_source: string; // the web page the distance comes from
  price_source: string; // the web page the petrol price comes from
};

/** The bus or train there and back, a ticket each way for every traveler, worked out in Python from the fare on the web. */
export type Tickets = {
  mode: "bus" | "train";
  route: string; // the service and its legs, as the source gives them; "" when it doesn't say
  fare: number; // one adult ticket, one way, trip currency
  travelers: number;
  cost: number; // there and back, everyone, trip currency
  source: string; // the web page the fare comes from
};

/** Calculated by the backend in Python from the itinerary's estimates. */
export type BudgetBreakdown = {
  accommodation: number;
  drive: number; // the drive there and back (Drive.cost); 0 without one
  tickets: number; // the bus or train there and back (Tickets.cost); 0 without them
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
  hotel: HotelOption | null; // the picked hotel when the stay is a live price
  flight: FlightOption | null; // the picked flight; not part of the budget
  drive: Drive | null; // the drive there and back when it's worked out from web prices
  tickets: Tickets | null; // the bus or train there and back when it's worked out from the fare on the web
};

// ---- API: chat ----

/**
 * A question from the agent. field is what the backend checks before planning ("destination",
 * "dates", "travelers", "budget", "getting_there", "journey", "place": a destination it doesn't know),
 * or "extra-1", "extra-2"… for the agent's own questions.
 */
/** A place suggested for what the user described; source_url is "" when it's from the AI's own knowledge. */
export type PlaceOption = { name: string; reason: string; source_url: string };

/** options: places to pick from, when the user described a place instead of naming one ([] otherwise). */
export type Question = { field: string; text: string; options: PlaceOption[] };

/** Answers by Question.field. */
export type Answers = Partial<Record<string, string>>;

/** Values the user set in the Trip details panel. All optional; whatever is set is fixed. */
export type TripDetails = {
  destination: string;
  start_date: string | null;
  end_date: string | null;
  travelers: number | null;
  budget: number | null;
};

export type ChatRequest = {
  thread_id: string; // one per conversation
  message?: string;
  answers?: Answers; // answers to the agent's questions
  retry?: boolean; // re-run the step that failed (sent with the turn, in case it wasn't saved)
  details: TripDetails;
  currency: Currency; // the app-wide currency setting
  today?: string; // the user's local date (YYYY-MM-DD)
};

/** One message as the chat shows it. */
export type ChatMessage = {
  id: string;
  role: "user" | "agent";
  text: string;
  questions: Question[]; // the agent is asking these
  answers: Answers | null; // the user's answers to the questions (or outline) before it
  outline: TripOutline | null; // the outline the agent asks the user to check
  plan: TripPlan | null; // the agent's plan
  new_trip: boolean; // in older chats, the first message after "New trip"; the agent started afresh here
};

/** A saved conversation, for restoring the chat after a page reload. */
export type ChatThread = {
  messages: ChatMessage[];
  waiting: boolean; // the agent is waiting for answers to its questions
  details: TripDetails | null;
};

/** A saved chat as the sidebar lists it. */
export type ChatSummary = {
  id: string; // the thread_id
  title: string; // the trip ("Skardu, 12 Dec") once the agent knows it, until then the first message
  updated_at: string; // ISO date-time the last turn started
};

/** A step of the agent's work, shown in the activity panel while it runs. */
export type Step = { id: string; label: string };

/** What /api/chat streams back during one turn. */
export type ChatEvent =
  | ({ type: "step" } & Step)
  | { type: "message"; message: ChatMessage }
  | { type: "waiting" }
  | { type: "error"; message: string }
  | { type: "done" };

export type Health = {
  status: string;
  llm_providers: Record<string, boolean>; // provider name -> API key configured
  web_research: boolean; // Tavily key configured: plans use web prices with links
  live_prices: boolean; // SerpApi key configured: live hotel and flight offers
  memory: "postgres" | "in-memory"; // where conversations are saved
};

// ---- Trip details panel ----

/** Raw panel state: every input is a string until it's validated; "" means not set. */
export type TripDetailsValues = {
  destination: string;
  start_date: string;
  end_date: string;
  travelers: string;
  budget: string;
};

export type TripDetailsField = keyof TripDetailsValues;

export type TripDetailsErrors = Partial<Record<TripDetailsField, string>>;

// ---- UI state ----

/** The color theme on screen: chosen with ThemeToggle, or else the OS setting. */
export type Theme = "light" | "dark";

/** One turn of the chat as sent to the API (the rest of ChatRequest is added by Chat). */
export type ChatTurn = Pick<ChatRequest, "message" | "answers" | "retry">;

/** Where the current turn is: drives the activity panel, the error with "Try again", and the note after Stop. */
export type ChatStatus =
  | { kind: "idle" }
  | { kind: "working"; steps: Step[] }
  | { kind: "failed"; message: string; retry: ChatTurn }
  | { kind: "stopped" };

/** Result of the backend health check shown in the footer. */
export type HealthStatus = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "error" };

/** The saved chats in the sidebar. */
export type ChatListStatus = { kind: "loading" } | { kind: "ok"; chats: ChatSummary[] } | { kind: "error" };
