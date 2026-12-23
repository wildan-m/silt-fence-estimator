/** The site plan and its run list, side by side. Whatever is done in one shows in the other. */

import { useEffect, useEffectEvent, useMemo, useReducer, useState } from 'react';
import { Link } from 'react-router';

import { api, type Refusal } from '../desk/api';
import { count, dateAndTime, plural } from '../desk/format';
import { addRun, asMeasured, bare, moveEnd, split, totals, type Piece } from '../desk/plan';
import type { GroundFacts, PriceBook, Result, SavedPlan, SiteDetail } from '../desk/types';
import { asRefusal } from '../desk/useLoad';
import { isChanged, onScreen, open, work } from '../desk/work';
import PlanMap, { type Tool } from '../map/PlanMap';
import { Fault } from '../parts/parts';
import { LeaveGuard } from '../parts/LeaveGuard';
import { Changes } from './Changes';
import { QuoteList } from './QuoteList';
import { RunList } from './RunList';

interface Props {
  site: SiteDetail;
  plan: SavedPlan;
  result: Result;
  ground: GroundFacts;
  book: PriceBook | null;
  onReload: () => void;
}

type Tab = 'runs' | 'changes' | 'quotes';

/** Fence runs are numbered in the order a crew walks them, the way they are numbered on the quote. */
const numbered = (plan: Piece[]): Map<number, string> =>
  new Map(
    plan.filter(({ decision }) => decision === 'fence').map(({ id }, index) => [id, String(index + 1)]),
  );

export default function Workbench({ site, plan: stored, result, ground, book, onReload }: Props) {
  const [desk, act] = useReducer(work, stored, open);
  const [hovered, setHovered] = useState<number | null>(null);
  const [tool, setTool] = useState<Tool>('select');
  const [tab, setTab] = useState<Tab>('runs');
  const [showMeasured, setShowMeasured] = useState(false);
  const [saving, setSaving] = useState(false);
  const [conflict, setConflict] = useState<Refusal | null>(null);

  const rings = result.rings;
  const plan = onScreen(desk);
  const numbers = useMemo(() => numbered(plan), [plan]);
  const sums = useMemo(() => totals(plan), [plan]);
  const measured = useMemo(
    () => totals(result.findings.map((finding) => ({ ...finding, fence_type: 'standard' }))),
    [result],
  );
  const untouched = useMemo(() => asMeasured(plan, result.findings), [plan, result]);
  const changed = isChanged(desk);
  const selected = plan.some(({ id }) => id === desk.selected) ? desk.selected : null;

  const save = async (baseVersion = desk.stored.version) => {
    setSaving(true);
    try {
      const saved = await api.savePlan(
        site.id,
        desk.stored.measurement_id,
        baseVersion,
        bare(desk.history.now),
      );
      act({ do: 'stored', plan: saved });
      setConflict(null);
      onReload();
    } catch (fault) {
      setConflict(asRefusal(fault));
    } finally {
      setSaving(false);
    }
  };
  const goOn = async (withTheirs: (theirs: SavedPlan) => void | Promise<void>) => {
    try {
      const { plan: theirs } = await api.site(site.id);
      if (theirs) await withTheirs(theirs);
    } catch (fault) {
      setConflict(asRefusal(fault));
    }
  };
  const showTheirs = (theirs: SavedPlan) => {
    // A plan from a new measurement belongs to other findings: the page around this one starts over with both.
    if (theirs.measurement_id === desk.stored.measurement_id) act({ do: 'open', plan: theirs });
    setConflict(null);
    onReload();
  };

  const keys = useEffectEvent((event: KeyboardEvent) => {
    const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement;
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'z' && !typing) {
      event.preventDefault();
      act({ do: event.shiftKey ? 'redo' : 'undo' });
    }
    if (event.key === 'Escape' && !typing) {
      if (tool === 'select') act({ do: 'select', id: null });
      else setTool('select');
    }
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => keys(event);
    window.addEventListener('keydown', listen);
    return () => window.removeEventListener('keydown', listen);
  }, []);

  return (
    <main className="workbench" id="content">
      <LeaveGuard when={changed}>The changes to this plan are not stored yet.</LeaveGuard>
      <section className="plan-sheet" aria-label="Site plan">
        <PlanMap
          key={ground.id}
          ground={ground}
          rings={rings}
          plan={plan}
          numbers={numbers}
          findings={result.findings}
          gathers={result.gathers}
          showMeasured={showMeasured}
          selected={selected}
          hovered={hovered}
          tool={tool}
          onTool={setTool}
          onHover={setHovered}
          onSelect={(id) => {
            act({ do: 'select', id });
            if (id !== null) setTab('runs');
          }}
          onDrag={(id, end, feet, done) =>
            act({ do: 'drag', done, outcome: moveEnd(desk.history.now, rings, id, end, feet, 'stop') })
          }
          onAdd={(ring, from, to) => {
            act({ do: 'edit', outcome: addRun(desk.history.now, rings, ring, from, to) });
            setTool('select');
          }}
          onSplit={(id, feet) => {
            act({ do: 'edit', outcome: split(desk.history.now, rings, id, feet) });
            setTool('select');
          }}
        />
        <TitleBlock site={site} result={result} ground={ground} />
      </section>

      <aside className="panel" aria-label="Runs and quotes">
        <div className="sums" aria-live="polite">
          <div className="sum fence">
            <span className="sum-name">Fence</span>
            <strong data-testid="fence-feet">{count(sums.fence_ft)} ft</strong>
            <Beside now={sums.fence_ft} measured={measured.fence_ft} untouched={untouched} />
          </div>
          <div className={`sum open ${sums.undecided_ft ? '' : 'none-left'}`}>
            <span className="sum-name">To decide</span>
            <strong data-testid="undecided-feet">{count(sums.undecided_ft)} ft</strong>
            <span className="beside">
              {sums.undecided_stretches
                ? plural(sums.undecided_stretches, 'stretch', 'stretches')
                : 'nothing left'}
            </span>
          </div>
        </div>
        <div className="tabs" role="group" aria-label="Show">
          {(
            [
              ['runs', 'Runs'],
              ['changes', `Changes ${site.history.length - 1}`],
              ['quotes', `Quotes ${site.quotes.length}`],
            ] as const
          ).map(([name, words]) => (
            <button key={name} type="button" aria-pressed={tab === name} onClick={() => setTab(name)}>
              {words}
            </button>
          ))}
          <label className="check">
            <input
              type="checkbox"
              checked={showMeasured}
              onChange={(event) => setShowMeasured(event.target.checked)}
            />
            Show measured
          </label>
        </div>
        <div className="panel-body">
          {desk.refused && (
            <p className="refused" role="alert">
              {desk.refused}
            </p>
          )}
          {tab === 'runs' && (
            <RunList
              plan={plan}
              rings={rings}
              result={result}
              numbers={numbers}
              book={book}
              selected={selected}
              hovered={hovered}
              onHover={setHovered}
              onSelect={(id) => act({ do: 'select', id })}
              onEdit={(outcome) => act({ do: 'edit', outcome })}
            />
          )}
          {tab === 'changes' && <Changes history={site.history} rings={rings} />}
          {tab === 'quotes' && <QuoteList quotes={site.quotes} />}
        </div>
        {conflict && (
          <Conflict
            refusal={conflict}
            onTheirs={() => void goOn(showTheirs)}
            onMine={() => void goOn((theirs) => save(theirs.version))}
            onRetry={() => void save()}
          />
        )}
        <div className="panel-foot">
          <div className="tool-group" role="group" aria-label="Steps">
            <button
              type="button"
              disabled={!desk.history.past.length}
              onClick={() => act({ do: 'undo' })}
              title="Ctrl+Z"
            >
              Undo
            </button>
            <button
              type="button"
              disabled={!desk.history.future.length}
              onClick={() => act({ do: 'redo' })}
              title="Ctrl+Shift+Z"
            >
              Redo
            </button>
          </div>
          <span className="saved-as">
            {changed ? (
              'Not saved yet'
            ) : (
              <>
                Version {desk.stored.version}, {desk.stored.saved_by}
                <br />
                {dateAndTime(desk.stored.saved_at)}
              </>
            )}
          </span>
          {changed ? (
            <button type="button" className="main" disabled={saving} onClick={() => void save()}>
              {saving ? 'Saving' : 'Save plan'}
            </button>
          ) : (
            <Link className="main" to={`/sites/${site.id}/quote`}>
              Make a quote
            </Link>
          )}
        </div>
      </aside>
    </main>
  );
}

/** The measured figure stays beside the edited one. */
function Beside({ now, measured, untouched }: { now: number; measured: number; untouched: boolean }) {
  const by = now - measured;
  const change = by === 0 ? 'changed by hand' : `by hand ${by > 0 ? '+' : '-'}${count(Math.abs(by))}`;
  return (
    <span className="beside">{untouched ? 'as measured' : `measured ${count(measured)}, ${change}`}</span>
  );
}

function TitleBlock({ site, result, ground }: { site: SiteDetail; result: Result; ground: GroundFacts }) {
  const facts: [string, string][] = [
    ['Site', `${result.acres.toFixed(2)} acres`],
    ['Outline', `${count(result.outline_ft)} ft`],
    ['Contours', `every ${ground.terrain.interval_ft} ft`],
    ['Measured', site.measured_at ? `${dateAndTime(site.measured_at)}, ${site.measured_by ?? ''}` : ''],
  ];
  return (
    <footer className="title-block">
      <div className="title-name">
        <h1>{site.name}</h1>
        <span>{site.place}</span>
      </div>
      <dl>
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
        <div className="title-ground">
          <dt>Ground</dt>
          <dd>
            {ground.credit}, {ground.surveyed}
          </dd>
        </div>
      </dl>
      <Link className="outline-link" to={`/sites/${site.id}/outline`}>
        Change outline
      </Link>
    </footer>
  );
}

interface ConflictProps {
  refusal: Refusal;
  onTheirs: () => void;
  onMine: () => void;
  onRetry: () => void;
}
function Conflict({ refusal, onTheirs, onMine, onRetry }: ConflictProps) {
  const newer = refusal.code === 'newer_plan';
  if (!newer && refusal.code !== 'measured_again') return <Fault refusal={refusal} retry={onRetry} />;
  return (
    <div className="conflict" role="alert">
      <p>
        {refusal.message}
        {newer && ' Both versions stay under Changes, whichever you go on with.'}
      </p>
      <div className="conflict-actions">
        {newer && (
          <button type="button" onClick={onMine}>
            Replace theirs with mine
          </button>
        )}
        <button type="button" onClick={onTheirs}>
          Drop mine, show {newer ? 'theirs' : 'the new plan'}
        </button>
      </div>
    </div>
  );
}
