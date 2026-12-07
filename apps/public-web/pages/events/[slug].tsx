import type { GetServerSideProps } from 'next';
import { Artwork, EventDate, Price, Problem, eventHref } from '../../components/discovery';
import { Meta } from '../../components/layout';
import { detailSchema, slugSchema, type Detail } from '../../lib/contract';
import { handleFailure, type Failure } from '../../lib/http';
import { openReader } from '../../lib/reader';

type Props = { event: Detail } | Failure | { status: 404 };

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, res }) => {
  try {
    const reader = await openReader();
    const slug = slugSchema.safeParse(params?.slug);
    const event = slug.success ? await reader.event(slug.data) : null;
    if (event) return { props: { event: detailSchema.parse(event) } };
    res.statusCode = 404;
    res.setHeader('Cache-Control', 'no-store');
    return { props: { status: 404 } };
  } catch (error) {
    return { props: handleFailure(error, res) };
  }
};

export default function EventDetail(props: Props) {
  if ('status' in props) return <Problem status={props.status} />;
  const { event } = props;
  return <article className="wrap page-intro">
    <Meta title={event.title} description={event.description} />
    <a className="back-link" href="/events">← Browse events</a>
    <p><a className="category-tag" href={eventHref({ category: event.category.slug })}>{event.category.label}</a></p>
    <h1>{event.title}</h1>
    <div className="detail-grid">
      <aside aria-label="Event details" className="logistics">
        <dl>
          <dt>When</dt><dd><EventDate event={event} /></dd>
          <dt>Where</dt><dd>{event.venue.name} · {event.venue.locality}{event.address && <><br />{event.address}</>}</dd>
          <dt>Price</dt><dd><Price price={event.price} /></dd>
          {event.organizer && <><dt>Organizer</dt><dd>{event.organizer.name}</dd></>}
        </dl>
      </aside>
      <div className="detail-story"><Artwork event={event} /><h2>About the event</h2><p>{event.description}</p></div>
    </div>
  </article>;
}
