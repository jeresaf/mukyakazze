const zone = 'Africa/Kampala';
const civil = new Intl.DateTimeFormat('en-CA', {
  timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit',
});
const day = new Intl.DateTimeFormat('en-UG', {
  timeZone: zone, weekday: 'short', day: 'numeric', month: 'short', year: 'numeric',
});
const clock = new Intl.DateTimeFormat('en-UG', {
  timeZone: zone, hour: 'numeric', minute: '2-digit', hour12: true,
});

export function kampalaDate(instant: string | number) {
  const parts = civil.formatToParts(new Date(instant));
  return ['year', 'month', 'day'].map(unit => parts.find(part => part.type === unit)?.value).join('-');
}

export function eventTime(start: string, end: string | null) {
  const beginning = `${day.format(new Date(start))}, ${clock.format(new Date(start))}`;
  if (!end) return `${beginning} EAT`;
  const endDay = kampalaDate(start) === kampalaDate(end) ? '' : `${day.format(new Date(end))}, `;
  return `${beginning} – ${endDay}${clock.format(new Date(end))} EAT`;
}

export function offsetDate(date: string, delta: number) {
  return new Date(Date.parse(date) + delta * 86_400_000).toISOString().slice(0, 10);
}

export function monthOffset(month: string, delta: number) {
  const [year, number] = month.split('-').map(Number);
  return new Date(Date.UTC(year, number - 1 + delta, 1)).toISOString().slice(0, 7);
}
