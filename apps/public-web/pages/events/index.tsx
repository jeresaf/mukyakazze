import type { GetServerSideProps } from 'next';
import { Empty, EventCard, Pagination, Problem, Search, type Query } from '../../components/discovery';
import { Meta } from '../../components/layout';
import { filtersSchema, type Category, type Page } from '../../lib/contract';
import { handleFailure, type Failure } from '../../lib/http';
import { InvalidFilters, openReader } from '../../lib/reader';

type Props = { listing: Page; categories: Category[]; query: Query } | Failure;

export const getServerSideProps: GetServerSideProps<Props> = async ({ query, res }) => {
  try {
    const reader = await openReader();
    // Native HTML forms include blank controls when scripting is unavailable.
    const raw = Object.fromEntries(Object.entries(query).filter(([key, value]) =>
      value !== '' || !['q', 'category', 'from', 'to'].includes(key)));
    const result = filtersSchema.safeParse(raw);
    if (!result.success) throw new InvalidFilters();
    const listing = await reader.list(result.data);
    return { props: { listing, categories: await reader.categories(), query: raw as Query } };
  } catch (error) {
    return { props: handleFailure(error, res) };
  }
};

export default function Events(props: Props) {
  if ('status' in props) return <Problem status={props.status} />;
  const { listing, categories, query } = props;
  const { total } = listing.pagination;
  return <div className="wrap page-intro">
    <Meta title="Find events" />
    <h1>Find events</h1>
    <p>Browse the Kampala guide. Dates and times use East Africa Time.</p>
    <Search categories={categories} query={query} />
    <p className="results" role="status">{total} {total === 1 ? 'event' : 'events'} found</p>
    {total ? <div className="cards browse-cards">{listing.events.map(event => <EventCard key={event.id} event={event} heading="h2" />)}</div>
      : <Empty filtered={Boolean(query.q || query.category || query.from)} />}
    <Pagination pagination={listing.pagination} query={query} />
  </div>;
}
