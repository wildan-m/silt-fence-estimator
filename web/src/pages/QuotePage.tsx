/** From the saved plan to a quote: what is added to the measured feet, the price, and the versions so far. */

import { useState, type SubmitEvent } from 'react';
import { Link, useParams } from 'react-router';

import { api, type Refusal } from '../desk/api';
import { between, count, dollars, parseWhole, plural } from '../desk/format';
import type { Extras, Price, QuoteSummary, SiteDetail } from '../desk/types';
import { asRefusal, useLoad, usePageTitle } from '../desk/useLoad';
import { Back, Blank, Fault, Field, Notice, Waiting } from '../parts/parts';
import { QuoteList } from './QuoteList';

const MOST_PIECES = 200;
const MOST_HARD_FT = 100_000;
const MOST_DAYS = 180;

/** Sent with a quote, so that a request that arrives twice makes one quote. */
const newRequestId = (): string =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join(
    '',
  );

export default function QuotePage() {
  const id = Number(useParams().id);
  const { data: site, refusal, reload } = useLoad(`site ${id}`, () => api.site(id));
  usePageTitle(site ? `Quote for ${site.name}` : 'Quote');
  if (refusal && !site) {
    return (
      <Blank title="The site cannot be shown">
        <Fault refusal={refusal} retry={reload} />
        <Back to="/">To the list of sites</Back>
      </Blank>
    );
  }
  if (!site) return <Waiting what="Getting the plan" />;
  if (!site.plan) {
    return (
      <Blank title={site.name}>
        <p>This site has not been measured yet, so there is nothing to quote.</p>
        <Back to={`/sites/${id}/outline`}>To its outline</Back>
      </Blank>
    );
  }
  return (
    <Builder key={site.plan.id} site={site} open={site.plan.totals.undecided_stretches} onIssued={reload} />
  );
}

function Builder({ site, open, onIssued }: { site: SiteDetail; open: number; onIssued: () => void }) {
  const last = site.quotes[0];
  const [customer, setCustomer] = useState(last?.customer ?? '');
  const [note, setNote] = useState(last?.note ?? '');
  const [days, setDays] = useState('30');
  const [typed, setTyped] = useState({
    outlets: String(last?.extras.outlets ?? 0),
    gates: String(last?.extras.gates ?? 0),
    hard: String(last?.extras.hard_ground_ft ?? 0),
  });
  const [requestId, setRequestId] = useState(newRequestId);
  const [issued, setIssued] = useState<QuoteSummary | null>(null);
  const [fault, setFault] = useState<Refusal | null>(null);
  const [busy, setBusy] = useState(false);

  const outlets = parseWhole(typed.outlets, 0, MOST_PIECES);
  const gates = parseWhole(typed.gates, 0, MOST_PIECES);
  const hard = parseWhole(typed.hard, 0, MOST_HARD_FT);
  const extras: Extras = { outlets: outlets ?? 0, gates: gates ?? 0, hard_ground_ft: hard ?? 0 };
  const validDays = parseWhole(days, 1, MOST_DAYS);
  const {
    data: now,
    refusal,
    reload,
  } = useLoad(`price ${site.id} ${JSON.stringify(extras)}`, () => api.price(site.id, extras));
  const { data: drawing } = useLoad(`drawing ${site.id}`, () => api.planDrawing(site.id));
  const wrong = [outlets, gates, hard, validDays].includes(null);

  const issue = async (event: SubmitEvent) => {
    event.preventDefault();
    if (!now || wrong) return;
    setBusy(true);
    setFault(null);
    try {
      const quote = await api.issueQuote(site.id, {
        request_id: requestId,
        plan_id: now.plan_id,
        edition: now.edition,
        expected_cents: now.price.total_cents,
        customer,
        note,
        valid_days: validDays ?? 30,
        extras,
      });
      setIssued(quote);
      setRequestId(newRequestId());
      onIssued();
    } catch (problem) {
      const met = asRefusal(problem);
      setFault(met);
      if (met.code === 'new_prices') reload();
      if (met.code === 'newer_plan') onIssued();
    }
    setBusy(false);
  };
  return (
    <main className="quote-page" id="content">
      <div className="page-head">
        <Back to={`/sites/${site.id}`}>{site.name}</Back>
        <h1>Quote</h1>
      </div>
      <div className="quote-columns">
        <form
          className="sheet quote-form"
          onSubmit={(event) => void issue(event)}
          onChange={() => setIssued(null)}
        >
          <h2>What goes on it</h2>
          {open > 0 && (
            <Notice
              kind="open"
              title={`${plural(open, 'stretch', 'stretches')} still undecided`}
              actions={<Link to={`/sites/${site.id}`}>Decide them on the plan</Link>}
            >
              A quote can only be issued when every foot of the outline is fence or no fence.
            </Notice>
          )}
          <Field
            label="Customer"
            required
            maxLength={120}
            value={customer}
            onChange={(event) => setCustomer(event.target.value)}
          />
          <div className="three">
            <Field
              label="Stone outlets"
              inputMode="numeric"
              value={typed.outlets}
              fault={outlets === null ? between(0, MOST_PIECES) : undefined}
              onChange={(event) => setTyped({ ...typed, outlets: event.target.value })}
            />
            <Field
              label="Gates"
              inputMode="numeric"
              value={typed.gates}
              fault={gates === null ? between(0, MOST_PIECES) : undefined}
              onChange={(event) => setTyped({ ...typed, gates: event.target.value })}
            />
            <Field
              label="Hard ground"
              unit="ft"
              inputMode="numeric"
              value={typed.hard}
              fault={hard === null ? between(0, MOST_HARD_FT) : undefined}
              onChange={(event) => setTyped({ ...typed, hard: event.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="note">Note to the customer</label>
            <textarea
              id="note"
              rows={2}
              maxLength={600}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
          <Field
            label="Valid for"
            unit="days"
            inputMode="numeric"
            className="short"
            value={days}
            fault={validDays === null ? between(1, MOST_DAYS) : undefined}
            onChange={(event) => setDays(event.target.value)}
          />
          {fault && <Fault refusal={fault} />}
          <button
            className="main"
            disabled={busy || issued !== null || open > 0 || !now || wrong || !customer.trim()}
          >
            {busy
              ? 'Issuing'
              : issued
                ? `${issued.number} is issued`
                : last
                  ? `Issue version ${last.version + 1}`
                  : 'Issue the quote'}
          </button>
        </form>

        <section className="sheet quote-price">
          <h2>{open > 0 ? 'Price without the undecided stretches' : 'Price'}</h2>
          <div aria-live="polite">
            {refusal && <Fault refusal={refusal} retry={reload} />}
            {now && <PriceTable price={now.price} />}
            {!now && !refusal && <Waiting what="Working out the price" />}
          </div>
          {drawing && <figure className="drawing" dangerouslySetInnerHTML={{ __html: drawing }} />}
        </section>

        <section className="sheet quote-history">
          <h2>Issued so far</h2>
          {issued && (
            <Notice title={`${issued.number} is issued`}>
              The link below is the only way in. Copy it into a message to {issued.customer}.
            </Notice>
          )}
          <QuoteList quotes={site.quotes} />
        </section>
      </div>
    </main>
  );
}

export const PriceTable = ({ price }: { price: Price }) => (
  <table className="price-table">
    <thead>
      <tr>
        <th scope="col">Item</th>
        <th scope="col" className="number">
          Quantity
        </th>
        <th scope="col" className="number">
          Each
        </th>
        <th scope="col" className="number">
          Amount
        </th>
      </tr>
    </thead>
    <tbody>
      {price.lines.map((line) => (
        <tr key={`${line.kind}-${line.label}`} className={line.kind}>
          <th scope="row">{line.label}</th>
          <td className="number">{line.unit === 'job' ? '' : `${count(line.quantity)} ${line.unit}`}</td>
          <td className="number">{line.each_cents === null ? '' : dollars(line.each_cents)}</td>
          <td className="number">{dollars(line.total_cents)}</td>
        </tr>
      ))}
    </tbody>
    <tfoot>
      <tr>
        <th scope="row" colSpan={3}>
          Total for {count(price.fence_ft)} ft
        </th>
        <td className="number">{dollars(price.total_cents)}</td>
      </tr>
    </tfoot>
  </table>
);
