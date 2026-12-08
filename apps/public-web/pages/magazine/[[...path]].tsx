import type { GetServerSideProps } from 'next';
import { Meta } from '../../components/layout';
import { Problem } from '../../components/discovery';
import { assetRoute, type EditionDetail, type Edition } from '../../magazine/contract';
import { openReader } from '../../lib/reader';
import { magazineEdition, MagazineUnavailable } from '../../magazine/reader';

type Props =
  | { screen: 'empty' | 'missing' | 'unavailable' }
  | { screen: 'landing' | 'detail'; detail: EditionDetail; events: { slug: string; title: string }[] }
  | { screen: 'reading'; detail: EditionDetail; reading: Edition['reading'] };

export const getServerSideProps: GetServerSideProps<Props> = async ({ params, res }) => {
  res.setHeader('Cache-Control', 'no-store');
  const segments = Array.isArray(params?.path) ? params.path : [];
  try {
    const edition = magazineEdition();
    if (!edition && !segments.length) return { props: { screen: 'empty' } };
    if (!edition || (segments.length && segments[0] !== edition.detail.slug) ||
      segments.length > 2 || (segments.length === 2 && segments[1] !== 'reading')) {
      res.statusCode = 404;
      return { props: { screen: 'missing' } };
    }
    if (segments.length === 2) return { props: { screen: 'reading', detail: edition.detail, reading: edition.reading } };
    const events = [];
    try {
      const reader = await openReader();
      for (const slug of edition.detail.events) {
        const event = await reader.event(slug);
        if (event) events.push({ slug, title: event.title });
      }
    } catch {
      // Magazine copy remains available when independent event links cannot be verified.
    }
    return { props: { screen: segments.length ? 'detail' : 'landing', detail: edition.detail, events } };
  } catch (error) {
    if (!(error instanceof MagazineUnavailable)) throw error;
    res.statusCode = 503;
    res.setHeader('Retry-After', '5');
    return { props: { screen: 'unavailable' } };
  }
};

export default function Magazine(props: Props) {
  if (!('detail' in props)) {
    if (props.screen === 'missing') return <Problem status={404} />;
    return <section className="wrap page-intro"><Meta title="Magazine" /><h1>Magazine</h1>
      <p>{props.screen === 'empty' ? 'There is no current edition.' : 'Magazine temporarily unavailable.'}</p>
      <a href="/events">Browse events</a>
    </section>;
  }
  const detail = props.detail;
  const href = `/magazine/${detail.slug}`;
  if (props.screen === 'reading') return <article className="wrap page-intro magazine-reading" lang={props.reading.language}>
    <Meta title={`Read ${detail.title}`} description={detail.summary} />
    <a href={href}>Edition details</a>
    <h1>{detail.title}</h1>
    <nav aria-label="Table of contents"><h2>In this edition</h2><ul>
      {props.reading.sections.map((section, index) => <li key={index}><a href={`#section-${index + 1}`}>{section.heading}</a></li>)}
    </ul></nav>
    {props.reading.sections.map((section, index) => <section key={index}>
      <h2 id={`section-${index + 1}`}>{section.heading}</h2>
      {section.blocks.map((block, i) => block.kind === 'paragraph' ? <p key={i}>{block.text}</p> :
        <ul key={i}>{block.items.map((item, j) => <li key={j}>{item}</li>)}</ul>)}
    </section>)}
  </article>;
  return <article className="wrap page-intro">
    <Meta title={props.screen === 'landing' ? 'Magazine' : detail.title} description={detail.summary} />
    {props.screen === 'landing' ? <h1>Magazine</h1> : <a href="/magazine">Magazine</a>}
    <div className="magazine-feature">
      {detail.cover && <img src={assetRoute(detail, detail.cover)} alt={detail.cover.alt} width={160} height={160 * detail.cover.height / detail.cover.width} />}
      <div>
        {props.screen === 'landing' ? <h2><a href={href}>{detail.title}</a></h2> : <h1>{detail.title}</h1>}
        <time dateTime={detail.date}>{new Intl.DateTimeFormat('en-UG', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(detail.date))}</time>
        <p>{detail.summary}</p>
        <p><a href={`${href}/reading`}>Read online</a></p>
        {detail.download && <p><a href={assetRoute(detail, detail.download)}>Download PDF</a>
          {' '}({new Intl.NumberFormat('en-UG', { style: 'unit', unit: 'kilobyte', maximumFractionDigits: 1 }).format(detail.download.bytes / 1000)})</p>}
      </div>
    </div>
    {props.events.length > 0 && <section><h2>Featured events</h2>
      <ul>{props.events.map(event => <li key={event.slug}><a href={`/events/${event.slug}`}>{event.title}</a></li>)}</ul>
    </section>}
  </article>;
}
