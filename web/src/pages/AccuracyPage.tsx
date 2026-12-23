/** The accuracy report as a page a customer can read. Every figure is the one `uv run accuracy` wrote. */

import { useState } from 'react';

import { api } from '../desk/api';
import { count } from '../desk/format';
import { useLoad, usePageTitle } from '../desk/useLoad';
import { Fault, Waiting } from '../parts/parts';

interface ControlRow {
  key: string;
  name: string;
  known_ft: number;
  measured_ft: number;
  undecided_ft: number;
  missed_ft: number;
  extra_ft: number;
  outline_ft: number;
  difference_ft: number;
  percent: number;
  note: string;
}
interface RealRow {
  key: string;
  name: string;
  surveyed: string;
  second_ft: number;
  measured_ft: number;
  undecided_ft: number;
  both_ft: number;
  outline_ft: number;
  difference_ft: number;
  percent: number;
  note: string;
}
interface MovedRow {
  key: string;
  name: string;
  drawn_ft: number;
  moved_ft: number[];
  largest_percent: number;
}
type Condition = 'clean' | 'noise' | 'gaps' | 'spikes' | 'all';
interface Report {
  draws: number;
  control: Record<Condition, ControlRow[]>;
  real: RealRow[];
  moved: MovedRow[];
  moved_by_ft: number;
  moved_changes: [middle: number, most: number];
  confidence: { band: string; feet: number; right_percent: number | null }[];
  levels: Record<Condition, string>;
}

const NAMES: Record<Condition, string> = {
  clean: 'Clean ground',
  noise: 'With noise',
  gaps: 'With holes in the data',
  spikes: 'With trees and buildings',
  all: 'With all three',
};
const CONDITIONS = Object.keys(NAMES) as Condition[];

const signed = (value: number, digits = 0): string =>
  `${value > 0 ? '+' : ''}${value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

export default function AccuracyPage() {
  usePageTitle('Accuracy');
  const { data: report, refusal, reload } = useLoad('accuracy', () => api.accuracy<Report>());
  const [condition, setCondition] = useState<Condition>('noise');
  if (refusal) {
    return (
      <main className="accuracy" id="content">
        <Fault refusal={refusal} retry={reload} />
      </main>
    );
  }
  if (!report) return <Waiting what="Getting the report" />;

  const rows = report.control[condition];
  const most = Math.max(...report.control.clean.map((row) => row.known_ft));
  const mostReal = Math.max(
    ...report.real.map((row) => Math.max(row.second_ft, row.measured_ft + row.undecided_ft)),
  );
  return (
    <main className="accuracy" id="content">
      <div className="page-head">
        <h1>How far off is it?</h1>
        <p>
          The tool is tested on 12 outlines where geometry gives the right answer, and on 10 outlines on real
          ground against a second method that lets water run over the elevation data. The sites were fixed
          before the tool was tuned, and the poor results are left in.
        </p>
      </div>

      <div className="report-levels" role="group" aria-label="Condition of the ground data">
        {CONDITIONS.map((name) => (
          <LevelButton
            key={name}
            name={NAMES[name]}
            rows={report.control[name]}
            pressed={condition === name}
            onPress={() => setCondition(name)}
          />
        ))}
      </div>

      <section className="sheet report">
        <h2>12 outlines with a known answer: {NAMES[condition].toLowerCase()}</h2>
        <p className="hint">
          {report.levels[condition]}
          {condition !== 'clean' && ` Each figure is the mean of ${report.draws} random draws.`}
        </p>
        <Rows
          first="Right answer"
          most={most}
          rows={rows.map((row) => ({ ...row, first_ft: row.known_ft }))}
        />
      </section>

      <section className="sheet report">
        <h2>10 outlines on real ground</h2>
        <p className="hint">
          Nobody knows the right answer here, so this is one method against another. The outlines are made up;
          the ground is USGS lidar. Where the two part, the note says which feet and why.
        </p>
        <Rows
          first="Second method"
          most={mostReal}
          rows={report.real.map((row) => ({ ...row, first_ft: row.second_ft }))}
        />
      </section>

      <div className="report-pair">
        <section className="sheet report">
          <h2>If the line is drawn {report.moved_by_ft} ft off</h2>
          <p className="hint">
            No line on a map is exact to the foot, so every outline on real ground was measured again, moved{' '}
            {report.moved_by_ft} ft to each of {report.moved[0]?.moved_ft.length} sides. In half of the cases
            the total changed by {report.moved_changes[0].toFixed(1)} % or less, in the worst by{' '}
            {report.moved_changes[1].toFixed(1)} %.
          </p>
          <MovedRows rows={report.moved} />
        </section>

        <section className="sheet report">
          <h2>What the confidence means</h2>
          <p className="hint">
            Each run says how sure the tool is. On the 12 outlines with a known answer, in every condition,
            this is how often it was right.
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">The tool said</th>
                <th scope="col" className="number">
                  Feet
                </th>
                <th scope="col" className="number">
                  Right
                </th>
              </tr>
            </thead>
            <tbody>
              {report.confidence.map((row) => (
                <tr key={row.band}>
                  <th scope="row">{row.band}</th>
                  <td className="number">{count(row.feet)}</td>
                  <td className="number">
                    {row.right_percent === null ? 'no such run' : `${row.right_percent} %`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </main>
  );
}

function MovedRows({ rows }: { rows: MovedRow[] }) {
  const most = Math.max(...rows.flatMap((row) => row.moved_ft));
  return (
    <table className="report-table">
      <thead>
        <tr>
          <th scope="col">Site</th>
          <th scope="col">
            <span className="legend">
              <svg viewBox="0 0 20 14" width="20" height="14" aria-hidden="true">
                <path className="strip-fence" d="M0 7H20" />
                <path className="strip-tick" d="M8 1V13" />
              </svg>
              least to most, tick as drawn
            </span>
          </th>
          {['As drawn', 'Least', 'Most', 'Largest change'].map((name) => (
            <th key={name} scope="col" className="number">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const [low, high] = [Math.min(...row.moved_ft), Math.max(...row.moved_ft)];
          return (
            <tr key={row.key}>
              <th scope="row">{row.name}</th>
              <td className="pair-cell">
                <Range low={low} high={high} at={row.drawn_ft} most={most} />
              </td>
              <td className="number" data-label="As drawn">
                {count(row.drawn_ft)} ft
              </td>
              <td className="number" data-label="Least">
                {count(low)} ft
              </td>
              <td className="number" data-label="Most">
                {count(high)} ft
              </td>
              <td className="number" data-label="Largest change">
                {signed(row.largest_percent, 1)} %
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

interface Row {
  key: string;
  name: string;
  surveyed?: string;
  first_ft: number;
  measured_ft: number;
  undecided_ft: number;
  difference_ft: number;
  percent: number;
  note: string;
}

/** One line a site. On a narrow screen every line becomes a block, and each figure brings its own label. */
function Rows({ rows, first, most }: { rows: Row[]; first: string; most: number }) {
  return (
    <table className="report-table">
      <thead>
        <tr>
          <th scope="col">Site</th>
          <th scope="col">
            <span className="legend">
              <svg viewBox="0 0 20 14" width="20" height="14" aria-hidden="true">
                <path className="strip-known" d="M0 3.5H20" />
                <path className="strip-fence" d="M0 10.5H20" />
              </svg>
              {first.toLowerCase()} above, measured below
            </span>
          </th>
          {[first, 'Measured', 'Difference', 'Undecided'].map((name) => (
            <th key={name} scope="col" className="number">
              {name}
            </th>
          ))}
          <th scope="col">Why</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key}>
            <th scope="row">
              {row.name}
              {row.surveyed && <span className="under">Surveyed {row.surveyed}</span>}
            </th>
            <td className="pair-cell">
              <Pair first={row.first_ft} measured={row.measured_ft} open={row.undecided_ft} most={most} />
            </td>
            <td className="number" data-label={first}>
              {count(row.first_ft)} ft
            </td>
            <td className="number" data-label="Measured">
              {count(row.measured_ft)} ft
            </td>
            <td className="number" data-label="Difference">
              {signed(row.difference_ft)} ft <span className="percent">{signed(row.percent, 1)} %</span>
            </td>
            <td className="number" data-label="Undecided">
              {row.undecided_ft ? `${count(row.undecided_ft)} ft` : ''}
            </td>
            <td className="why">{row.note}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function LevelButton({
  name,
  rows,
  pressed,
  onPress,
}: {
  name: string;
  rows: ControlRow[];
  pressed: boolean;
  onPress: () => void;
}) {
  const sum = (pick: (row: ControlRow) => number) => rows.reduce((total, row) => total + pick(row), 0);
  const wrong = (100 * sum((row) => row.missed_ft + row.extra_ft)) / sum((row) => row.known_ft);
  const open = (100 * sum((row) => row.undecided_ft)) / sum((row) => row.outline_ft);
  return (
    <button type="button" aria-pressed={pressed} onClick={onPress}>
      <span>{name}</span>
      <strong>{wrong.toFixed(1)} % wrong</strong>
      <small>{open.toFixed(1)} % left undecided</small>
    </button>
  );
}

const WIDE = 170;

/** The totals of one outline moved about: from the least to the most, and a tick where it was drawn. */
function Range({ low, high, at, most }: { low: number; high: number; at: number; most: number }) {
  const scale = (feet: number) => ((WIDE - 2) * feet) / most + 1;
  return (
    <svg className="strip pair" viewBox={`0 0 ${WIDE} 18`} width={WIDE} height="18" aria-hidden="true">
      <path className="strip-rest" d={`M0 9H${scale(low).toFixed(1)}`} />
      <path className="strip-fence" d={`M${scale(low).toFixed(1)} 9H${scale(high).toFixed(1)}`} />
      <path className="strip-tick" d={`M${scale(at).toFixed(1)} 2V16`} />
    </svg>
  );
}

/** Two lines on one scale: what is right above, what was measured below, with the undecided feet dashed. */
function Pair({
  first,
  measured,
  open,
  most,
}: {
  first: number;
  measured: number;
  open: number;
  most: number;
}) {
  const scale = (feet: number) => (WIDE * feet) / most;
  const run = scale(measured);
  return (
    <svg className="strip pair" viewBox={`0 0 ${WIDE} 18`} width={WIDE} height="18" aria-hidden="true">
      <path className="strip-known" d={`M0 4.5H${scale(first).toFixed(1)}`} />
      <path className="strip-fence" d={`M0 12.5H${run.toFixed(1)}`} />
      {open > 0 && (
        <path className="strip-open" d={`M${(run + 2).toFixed(1)} 12.5h${scale(open).toFixed(1)}`} />
      )}
    </svg>
  );
}
