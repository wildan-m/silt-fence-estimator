/** What a customer sees: one quote, laid out like a plan sheet. No sign-in, and no way into the desk. */

import { useParams } from 'react-router';

import { api } from '../desk/api';
import { count, dollars, longDate } from '../desk/format';
import type { PublicQuote } from '../desk/types';
import { useLoad } from '../desk/useLoad';
import { Cover, Fault, Mark, Notice, Waiting } from '../parts/parts';
import { PriceTable } from './QuotePage';

export default function PublicQuotePage() {
  const { token = '' } = useParams();
  const { data: quote, refusal, reload } = useLoad(`quote ${token}`, () => api.publicQuote(token));
  if (refusal) return <Closed code={refusal.code} refusal={refusal} retry={reload} />;
  if (!quote) return <Waiting what="Opening the quote" />;
  return <Sheet quote={quote} token={token} />;
}

function Closed({
  code,
  refusal,
  retry,
}: {
  code: string;
  refusal: Parameters<typeof Fault>[0]['refusal'];
  retry: () => void;
}) {
  if (code === 'expired') {
    const { number, phone, email } = refusal.detail as Record<string, string>;
    return (
      <Cover title="This quote has expired">
        <p>{refusal.message}</p>
        <p>
          Call {phone} or write to <a href={`mailto:${email ?? ''}?subject=${number ?? ''}`}>{email}</a> for a
          fresh one, and name quote {number}.
        </p>
      </Cover>
    );
  }
  if (refusal.status === 404 || refusal.status === 422) {
    return (
      <Cover title="There is no quote at this address">
        <p>The link may have been cut short on its way. Copy the whole of it from the message it came in.</p>
      </Cover>
    );
  }
  return (
    <Cover title="The quote cannot be shown">
      <Fault refusal={refusal} retry={retry} />
    </Cover>
  );
}

function Sheet({ quote, token }: { quote: PublicQuote; token: string }) {
  const { business } = quote;
  return (
    <main className="public" id="content">
      <title>{`Quote ${quote.number} - ${business.name}`}</title>
      <article className="sheet public-sheet">
        <header className="public-head">
          <div className="public-brand">
            <Mark />
            <div>
              <strong>{business.name}</strong>
              <span>{business.phone}</span>
            </div>
          </div>
          <div className="public-title">
            <h1>Silt fence quote {quote.number}</h1>
            <p>
              For {quote.customer}: {quote.site_name}
              {quote.place && `, ${quote.place}`}
            </p>
          </div>
          <div className="public-total">
            <strong>{dollars(quote.price.total_cents)}</strong>
            <span>{count(quote.price.fence_ft)} ft of fence</span>
          </div>
        </header>
        {quote.replaced && (
          <Notice title="There is a newer version of this quote">
            Ask {business.name} for the latest link: {business.phone}.
          </Notice>
        )}
        <div className="public-columns">
          <figure>
            <Drawing svg={quote.drawing_wide} className="wide" />
            <Drawing svg={quote.drawing_narrow} className="narrow" />
            <figcaption>
              Fence in orange, with its number and length. Short strokes point downhill.
              {quote.gathers > 0 && ' A triangle marks a place where water gathers.'}
            </figcaption>
          </figure>
          <div className="public-tables">
            <PriceTable price={quote.price} />
            {quote.note && <p className="public-note">{quote.note}</p>}
            <p className="public-valid">
              Valid until <strong>{longDate(quote.expires_on)}</strong>
            </p>
            <a className="main" href={`/api/public/quotes/${token}/quote.pdf`}>
              Get the PDF
            </a>
          </div>
        </div>
        <section className="public-runs">
          <h2>Runs</h2>
          <table>
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Along the outline</th>
                <th scope="col" className="number">
                  Feet
                </th>
                <th scope="col">Fence</th>
                <th scope="col" className="number">
                  Drains to it
                </th>
              </tr>
            </thead>
            <tbody>
              {quote.runs.map((run) => (
                <tr key={run.label}>
                  <th scope="row">
                    <span className="row-number">{run.label}</span>
                  </th>
                  <td>
                    {run.start} to {run.end}
                    {run.ring > 0 && `, hole ${run.ring}`}
                  </td>
                  <td className="number">{count(run.feet)}</td>
                  <td>{run.fence_name}</td>
                  <td className="number">{run.drains_acres.toFixed(2)} acres</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="hint">
            Along the outline means feet from its first corner, clockwise: 3+25 is 325 ft. Each run is charged
            at its length rounded to the nearest foot. {quote.ground}
          </p>
        </section>
        <footer className="title-block">
          <div className="title-name">
            <div>
              <strong>{business.name}</strong>
              <span>{business.trade}</span>
              <span>
                {business.phone}, <a href={`mailto:${business.email}`}>{business.email}</a>
              </span>
            </div>
          </div>
          <dl>
            {(
              [
                ['Quote', quote.number],
                ['Issued', longDate(quote.issued_on)],
                ['Valid until', longDate(quote.expires_on)],
                ['Site', `${quote.acres.toFixed(2)} acres`],
                ['Outline', `${count(quote.outline_ft)} ft`],
              ] as const
            ).map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </footer>
      </article>
    </main>
  );
}

/** The drawing is made by the server from the quote's own copy of the plan, and holds no script. */
const Drawing = ({ svg, className }: { svg: string; className: string }) => (
  <div className={`drawing ${className}`} dangerouslySetInnerHTML={{ __html: svg }} />
);
