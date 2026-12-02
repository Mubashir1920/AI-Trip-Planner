"use client";

import { useId, useState, type ReactNode } from "react";
import { motion } from "motion/react";
import Folded from "@/components/Folded";
import HotelNotes from "@/components/HotelNotes";
import SourceLink from "@/components/SourceLink";
import { duration, flightTime, money, shortDate } from "@/lib/format";
import type { Answers, Currency, FlightOption, HotelOption, TripOutline } from "@/lib/types";

/**
 * The trip's outline (where to stay, a theme per day), shown before the slow day-by-day planning
 * (human in the loop). With live prices, the user picks one of the hotels and flights found.
 * With `onSubmit` the card takes the decision (answers: outline "" = plan the days, text = the
 * change asked for; hotel and flight = the picks' places in the lists); without it, it folds to one
 * line with the decision made (`decision`, null = none yet), which opens to show the outline and picks.
 */
export default function OutlineCard({
  outline,
  decision,
  onSubmit,
}: {
  outline: TripOutline;
  decision: Answers | null;
  onSubmit?: (answers: Answers) => void;
}) {
  const id = useId();
  const [change, setChange] = useState("");
  const [hotel, setHotel] = useState(outline.hotel);
  const [flight, setFlight] = useState(outline.flight);
  const { trip, overview, hotels, flights } = outline;
  const days = overview.day_themes.length;
  const active = Boolean(onSubmit) && decision === null;
  // Once decided, the card shows the picks sent with the decision.
  const shownHotel = active ? hotel : Number(decision?.hotel ?? outline.hotel);
  const shownFlight = active ? flight : Number(decision?.flight ?? outline.flight);

  function submit() {
    const answers: Answers = { outline: change.trim() };
    if (hotels.length > 0) answers.hotel = String(hotel);
    if (flights.length > 0) answers.flight = String(flight);
    onSubmit?.(answers);
  }

  const dates = `${shortDate(trip.start_date)} to ${shortDate(trip.end_date)}, ${days} day${days === 1 ? "" : "s"}`;

  // What the outline holds: shown in full while it's being checked, and when the folded card is opened.
  const body = (
    <>
      <p className="max-w-prose text-pretty">{overview.summary}</p>
      {trip.transport_assumed && (
        <p className="mt-2 max-w-prose text-sm text-muted text-pretty">
          Getting there: {trip.transport}. You didn&apos;t say how you&apos;re travelling, so this is the usual way.
        </p>
      )}

      <div className="mt-6 grid gap-6 sm:grid-cols-2">
        <div className="min-w-0">
          <h4 className="font-semibold">Where to stay</h4>
          {outline.hotels_note && <p className="mt-1 text-sm font-medium">{outline.hotels_note}</p>}
          {hotels.length > 0 ? (
            <>
              <p className="mt-1 text-sm text-muted">
                {active
                  ? "Hotels on Google Hotels, at live prices. Pick one:"
                  : "Live price from Google Hotels"}
              </p>
              <Choices
                name={`${id}-hotel`}
                count={hotels.length}
                picked={shownHotel}
                active={active}
                onPick={setHotel}
                render={(i) => <Hotel hotel={hotels[i]} currency={trip.currency} />}
              />
            </>
          ) : (
            <>
              <p className="mt-1">{overview.accommodation.area}</p>
              <p className="mt-1 text-sm text-muted">
                About {money(overview.accommodation.nightly_cost, trip.currency)} a night for the group ·{" "}
                <SourceLink url={overview.accommodation.source_url} />
              </p>
            </>
          )}
        </div>
        <div className="min-w-0">
          <h4 className="font-semibold">Day by day</h4>
          <ol className="mt-1 flex flex-col gap-1.5">
            {overview.day_themes.map((theme) => (
              <li key={theme.day} className="flex gap-3">
                <span className="w-12 shrink-0 text-sm leading-6 text-muted tabular-nums">Day {theme.day}</span>
                <span className="text-pretty">{theme.title}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>

      {flights.length > 0 && (
        <div className="mt-6">
          <h4 className="font-semibold">Flights</h4>
          <p className="mt-1 text-sm text-muted">
            Live prices from Google Flights, return for {trip.travelers} traveler{trip.travelers === 1 ? "" : "s"}.
            Not part of your budget.{active && " Pick one:"}
          </p>
          <Choices
            name={`${id}-flight`}
            count={flights.length}
            picked={shownFlight}
            active={active}
            onPick={setFlight}
            render={(i) => <Flight flight={flights[i]} currency={trip.currency} />}
          />
        </div>
      )}

    </>
  );

  if (!active) {
    const outcome =
      decision === null
        ? "Not decided"
        : decision.outline
          ? `You asked: ${decision.outline}`
          : "You planned the days from it";
    return (
      <Folded title={`Outline for ${trip.destination}`} note={`${dates}. ${outcome}`} done={decision !== null}>
        {body}
      </Folded>
    );
  }

  return (
    <section className="rounded-3xl border border-accent/25 bg-surface p-6 sm:p-8">
      <p className="text-sm font-medium text-accent">Check the outline</p>
      <h3 className="mt-2 font-wide text-2xl font-semibold">{trip.destination}</h3>
      <p className="mt-1 text-muted">{dates}</p>
      <div className="mt-4">{body}</div>

      <form
        className="mt-6 flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label htmlFor={id} className="text-sm text-muted">
          Want something different? Say what to change, or plan the days as they are.
        </label>
        <input
          id={id}
          type="text"
          autoComplete="off"
          value={change}
          onChange={(e) => setChange(e.target.value)}
          placeholder="What to change (optional)"
          className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-ink outline-none transition placeholder:text-muted/70 focus:border-accent focus:ring-4 focus:ring-accent/20"
        />
        <motion.button
          type="submit"
          whileTap={{ scale: 0.98 }}
          className="cursor-pointer self-start rounded-xl bg-accent px-5 py-3 font-semibold text-on-accent transition-colors hover:bg-accent-hover focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
        >
          {change.trim() ? "Change the outline" : "Plan the days"}
        </motion.button>
      </form>
    </section>
  );
}

/** A list of offers to pick one from while the card is active; afterwards, only the picked one. */
function Choices({
  name,
  count,
  picked,
  active,
  onPick,
  render,
}: {
  name: string;
  count: number;
  picked: number;
  active: boolean;
  onPick: (i: number) => void;
  render: (i: number) => ReactNode;
}) {
  if (!active) return <div className="mt-2 rounded-xl border border-line px-3.5 py-3">{render(picked)}</div>;
  return (
    <div role="radiogroup" className="mt-2 flex flex-col gap-2">
      {Array.from({ length: count }, (_, i) => (
        <label
          key={i}
          className={`flex cursor-pointer gap-3 rounded-xl border px-3.5 py-3 transition-colors ${
            i === picked ? "border-accent bg-accent-soft" : "border-line hover:border-accent/50"
          }`}
        >
          <input
            type="radio"
            name={name}
            checked={i === picked}
            onChange={() => onPick(i)}
            className="mt-1 shrink-0 accent-accent"
          />
          <div className="min-w-0 flex-1">{render(i)}</div>
        </label>
      ))}
    </div>
  );
}

function Hotel({ hotel, currency }: { hotel: HotelOption; currency: Currency }) {
  return (
    <>
      <p className="font-medium text-pretty">{hotel.name}</p>
      <p className="mt-0.5 text-sm text-muted">
        <span className="tabular-nums">{money(hotel.nightly_cost, currency)}</span> a night for {hotel.rooms} room
        {hotel.rooms === 1 ? "" : "s"}
        {hotel.rating > 0 && (
          <>
            {" · "}
            <span className="tabular-nums">
              {hotel.rating.toFixed(1)} ({hotel.reviews.toLocaleString()} reviews)
            </span>
          </>
        )}
        {hotel.location_rating > 0 && (
          <>
            {" · "}
            <span className="tabular-nums">Location {hotel.location_rating.toFixed(1)}</span>
          </>
        )}
        {" · "}
        <SourceLink url={hotel.link} />
      </p>
      <HotelNotes hotel={hotel} />
    </>
  );
}

function Flight({ flight, currency }: { flight: FlightOption; currency: Currency }) {
  return (
    <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
      <div className="min-w-0">
        <p className="font-medium text-pretty">{flight.airline}</p>
        <p className="mt-0.5 text-sm text-muted">
          {flightTime(flight.departs)} → {flightTime(flight.arrives)} · {duration(flight.hours)} ·{" "}
          {flight.stops === 0 ? "Nonstop" : `${flight.stops} stop${flight.stops === 1 ? "" : "s"}`}
        </p>
      </div>
      <p className="shrink-0 font-medium tabular-nums">{money(flight.price, currency)}</p>
    </div>
  );
}
