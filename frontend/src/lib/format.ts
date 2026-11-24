/** An amount in whole units, or with up to `decimals` decimals (a petrol price: "PKR 377.91"). */
export function money(amount: number, currency: string, decimals = 0) {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: decimals,
  }).format(amount);
}

/** A flight's local time, "2026-12-10 08:15" -> "Thu, 10 Dec, 08:15". */
export function flightTime(local: string) {
  const [day, time] = local.split(" ");
  return `${shortDate(day)}, ${time}`;
}

/** 9.5 -> "9h 30m" */
export function duration(hours: number) {
  const minutes = Math.round(hours * 60);
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
}

/** "2026-11-10" -> "Tue, 10 Nov" (parsed as a local date, not UTC). `addDays` shifts the date. */
export function shortDate(iso: string, addDays = 0) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d + addDays).toLocaleDateString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}
