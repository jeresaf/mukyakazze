import { useEffect, useState } from 'react';
import type { Category, Page, Summary } from '../lib/contract';
import { eventTime } from '../lib/dates';
import { Meta } from './layout';

export type Query = Record<string, string | undefined>;

export function eventHref(filters: Query) {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value) query.set(key, value); });
  return query.size ? `/events?${query}` : '/events';
}

export function Price({ price }: { price: Summary['price'] }) {
  if (price.kind === 'free') return <>Free</>;
  if (price.kind === 'unknown') return <>Price unavailable</>;
  return <>{price.kind === 'from' ? 'From ' : ''}UGX {new Intl.NumberFormat('en-UG').format(price.amount)}</>;
}

export function EventDate({ event }: { event: Summary }) {
  return <time dateTime={event.startsAt}>{eventTime(event.startsAt, event.endsAt)}</time>;
}

export function Artwork({ event }: { event: Summary }) {
  const asset = event.asset;
  return asset && <img className="event-art" src={asset.src} alt={asset.alt} width={asset.width} height={asset.height} />;
}

export function EventCard({ event, heading: Heading = 'h3' }: { event: Summary; heading?: 'h2' | 'h3' }) {
  return <article className="event-card">
    <Artwork event={event} />
    <div className="card-body">
      <a className="category-tag" href={eventHref({ category: event.category.slug })}>{event.category.label}</a>
      <Heading className="card-title"><a href={`/events/${event.slug}`}>{event.title}</a></Heading>
      <p><EventDate event={event} /></p>
      <p>{event.venue.name} · {event.venue.locality}</p>
      <p className="card-price"><Price price={event.price} /></p>
    </div>
  </article>;
}

export function Featured({ event }: { event: Summary }) {
  return <article className="featured">
    <Artwork event={event} />
    <div className="featured-body">
      <a className="category-tag" href={eventHref({ category: event.category.slug })}>{event.category.label}</a>
      <h2><a href={`/events/${event.slug}`}>{event.title}</a></h2>
      <p><EventDate event={event} /></p>
    </div>
  </article>;
}

export function Categories({ categories }: { categories: Category[] }) {
  return <ul className="category-links">{categories.map(category =>
    <li key={category.id}><a href={eventHref({ category: category.slug })}>
      <strong>{category.label} <span aria-hidden="true">↗</span></strong>
      <span>{category.description}</span>
    </a></li>)}</ul>;
}

export function DateFilters({ from, to }: { from?: string; to?: string }) {
  return <>
    <label>From <input type="date" name="from" min="2000-01-01" max="2099-12-31" defaultValue={from} /></label>
    <label>Before <input type="date" name="to" min="2000-01-01" max="2099-12-31" defaultValue={to} /></label>
  </>;
}

export function Loading({ active }: { active: boolean }) {
  return <span className="loading" role="status">{active ? 'Loading events…' : ''}</span>;
}

export function Search({ categories, query = {}, month }: { categories?: Category[]; query?: Query; month?: string }) {
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    const reset = () => setLoading(false);
    window.addEventListener('pageshow', reset);
    return () => window.removeEventListener('pageshow', reset);
  }, []);
  return <form className={month ? 'filters calendar-filters' : categories ? 'filters' : 'quick-search'}
    action={month ? '/calendar' : '/events'} method="get"
    role="search" aria-label="Find events" onSubmit={() => setLoading(true)}>
    {month && <input type="hidden" name="month" value={month} />}
    <label>Search events <input type="search" name="q" defaultValue={query.q} maxLength={100} placeholder="Try “studio” or “market”" /></label>
    {categories && <>
      <label>Category <select name="category" defaultValue={query.category ?? ''}>
        <option value="">All categories</option>
        {categories.map(category => <option key={category.id} value={category.slug}>{category.label}</option>)}
      </select></label>
      {!month && <DateFilters from={query.from} to={query.to} />}
    </>}
    <button type="submit">{categories ? 'Apply filters' : 'Search'}</button>
    {categories && <a className="clear" href={month ? `/calendar?month=${month}` : '/events'}>Clear filters</a>}
    <Loading active={loading} />
  </form>;
}

export function Pagination({ pagination, query }: { pagination: Page['pagination']; query: Query }) {
  const { page, pages } = pagination;
  if (pages === 1) return null;
  return <nav className="pagination" aria-label="Event pages">
    {page > 1 && <a rel="prev" className="button secondary" href={eventHref({ ...query, page: String(page - 1) })}>Previous</a>}
    <span>Page {page} of {pages}</span>
    {page < pages && <a rel="next" className="button secondary" href={eventHref({ ...query, page: String(page + 1) })}>Next</a>}
  </nav>;
}

export function Empty({ filtered = false }: { filtered?: boolean }) {
  return <div className="notice">
    <h2>{filtered ? 'No matching events' : 'No upcoming events'}</h2>
    <p>{filtered ? 'Try a different search, category or date range.' : 'Check the calendar to explore other dates.'}</p>
    <a href={filtered ? '/events' : '/calendar'}>{filtered ? 'Clear filters' : 'Open calendar'}</a>
  </div>;
}

export function Problem({ status }: { status: 400 | 404 | 503 }) {
  const states = {
    400: ['Those filters are invalid', 'Check the category, page number and dates. Date ranges can cover up to 31 days.'],
    404: ['Page unavailable', 'The page or event you requested is unavailable.'],
    503: ['Event guide temporarily unavailable', 'Please try again in a moment.'],
  };
  const [title, description] = states[status];
  return <section className="wrap page-intro">
    <Meta title={title} />
    <h1>{title}</h1><p>{description}</p>
    {status === 503 ? <a href="/">Retry the event guide</a> : <a href="/events">Browse events</a>}
  </section>;
}
