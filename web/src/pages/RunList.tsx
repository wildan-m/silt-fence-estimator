/** Every stretch of the outline as a list. All that can be done on the map can be done here by keyboard. */

import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
  type SubmitEvent,
} from 'react';

import { acres, count, held, parseStation, station } from '../desk/format';
import {
  addRun,
  decide,
  drainsTo,
  feetOf,
  join,
  listed,
  mostSqft,
  moveEnd,
  neighbors,
  nextUndecided,
  sayDecision,
  setType,
  split,
  type Outcome,
  type Piece,
} from '../desk/plan';
import type { Decision, FenceType, PriceBook, Result, Ring } from '../desk/types';
import { measuredUnder } from '../desk/work';

interface Props {
  plan: Piece[];
  rings: Ring[];
  result: Result;
  numbers: Map<number, string>;
  book: PriceBook | null;
  selected: number | null;
  hovered: number | null;
  onHover: (id: number | null) => void;
  onSelect: (id: number | null) => void;
  onEdit: (outcome: Outcome) => void;
}

const GROUPS: { decision: Decision; title: string; none: string }[] = [
  { decision: 'undecided', title: 'To decide', none: '' },
  { decision: 'fence', title: 'Fence', none: 'No fence on this plan yet.' },
  { decision: 'none', title: 'No fence', none: '' },
];

export function RunList(props: Props) {
  const { plan, rings, onEdit } = props;
  const list = useRef<HTMLDivElement>(null);
  const edited = useRef(false);
  const edit = (outcome: Outcome) => {
    edited.current = true;
    onEdit(outcome);
  };
  useLayoutEffect(() => {
    // The button that was pressed can be gone with its row. The keyboard goes on from the row that is selected now.
    if (edited.current && document.activeElement === document.body) {
      list.current?.querySelector<HTMLElement>('[data-state=selected] .row-main')?.focus();
    }
    edited.current = false;
  }, [plan]);
  return (
    <div ref={list}>
      {GROUPS.map(({ decision, title, none }) => {
        const pieces = plan.filter((piece) => piece.decision === decision);
        if (!pieces.length && !none) return null;
        return (
          <section key={decision} className={`group ${decision}`}>
            <h2>
              {title} <span className="tally">{pieces.length}</span>
            </h2>
            {pieces.length ? (
              <ol>
                {pieces.map((piece) => (
                  <Row key={piece.id} piece={piece} {...props} onEdit={edit} />
                ))}
              </ol>
            ) : (
              <p className="empty">{none}</p>
            )}
            {decision === 'fence' && <AddRun plan={plan} rings={rings} onEdit={onEdit} />}
          </section>
        );
      })}
    </div>
  );
}

const where = (piece: Piece, rings: Ring[]): string => {
  const length = rings[piece.ring]?.length_ft ?? 1;
  const hole = piece.ring ? `, hole ${piece.ring}` : '';
  return `${station(piece.from_ft)} to ${station(piece.to_ft % length)}${hole}`;
};

function Row(props: Props & { piece: Piece }) {
  const { piece, rings, result, numbers, book, selected, hovered, onHover, onSelect, onEdit, plan } = props;
  const isSelected = piece.id === selected;
  const node = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (isSelected) node.current?.scrollIntoView({ block: 'nearest' });
  }, [isSelected]);

  const under = measuredUnder(piece, result.findings, rings);
  const main = under[0]?.finding;
  const agrees = under.length === 1 && main?.decision === piece.decision;
  const drains = drainsTo(piece, result.drains);
  const tooMuch =
    Boolean(book?.warn_about_area) &&
    book !== null &&
    piece.decision === 'fence' &&
    drains > mostSqft(piece, book);
  const number = numbers.get(piece.id);
  /** Decides an undecided stretch and goes on to the next one. */
  const settle = (event: MouseEvent, decision: Decision) => {
    // The next stretch moves up under the pointer: the second half of a double click must not decide that one too.
    if (event.detail > 1) return;
    const outcome = decide(plan, rings, piece.id, decision);
    const next = nextUndecided(plan, piece.id);
    onEdit(next && 'plan' in outcome ? { ...outcome, id: next.id } : outcome);
  };

  return (
    <li
      ref={node}
      className={`row ${piece.decision}`}
      data-state={isSelected ? 'selected' : piece.id === hovered ? 'hovered' : undefined}
      onPointerEnter={() => onHover(piece.id)}
      onPointerLeave={() => onHover(null)}
    >
      <button
        type="button"
        className="row-main"
        aria-expanded={isSelected}
        onClick={() => onSelect(isSelected ? null : piece.id)}
        onFocus={() => onHover(piece.id)}
        onBlur={() => onHover(null)}
      >
        <span className="row-number">{number ?? (piece.decision === 'undecided' ? '?' : '')}</span>
        <span className="row-feet">{count(listed(piece))} ft</span>
        <span className="row-where">{where(piece, rings)}</span>
        <span className="row-sure">
          {tooMuch && <span className="over">Too much water</span>}
          {agrees && main.confidence > 0 ? `${main.confidence} % sure` : !agrees ? 'by hand' : ''}
        </span>
        <span className="row-reason">{held(main?.reason ?? '')}</span>
      </button>
      {piece.decision === 'undecided' && (
        <div className="decide">
          <button type="button" onClick={(event) => settle(event, 'fence')}>
            Fence
          </button>
          <button type="button" onClick={(event) => settle(event, 'none')}>
            No fence
          </button>
        </div>
      )}
      {isSelected && (
        <Editor {...props}>
          <Facts piece={piece} under={under} drains={drains} book={book} rings={rings} />
        </Editor>
      )}
    </li>
  );
}

function Facts({
  piece,
  under,
  drains,
  book,
  rings,
}: {
  piece: Piece;
  under: ReturnType<typeof measuredUnder>;
  drains: number;
  book: PriceBook | null;
  rings: Ring[];
}) {
  const most = book && mostSqft(piece, book);
  return (
    <ul className="facts">
      {under.slice(0, 4).map(({ finding, feet }) => (
        <li key={`${finding.ring}-${finding.from_ft}`}>
          {held(
            [
              `Measured as ${sayDecision(finding.decision)}${under.length > 1 ? ` on ${count(feet)} ft of it` : ''}` +
                `${finding.confidence > 0 ? `, ${finding.confidence} % sure` : ''}. ` +
                `The ground falls ${slopes(finding)} the line.`,
              finding.read_otherwise_ft > 0 &&
                `${count(finding.read_otherwise_ft)} ft inside read otherwise.`,
              finding.unread_ft > 0 && `${count(finding.unread_ft)} ft inside could not be read.`,
            ]
              .filter(Boolean)
              .join(' '),
          )}
        </li>
      ))}
      {piece.decision === 'fence' && most !== null && (
        <li className={book?.warn_about_area && drains > most ? 'over' : undefined}>
          {held(
            `${acres(drains)} ${drains > 43_560 ? 'drain' : 'drains'} to it. The design rule allows ${acres(most)} for ` +
              `${count(listed(piece))} ft of ${piece.fence_type === 'standard' ? 'plain' : 'backed'} fence.`,
          )}
        </li>
      )}
      {result(piece, rings)}
    </ul>
  );
}

const slopes = (finding: { falls_out: number; falls_along: number }): string =>
  `${Math.abs(finding.falls_out).toFixed(1)} % ${finding.falls_out >= 0 ? 'off' : 'into'} the site and ` +
  `${Math.abs(finding.falls_along).toFixed(1)} % along`;

const result = (piece: Piece, rings: Ring[]): ReactNode =>
  feetOf(piece) >= (rings[piece.ring]?.length_ft ?? 0) - 0.05 ? <li>It goes all the way round.</li> : null;

const TYPES: [FenceType, string][] = [
  ['standard', 'Silt fence'],
  ['wire', 'Wire-backed'],
  ['super', 'Super'],
];

function Editor({
  piece,
  plan,
  rings,
  numbers,
  onEdit,
  children,
}: Props & { piece: Piece; children: ReactNode }) {
  const length = rings[piece.ring]?.length_ft ?? 1;
  const beside = neighbors(plan, piece.id);
  const name = useId();
  const called = (other: Piece, side: string) =>
    other.decision === 'fence' ? `run ${numbers.get(other.id) ?? ''}` : `${count(listed(other))} ft ${side}`;
  return (
    <div className="editor">
      {children}
      {beside && (
        <div className="ends">
          <StationField
            label="From"
            feet={piece.from_ft}
            length={length}
            onSet={(feet) => onEdit(moveEnd(plan, rings, piece.id, 'from', feet, 'refuse'))}
          />
          <StationField
            label="To"
            feet={piece.to_ft}
            length={length}
            onSet={(feet) => onEdit(moveEnd(plan, rings, piece.id, 'to', feet, 'refuse'))}
          />
          <StationField
            label="Split at"
            feet={null}
            length={length}
            onSet={(feet) => onEdit(split(plan, rings, piece.id, feet))}
          />
        </div>
      )}
      {!beside && (
        <div className="ends">
          <StationField
            label="Split at"
            feet={null}
            length={length}
            onSet={(feet) => onEdit(split(plan, rings, piece.id, feet))}
          />
        </div>
      )}
      {piece.decision === 'fence' && (
        <fieldset className="types">
          <legend>Fence type</legend>
          {TYPES.map(([type, words]) => (
            <label key={type}>
              <input
                type="radio"
                name={name}
                checked={piece.fence_type === type}
                onChange={() => onEdit(setType(plan, piece.id, type))}
              />
              {words}
            </label>
          ))}
        </fieldset>
      )}
      <div className="editor-actions">
        {beside && (
          <>
            <button type="button" onClick={() => onEdit(join(plan, rings, piece.id, 'before'))}>
              Join {called(beside.before, 'before')}
            </button>
            {beside.before !== beside.after && (
              <button type="button" onClick={() => onEdit(join(plan, rings, piece.id, 'after'))}>
                Join {called(beside.after, 'after')}
              </button>
            )}
          </>
        )}
        {piece.decision === 'fence' && (
          <button type="button" onClick={() => onEdit(decide(plan, rings, piece.id, 'none'))}>
            Remove run
          </button>
        )}
        {piece.decision === 'none' && (
          <button type="button" onClick={() => onEdit(decide(plan, rings, piece.id, 'fence'))}>
            Put fence here
          </button>
        )}
        {piece.decision !== 'undecided' && (
          <button type="button" onClick={() => onEdit(decide(plan, rings, piece.id, 'undecided'))}>
            Mark undecided
          </button>
        )}
      </div>
    </div>
  );
}

/** A distance typed as 3+25 or 325. Enter sets it; the up and down keys move it by a foot. */
function StationField({
  label,
  feet,
  length,
  onSet,
}: {
  label: string;
  feet: number | null;
  length: number;
  onSet: (feet: number) => void;
}) {
  const id = useId();
  const shown = feet === null ? '' : station(feet % length);
  const [typed, setTyped] = useState<string | null>(null);
  const [wrong, setWrong] = useState(false);

  const set = () => {
    if (typed === null) return;
    const place = typed.trim() && typed !== shown ? parseStation(typed) : undefined;
    setWrong(place === null);
    if (place === null) return;
    setTyped(null);
    if (place !== undefined) onSet(place);
  };
  const press = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      set();
    } else if (event.key === 'Escape') {
      setTyped(null);
      setWrong(false);
    } else if (feet !== null && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
      event.preventDefault();
      setTyped(null);
      onSet((feet + (event.key === 'ArrowUp' ? 1 : -1) + length) % length);
    }
  };
  return (
    <div className="station">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={typed ?? shown}
        placeholder={feet === null ? '3+25' : undefined}
        inputMode="text"
        autoComplete="off"
        aria-invalid={wrong || undefined}
        aria-describedby={wrong ? `${id}-wrong` : undefined}
        onChange={(event) => setTyped(event.target.value)}
        onKeyDown={press}
        onBlur={set}
      />
      {wrong && (
        <span className="field-fault" id={`${id}-wrong`}>
          Write 3+25 or 325
        </span>
      )}
    </div>
  );
}

function AddRun({
  plan,
  rings,
  onEdit,
}: {
  plan: Piece[];
  rings: Ring[];
  onEdit: (outcome: Outcome) => void;
}) {
  const [ring, setRing] = useState(0);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const id = useId();
  const add = (event: SubmitEvent) => {
    event.preventDefault();
    const [start, end] = [parseStation(from), parseStation(to)];
    if (start === null || end === null) {
      onEdit({ refused: 'Write both ends of the new run as 3+25 or 325.' });
      return;
    }
    const outcome = addRun(plan, rings, ring, start, end);
    onEdit(outcome);
    if (!('refused' in outcome)) {
      setFrom('');
      setTo('');
    }
  };
  return (
    <form className="add-run" onSubmit={add}>
      <span className="add-title">Add a run</span>
      {rings.length > 1 && (
        <select
          aria-label="On which line"
          value={ring}
          onChange={(event) => setRing(Number(event.target.value))}
        >
          {rings.map((_, index) => (
            <option key={index} value={index}>
              {index ? `Hole ${index}` : 'Outline'}
            </option>
          ))}
        </select>
      )}
      <label htmlFor={`${id}-from`}>from</label>
      <input
        id={`${id}-from`}
        value={from}
        placeholder="3+25"
        onChange={(event) => setFrom(event.target.value)}
      />
      <label htmlFor={`${id}-to`}>to</label>
      <input id={`${id}-to`} value={to} placeholder="4+10" onChange={(event) => setTo(event.target.value)} />
      <button>Add</button>
    </form>
  );
}
