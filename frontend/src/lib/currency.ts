import { useSyncExternalStore } from "react";
import { CURRENCIES, type Currency } from "@/lib/types";

// The app-wide currency: chosen in the top bar, saved in this browser, used for every trip.
const STORAGE_KEY = "currency";
export const DEFAULT_CURRENCY: Currency = "PKR";

const listeners = new Set<() => void>();

function savedCurrency(): Currency {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && (CURRENCIES as readonly string[]).includes(saved)) return saved as Currency;
  } catch {} // storage blocked: use the default
  return DEFAULT_CURRENCY;
}

function subscribe(onChange: () => void) {
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
  };
}

export function setCurrency(currency: Currency) {
  try {
    localStorage.setItem(STORAGE_KEY, currency);
  } catch {} // storage blocked: the choice still applies until the page reloads
  listeners.forEach((onChange) => onChange());
}

/** The current currency; re-renders the component when it changes. The server renders the default. */
export function useCurrency(): Currency {
  return useSyncExternalStore(subscribe, savedCurrency, () => DEFAULT_CURRENCY);
}
