export const formatTime = (
  value: string | null,
  timezone = "Europe/Istanbul",
) =>
  value
    ? new Intl.DateTimeFormat("en-GB", {
        timeZone: timezone,
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(value))
    : "Not configured";

export const calendarTime = (value: string | null, timezone = 'Europe/Istanbul') => value
  ? new Intl.DateTimeFormat('tr-TR', {timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', timeZoneName: 'shortOffset'}).format(new Date(value))
  : 'Belirtilmedi';
export function localValue(value: string | null, timezone: string) {
  if (!value) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(value));
  const get = (key: string) => parts.find((p) => p.type === key)?.value;
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}
export function zonedISO(value: string, timezone: string) {
  const desired = new Date(value + ":00Z").getTime();
  let stamp = desired;
  for (let i = 0; i < 3; i++) {
    const displayed = new Date(
      localValue(new Date(stamp).toISOString(), timezone) + ":00Z",
    ).getTime();
    stamp += desired - displayed;
  }
  if (
    !Number.isFinite(stamp) ||
    localValue(new Date(stamp).toISOString(), timezone) !== value
  )
    throw new Error("This local time does not exist in the selected timezone.");
  // Reject ambiguous local times rather than selecting a DST fold implicitly.
  if (
    [stamp - 3600000, stamp + 3600000].some(
      (t) => localValue(new Date(t).toISOString(), timezone) === value,
    )
  )
    throw new Error(
      "This local time is ambiguous because of daylight saving time.",
    );
  return new Date(stamp).toISOString();
}

