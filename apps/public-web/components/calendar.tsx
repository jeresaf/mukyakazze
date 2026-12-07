import type { Summary } from '../lib/contract';
import { kampalaDate, monthOffset, offsetDate } from '../lib/dates';
import { EventDate } from './discovery';

const monthLabel = new Intl.DateTimeFormat('en-UG', { month: 'long', year: 'numeric', timeZone: 'UTC' });
const dayLabel = new Intl.DateTimeFormat('en-UG', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function Calendar({ month, today, events, query }: {
  month: string; today: string; events: Summary[]; query: { q?: string; category?: string };
}) {
  const first = `${month}-01`;
  const end = `${monthOffset(month, 1)}-01`;
  const blank = (new Date(first).getUTCDay() + 6) % 7;
  const dates = Array.from({ length: (Date.parse(end) - Date.parse(first)) / 86_400_000 },
    (_, index) => offsetDate(first, index));
  const groups = new Map<string, Summary[]>();
  for (const event of events) {
    const date = kampalaDate(event.startsAt);
    const group = groups.get(date) ?? [];
    group.push(event);
    groups.set(date, group);
  }
  const monthName = monthLabel.format(new Date(first));
  function monthHref(target: string) {
    const params = new URLSearchParams({ month: target, ...query });
    return `/calendar?${params}`;
  }

  return <>
    <nav aria-label="Calendar months" className="month-nav">
      {month > '2000-01' && <a className="button secondary" href={monthHref(monthOffset(month, -1))}>Previous month</a>}
      <a className="button secondary" href={monthHref(today.slice(0, 7))}>This month</a>
      {month < '2099-12' && <a className="button secondary" href={monthHref(monthOffset(month, 1))}>Next month</a>}
    </nav>
    <h2>{monthName}</h2>
    <table className="month-grid" aria-label={`${monthName} calendar`}>
      <thead><tr>{weekdays.map(day => <th key={day} scope="col">{day}</th>)}</tr></thead>
      <tbody>{Array.from({ length: Math.ceil((blank + dates.length) / 7) }, (_, week) =>
        <tr key={week}>{weekdays.map((day, col) => {
          const date = dates[week * 7 + col - blank];
          const count = date ? groups.get(date)?.length : undefined;
          return <td key={day} className={date === today ? 'today' : undefined}>
            {date && <time dateTime={date} aria-current={date === today ? 'date' : undefined}>{Number(date.slice(-2))}</time>}
            {date && count && <a href={`#day-${date}`} aria-label={`${count} ${count === 1 ? 'event' : 'events'} on ${dayLabel.format(new Date(date))}`}>
              {count} {count === 1 ? 'event' : 'events'}
            </a>}
          </td>;
        })}</tr>)}</tbody>
    </table>
    <section className="agenda" aria-labelledby="agenda-title">
      <h2 id="agenda-title">Agenda</h2>
      {groups.size === 0 && (query.q || query.category
        ? <p>No matching events this month. Change the filters or choose another month.</p>
        : <p>No events this month. Try another month or <a href="/events">browse upcoming events</a>.</p>)}
      {[...groups].map(([date, group]) => <section key={date} aria-labelledby={`day-${date}`}>
        <h3 id={`day-${date}`} tabIndex={-1}>{dayLabel.format(new Date(date))}</h3>
        <ul>{group.map(event => <li key={event.id}>
          <a href={`/events/${event.slug}`}>{event.title}</a><EventDate event={event} />
        </li>)}</ul>
      </section>)}
    </section>
  </>;
}
