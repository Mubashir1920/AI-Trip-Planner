"use client";

import { useRef } from "react";
import HotelNotes from "@/components/HotelNotes";
import SourceLink from "@/components/SourceLink";
import type { BudgetBreakdown, DayPlan, Drive, FlightOption, PlanItem, Tickets, TripPlan } from "@/lib/types";
import { duration, flightTime, money, shortDate } from "@/lib/format";

const TIMES: PlanItem["time_of_day"][] = ["morning", "afternoon", "evening"];
const CATEGORY_LABEL: Record<PlanItem["category"], string> = {
  activity: "Activity",
  food: "Food",
  transport: "Transport",
};

/**
 * Prints one plan on its own (the print layout is in globals.css), so the browser's print dialog
 * can save it as a PDF. The page title becomes the PDF's suggested file name.
 */
function printPlan(plan: HTMLElement, title: string) {
  const pageTitle = document.title;
  plan.dataset.printing = "";
  document.title = title;
  window.addEventListener(
    "afterprint",
    () => {
      delete plan.dataset.printing;
      document.title = pageTitle;
    },
    { once: true },
  );
  window.print();
}

/** The finished plan: overview, budget, where to stay, flights, the drive or the bus or train tickets, each day, tips. */
export default function PlanView({ plan }: { plan: TripPlan }) {
  const { trip, itinerary, budget, hotel, flight, drive, tickets } = plan;
  const root = useRef<HTMLDivElement>(null);
  const days = itinerary.days.length;
  const cur = trip.currency;
  const live = Boolean(hotel); // the stay is a live Google Hotels price
  const sourced =
    (!live && Boolean(itinerary.accommodation.source_url)) ||
    itinerary.days.some((day) => day.items.some((item) => item.source_url));

  return (
    <div ref={root} className="flex flex-col gap-6">
      <section className="rounded-3xl bg-surface p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
          <h2 className="font-wide text-3xl font-bold tracking-tight sm:text-4xl">{trip.destination}</h2>
          <button
            type="button"
            onClick={() => root.current && printPlan(root.current, `${trip.destination} trip ${trip.start_date}`)}
            title="Opens the print dialog: choose Save as PDF"
            className="cursor-pointer rounded-full border border-line bg-surface px-4 py-2 text-sm font-medium transition-colors hover:border-accent focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none print:hidden"
          >
            Download PDF
          </button>
        </div>
        <p className="mt-2 text-muted">
          {shortDate(trip.start_date)} to {shortDate(trip.end_date)}, {days} day{days === 1 ? "" : "s"},{" "}
          {trip.travelers} traveler{trip.travelers === 1 ? "" : "s"}
        </p>
        {trip.journey_source && (
          <p className="mt-1 text-sm text-muted">
            About {Math.round(trip.journey_hours)} hours each way from {trip.origin} ·{" "}
            <SourceLink url={trip.journey_source} />
          </p>
        )}
        <p className="mt-4 max-w-prose text-pretty">{itinerary.summary}</p>
      </section>

      <div className="grid gap-6 md:grid-cols-2 print:grid-cols-2">
        <BudgetSummary
          budget={budget}
          limit={trip.budget}
          estimated={trip.budget_is_estimate}
          live={live}
          sourced={sourced}
          driven={Boolean(drive)}
          ticketed={Boolean(tickets)}
          flight={flight}
          travelers={trip.travelers}
          currency={cur}
        />

        <section className="rounded-3xl bg-surface p-6 sm:p-8">
          <h3 className="font-wide text-lg font-semibold">Where to stay</h3>
          <p className="mt-3 text-xl font-semibold">{itinerary.accommodation.area}</p>
          <p className="mt-1 text-muted">{itinerary.accommodation.suggestion}</p>
          {hotel && <HotelNotes hotel={hotel} />}
          <p className="mt-4 text-sm text-muted">
            {live ? "" : "About "}
            {money(itinerary.accommodation.nightly_cost, cur)} a night for the group ·{" "}
            {live && <span className="font-medium text-ok">Live price · </span>}
            <SourceLink url={itinerary.accommodation.source_url} />
          </p>
        </section>
      </div>

      {flight && <FlightCard flight={flight} travelers={trip.travelers} currency={cur} />}
      {drive && <DriveCard drive={drive} from={trip.origin} to={trip.destination} currency={cur} />}
      {tickets && <TicketsCard tickets={tickets} from={trip.origin} to={trip.destination} currency={cur} />}

      {itinerary.days.map((day) => (
        <DayCard key={day.day} day={day} date={shortDate(trip.start_date, day.day - 1)} currency={cur} />
      ))}

      {itinerary.tips.length > 0 && (
        <section className="rounded-3xl bg-surface p-6 sm:p-8">
          <h3 className="font-wide text-lg font-semibold">Tips to save money</h3>
          <ul className="mt-3 flex list-disc flex-col gap-2 pl-5 text-muted marker:text-accent">
            {itinerary.tips.map((tip) => (
              <li key={tip}>{tip}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function BudgetSummary({
  budget,
  limit,
  estimated,
  live,
  sourced,
  driven,
  ticketed,
  flight,
  travelers,
  currency,
}: {
  budget: BudgetBreakdown;
  limit: number;
  estimated: boolean; // the user didn't give a budget: the plan's total is the minimum the trip needs
  live: boolean; // the stay is a live hotel price
  sourced: boolean; // some prices come from web research
  driven: boolean; // the drive there and back is worked out from today's petrol price
  ticketed: boolean; // the bus or train there and back is worked out from the fare on the web
  flight: FlightOption | null; // shown apart: the budget doesn't cover flights
  travelers: number;
  currency: string;
}) {
  const others = sourced
    ? "prices with a link come from web research; the rest are AI estimates"
    : "prices are AI estimates";
  const note = live
    ? `The stay is a live price from Google Hotels; other ${others}.`
    : sourced
      ? "Prices with a link come from web research; the rest are AI estimates. None are live quotes."
      : `${driven || ticketed ? "Other" : "All"} prices are AI estimates, not live quotes.`;
  const journeyNote = driven
    ? "The drive is worked out from the road distance and today's petrol price. "
    : ticketed
      ? "The tickets there and back are worked out from the fare on the web. "
      : "";

  const rows: [string, number][] = [
    ["Stay", budget.accommodation],
    ...(budget.drive + budget.tickets > 0 ? [["Getting there", budget.drive + budget.tickets] as [string, number]] : []),
    ["Food", budget.food],
    ["Activities", budget.activities],
    ["Transport", budget.transport],
  ];

  return (
    <section className="rounded-3xl bg-surface p-6 sm:p-8">
      <h3 className="font-wide text-lg font-semibold">Budget</h3>
      <p className="mt-3 font-wide text-3xl font-semibold tabular-nums">
        {money(budget.total, currency)}
        {!estimated && (
          <span className="ml-2 font-sans text-base font-normal text-muted">of {money(limit, currency)}</span>
        )}
      </p>
      {estimated ? (
        <p className="mt-1 text-sm text-muted">The minimum this trip needs: you didn&apos;t give a budget.</p>
      ) : (
        <p className={`mt-1 text-sm font-medium ${budget.over_budget ? "text-danger" : "text-ok"}`}>
          {budget.over_budget
            ? `Over budget by ${money(-budget.remaining, currency)}`
            : `${money(budget.remaining, currency)} left over`}
        </p>
      )}
      {flight && (
        <p className="mt-1 text-sm text-muted">
          Flights not included: <span className="tabular-nums">{money(flight.price, currency)}</span> return for{" "}
          {travelers} traveler{travelers === 1 ? "" : "s"}.
        </p>
      )}

      <dl className="mt-5 flex flex-col gap-3">
        {rows.map(([label, amount]) => (
          <div key={label}>
            <div className="flex justify-between text-sm">
              <dt className="text-muted">{label}</dt>
              <dd className="tabular-nums">{money(amount, currency)}</dd>
            </div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-accent-soft">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${budget.total > 0 ? (amount / budget.total) * 100 : 0}%` }}
              />
            </div>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-xs text-muted">
        {journeyNote}
        {note}
      </p>
    </section>
  );
}

function FlightCard({ flight, travelers, currency }: { flight: FlightOption; travelers: number; currency: string }) {
  return (
    <section className="rounded-3xl bg-surface p-6 sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="font-wide text-lg font-semibold">Flights</h3>
        <p className="text-sm text-muted">Not part of the budget</p>
      </div>
      <div className="mt-3 flex flex-wrap justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="text-xl font-semibold text-pretty">{flight.airline}</p>
          <p className="mt-1 text-muted">
            Out {flightTime(flight.departs)}, lands {flightTime(flight.arrives)} · {duration(flight.hours)} ·{" "}
            {flight.stops === 0 ? "Nonstop" : `${flight.stops} stop${flight.stops === 1 ? "" : "s"}`}
          </p>
        </div>
        <div className="shrink-0 sm:text-right">
          <p className="font-wide text-2xl font-semibold tabular-nums">{money(flight.price, currency)}</p>
          <p className="text-sm text-muted">
            return for {travelers} traveler{travelers === 1 ? "" : "s"}
          </p>
        </div>
      </div>
      <p className="mt-4 text-sm text-muted">
        <span className="font-medium text-ok">Live price</span> · the flight home is on your last day ·{" "}
        {flight.link ? (
          <a
            href={flight.link}
            target="_blank"
            rel="noreferrer"
            className="underline decoration-dotted underline-offset-2 transition-colors hover:text-accent"
          >
            See times and book on Google Flights
          </a>
        ) : (
          "Google Flights"
        )}
      </p>
    </section>
  );
}

function DriveCard({ drive, from, to, currency }: { drive: Drive; from: string; to: string; currency: string }) {
  const cars = drive.cars === 1 ? "1 car" : `${drive.cars} cars`;
  return (
    <section className="rounded-3xl bg-surface p-6 sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="font-wide text-lg font-semibold">Getting there</h3>
        <p className="text-sm text-muted">Worked out from today&apos;s petrol price</p>
      </div>
      <div className="mt-3 flex flex-wrap justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="text-xl font-semibold text-pretty">
            Drive {from} to {to} and back
          </p>
          <p className="mt-1 text-muted tabular-nums">
            {Math.round(drive.km)} km each way · {cars} at about {drive.km_per_litre} km a litre · {drive.litres}{" "}
            litres
          </p>
        </div>
        <div className="shrink-0 sm:text-right">
          <p className="font-wide text-2xl font-semibold tabular-nums">{money(drive.cost, currency)}</p>
          <p className="text-sm text-muted">petrol, there and back</p>
        </div>
      </div>
      <p className="mt-4 text-sm text-muted">
        Petrol at <span className="tabular-nums">{money(drive.price_per_litre, currency, 2)}</span> a litre
        {drive.price_date && ` from ${shortDate(drive.price_date)}`} · <SourceLink url={drive.price_source} /> ·
        Distance: <SourceLink url={drive.km_source} />
      </p>
    </section>
  );
}

function TicketsCard({ tickets, from, to, currency }: { tickets: Tickets; from: string; to: string; currency: string }) {
  const mode = tickets.mode === "bus" ? "Bus" : "Train";
  const people = `${tickets.travelers} traveler${tickets.travelers === 1 ? "" : "s"}`;
  return (
    <section className="rounded-3xl bg-surface p-6 sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="font-wide text-lg font-semibold">Getting there</h3>
        <p className="text-sm text-muted">Worked out from the fare on the web</p>
      </div>
      <div className="mt-3 flex flex-wrap justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="text-xl font-semibold text-pretty">
            {mode} {from} to {to} and back
          </p>
          <p className="mt-1 text-muted text-pretty">
            {tickets.route && `${tickets.route} · `}a ticket each way for {people}
          </p>
        </div>
        <div className="shrink-0 sm:text-right">
          <p className="font-wide text-2xl font-semibold tabular-nums">{money(tickets.cost, currency)}</p>
          <p className="text-sm text-muted">tickets, there and back</p>
        </div>
      </div>
      <p className="mt-4 text-sm text-muted">
        <span className="tabular-nums">{money(tickets.fare, currency)}</span> a ticket, one way ·{" "}
        <SourceLink url={tickets.source} />
      </p>
    </section>
  );
}

function DayCard({ day, date, currency }: { day: DayPlan; date: string; currency: string }) {
  return (
    <section className="rounded-3xl bg-surface p-6 sm:p-8">
      <p className="text-sm text-muted">
        Day {day.day}, {date}
      </p>
      <h3 className="font-wide text-xl font-semibold">{day.title}</h3>

      <div className="mt-5 flex flex-col gap-5">
        {TIMES.map((time) => {
          const items = day.items.filter((item) => item.time_of_day === time);
          if (items.length === 0) return null;
          return (
            <div key={time} className="grid gap-2 sm:grid-cols-[7rem_1fr]">
              <p className="text-sm font-medium capitalize text-accent">{time}</p>
              <ul className="flex flex-col divide-y divide-line">
                {items.map((item, i) => (
                  <li key={i} className="flex justify-between gap-4 py-2 first:pt-0">
                    <div>
                      <p className="font-medium">{item.title}</p>
                      <p className="text-sm text-muted">{item.description}</p>
                      <p className="mt-0.5 text-xs text-muted">
                        {CATEGORY_LABEL[item.category]}
                        {/* A free item has no price to estimate: only a priced one says where its price comes from. */}
                        {(item.estimated_cost > 0 || item.source_url) && (
                          <>
                            {" · "}
                            <SourceLink url={item.source_url} />
                          </>
                        )}
                      </p>
                    </div>
                    <p className="shrink-0 tabular-nums">
                      {item.estimated_cost > 0 ? money(item.estimated_cost, currency) : "Free"}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
}
