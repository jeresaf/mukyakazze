import type { GetServerSideProps } from 'next';
import { Categories, Empty, EventCard, Featured, Problem, Search } from '../components/discovery';
import { Meta } from '../components/layout';
import type { Category, Summary } from '../lib/contract';
import { handleFailure, type Failure } from '../lib/http';
import { openReader } from '../lib/reader';

type HomeProps = { featured: Summary | null; upcoming: Summary[]; categories: Category[] };
type Props = HomeProps | Failure;

export const getServerSideProps: GetServerSideProps<Props> = async ({ res }) => {
  try {
    const reader = await openReader();
    const { events } = await reader.list({ page: 1, limit: 4 });
    const featured = events[0] ?? null;
    return { props: { featured, upcoming: events.slice(featured ? 1 : 0), categories: await reader.categories() } };
  } catch (error) {
    return { props: handleFailure(error, res) };
  }
};

export default function Home(props: Props) {
  if ('status' in props) return <Problem status={props.status} />;
  return <>
    <Meta title="Kampala events and culture" description="Explore a fictional Kampala events guide." />
    <section className="hero">
      <div className="wrap hero-grid">
        <div className="hero-intro">
          <p className="kicker">The Kampala event guide</p>
          <h1>Good things{' '}<br />going on<span>.</span></h1>
          <p className="lede">Find live music, studio sessions, markets and things to do around Kampala.</p>
          <Search />
          <div className="hero-links"><a href="/events">Browse all events</a><a href="/calendar">Open calendar</a></div>
        </div>
        {props.featured && <Featured event={props.featured} />}
      </div>
    </section>
    <section className="wrap section">
      <div className="section-title"><h2>Coming up</h2><a href="/events">All upcoming events <span aria-hidden="true">↗</span></a></div>
      {props.upcoming.length ? <div className="cards">{props.upcoming.map(event => <EventCard key={event.id} event={event} />)}</div>
        : props.featured ? <p>See the featured event above.</p> : <Empty />}
    </section>
    <section className="category-band"><div className="wrap section">
      <h2>Explore by category</h2><Categories categories={props.categories} />
    </div></section>
  </>;
}
