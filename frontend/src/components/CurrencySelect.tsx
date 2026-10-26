"use client";

import { setCurrency, useCurrency } from "@/lib/currency";
import { CURRENCIES, type Currency } from "@/lib/types";

/** The app-wide currency, top right: every budget and plan uses it, so the agent never asks. */
export default function CurrencySelect() {
  const currency = useCurrency();

  return (
    <label className="relative block">
      <span className="sr-only">Currency</span>
      <select
        value={currency}
        onChange={(e) => setCurrency(e.target.value as Currency)}
        className="h-11 cursor-pointer appearance-none rounded-full border border-line bg-surface pr-9 pl-4 text-sm font-semibold text-ink shadow-[0_1px_2px_rgb(20_33_61/0.06),0_8px_24px_-8px_rgb(20_33_61/0.18)] transition-colors hover:text-accent focus-visible:ring-4 focus-visible:ring-accent/30 focus-visible:outline-none"
      >
        {CURRENCIES.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </select>
      <svg
        aria-hidden
        viewBox="0 0 12 12"
        className="pointer-events-none absolute top-1/2 right-3.5 size-3 -translate-y-1/2 text-muted"
      >
        <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    </label>
  );
}
