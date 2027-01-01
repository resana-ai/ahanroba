const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Tehran",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export function tehranMinute(instant = new Date()) {
  const parts = Object.fromEntries(clock.formatToParts(instant).map((p) => [p.type, p.value]));
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

/** Resolve a local minute using the offset on that date, including historical clock changes. */
export function tehranInstant(local: string): string | null {
  if (!local) return null;
  const target = Date.parse(`${local}:00Z`);
  if (!Number.isFinite(target)) return null;
  let guess = target;
  for (let pass = 0; pass < 3; pass++) {
    const instant = new Date(guess);
    const observed = tehranMinute(instant);
    if (observed === local) return instant.toISOString();
    guess += target - Date.parse(`${observed}:00Z`);
  }
  return null;
}

export function tehranDay(daysAgo = 0) {
  const today = tehranMinute().slice(0, 10);
  const day = new Date(`${today}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - daysAgo);
  return day.toISOString().slice(0, 10);
}

export function reportRange(from: string, to: string) {
  // Some historic days in Tehran began at 01:00. The API includes both endpoints.
  const start = from && (tehranInstant(`${from}T00:00`) ?? tehranInstant(`${from}T01:00`));
  const end = to && tehranInstant(`${to}T23:59`);
  return {
    from: start || undefined,
    to: end ? end.replace(":00.000Z", ":59.999999Z") : undefined,
  };
}
