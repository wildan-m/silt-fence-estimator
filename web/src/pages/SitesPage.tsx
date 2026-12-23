import { useState } from 'react';
import { Link } from 'react-router';

import { api } from '../desk/api';
import { dollars, shortDate } from '../desk/format';
import type { SiteLine, State } from '../desk/types';
import { useLoad, usePageTitle } from '../desk/useLoad';
import { Fault, Feet, StateMark, Strip, Waiting } from '../parts/parts';

const FILTERS: { name: string; states: State[] | null }[] = [
  { name: 'All', states: null },
  { name: 'To decide', states: ['undecided'] },
  { name: 'Ready to quote', states: ['measured', 'edited'] },
  { name: 'Quoted', states: ['quoted'] },
  { name: 'Expired', states: ['expired'] },
  { name: 'Not measured', states: ['new', 'measuring', 'failed'] },
];

export default function SitesPage() {
  usePageTitle('Sites');
  const { data: sites, refusal, reload } = useLoad('sites', api.sites);
  const [filter, setFilter] = useState('All');
  const [search, setSearch] = useState('');

  const states = FILTERS.find(({ name }) => name === filter)?.states ?? null;
  const words = search.trim().toLowerCase();
  const shown = (sites ?? []).filter(
    (site) =>
      (!states || states.includes(site.state)) && `${site.name} ${site.place}`.toLowerCase().includes(words),
  );
  const most = Math.max(1, ...(sites ?? []).map((site) => (site.fence_ft ?? 0) + (site.undecided_ft ?? 0)));

  return (
    <main className="sites" id="content">
      <div className="page-head">
        <h1>Sites</h1>
        <div className="filters" role="group" aria-label="Show">
          {FILTERS.map(({ name, states: wanted }) => (
            <button key={name} type="button" aria-pressed={filter === name} onClick={() => setFilter(name)}>
              {name}{' '}
              <span className="tally">
                {(sites ?? []).filter((site) => !wanted || wanted.includes(site.state)).length}
              </span>
            </button>
          ))}
        </div>
        <input
          type="search"
          className="search"
          aria-label="Find a site by name or place"
          placeholder="Find by name or place"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Link className="main" to="/sites/new">
          New site
        </Link>
      </div>
      {refusal && <Fault refusal={refusal} retry={reload} />}
      {!sites && !refusal && <Waiting what="Getting the sites" />}
      {sites && (
        <div className="sheet table-sheet">
          <table className="site-table">
            <thead>
              <tr>
                <th scope="col" colSpan={2}>
                  Site
                </th>
                <th scope="col">State</th>
                <th scope="col" colSpan={2}>
                  Fence
                </th>
                <th scope="col" className="number">
                  To decide
                </th>
                <th scope="col">Last quote</th>
                <th scope="col">Last change</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((site) => (
                <Row key={site.id} site={site} most={most} />
              ))}
            </tbody>
          </table>
          {shown.length === 0 && (
            <p className="empty">
              {sites.length === 0
                ? 'No sites yet. A new site starts with an address or a pair of coordinates.'
                : 'No site fits. Clear the search or choose another state.'}
            </p>
          )}
        </div>
      )}
    </main>
  );
}

function Row({ site, most }: { site: SiteLine; most: number }) {
  const quote = site.last_quote;
  const measured = site.fence_ft !== null;
  return (
    <tr>
      <td className="thumb">
        {measured ? (
          <img
            src={`/api/sites/${site.id}/thumbnail.svg?at=${site.touched_at}`}
            alt=""
            width="84"
            height="56"
          />
        ) : (
          <span className="no-thumb" />
        )}
      </td>
      <th scope="row">
        <Link to={measured ? `/sites/${site.id}` : `/sites/${site.id}/outline`}>{site.name}</Link>
        <span className="under">
          {[site.place, site.acres && `${site.acres.toFixed(1)} acres`].filter(Boolean).join(', ')}
        </span>
      </th>
      <td>
        <StateMark state={site.state} />
      </td>
      <td className="number feet">{site.fence_ft === null ? null : <Feet feet={site.fence_ft} />}</td>
      <td className="strip-cell">
        {site.fence_ft !== null && (
          <Strip fence={site.fence_ft} undecided={site.undecided_ft ?? 0} most={most} />
        )}
      </td>
      <td className="number open-feet">{site.undecided_ft ? <Feet feet={site.undecided_ft} /> : null}</td>
      <td className="last-quote">
        {quote && (
          <>
            <span className="money">{dollars(quote.total_cents)}</span>
            <span className="under">
              {quote.number}, {quote.expired ? 'ended' : 'until'} {shortDate(quote.expires_on)}
            </span>
          </>
        )}
      </td>
      <td>
        {shortDate(site.touched_at)}
        <span className="under">{site.touched_by}</span>
      </td>
    </tr>
  );
}
