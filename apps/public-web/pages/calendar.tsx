import type { GetServerSideProps } from 'next';
import { z } from 'zod';
import { Calendar } from '../components/calendar';
import { Problem, Search } from '../components/discovery';
import { Meta } from '../components/layout';
import { discoverySchema, type Category, type Summary } from '../lib/contract';
import { kampalaDate, monthOffset } from '../lib/dates';
import { handleFailure, type Failure } from '../lib/http';
import { InvalidFilters, openReader } from '../lib/reader';

const calendarQuery = discoverySchema.extend({
  month: z.string().regex(/^20\d{2}-(0[1-9]|1[0-2])$/).optional(),
});
type Props = {
  month: string; today: string; events: Summary[]; categories: Category[];
  query: { q?: string; category?: string };
} | Failure;

export const getServerSideProps: GetServerSideProps<Props> = async ({ query, res }) => {
  try {
    const reader = await openReader();
    const result = calendarQuery.safeParse({
      ...query,
      ...(query.category === '' ? { category: undefined } : {}),
    });
    if (!result.success) throw new InvalidFilters();
    const today = kampalaDate(Date.now());
    const month = result.data.month ?? today.slice(0, 7);
    const { q, category } = result.data;
    const selection = { ...(q ? { q } : {}), ...(category ? { category } : {}) };
    const filters = { ...selection, from: `${month}-01`, to: `${monthOffset(month, 1)}-01`, page: 1, limit: 50 };
    const first = await reader.list(filters);
    const events = first.events;
    for (let page = 2; page <= first.pagination.pages; page += 1) {
      events.push(...(await reader.list({ ...filters, page })).events);
    }
    return { props: { month, today, events, query: selection, categories: await reader.categories() } };
  } catch (error) {
    return { props: handleFailure(error, res) };
  }
};

export default function CalendarPage(props: Props) {
  if ('status' in props) return <Problem status={props.status} />;
  return <div className="wrap page-intro">
    <Meta title="Event calendar" /><h1>Event calendar</h1>
    <p>Explore events by their start date in Kampala.</p>
    <Search categories={props.categories} query={props.query} month={props.month} />
    <Calendar {...props} />
  </div>;
}
