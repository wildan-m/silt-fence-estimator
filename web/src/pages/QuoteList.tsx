/** Every version of the quote for a site, the newest first, with its link. */

import { useState } from 'react';

import { count, dateAndTime, dollars, longDate } from '../desk/format';
import type { QuoteSummary } from '../desk/types';

export function QuoteList({ quotes }: { quotes: QuoteSummary[] }) {
  if (!quotes.length)
    return <p className="empty">No quote yet. The first one is made from the plan as it is saved.</p>;
  return (
    <ol className="quotes">
      {quotes.map((quote) => (
        <Entry key={quote.id} quote={quote} />
      ))}
    </ol>
  );
}

function Entry({ quote }: { quote: QuoteSummary }) {
  const [copied, setCopied] = useState<'yes' | 'refused' | null>(null);
  const link = new URL(quote.link, window.location.origin).href;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied('yes');
      window.setTimeout(() => setCopied(null), 2500);
    } catch {
      setCopied('refused'); // over plain http, or when the browser is told not to
    }
  };
  const standing = quote.expired ? 'expired' : quote.replaced ? 'replaced' : 'open';
  return (
    <li className={standing}>
      <div className="quote-head">
        <strong>{quote.number}</strong>
        <span className="money">{dollars(quote.total_cents)}</span>
      </div>
      <p>
        {quote.customer}, {count(quote.fence_ft)} ft. {quote.issued_by}, {dateAndTime(quote.issued_at)}
      </p>
      <p>
        {
          {
            open: `Open until ${longDate(quote.expires_on)}`,
            expired: `Expired on ${longDate(quote.expires_on)}`,
            replaced: `Replaced by a later version, link works until ${longDate(quote.expires_on)}`,
          }[standing]
        }
      </p>
      <div className="quote-actions">
        <a href={quote.link} target="_blank" rel="noreferrer">
          Open
        </a>
        <button type="button" onClick={() => void copy()}>
          {copied === 'yes' ? 'Copied' : 'Copy link'}
        </button>
        <a href={`/api/quotes/${quote.id}/pdf`} target="_blank" rel="noreferrer">
          PDF
        </a>
      </div>
      {copied === 'refused' && (
        <input
          className="link-by-hand"
          aria-label="The link, to copy by hand"
          readOnly
          autoFocus
          value={link}
          onFocus={(event) => event.target.select()}
        />
      )}
    </li>
  );
}
