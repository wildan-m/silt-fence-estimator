/** The site plan: the outline, the runs with their posts, hachures and flags, and the handles to change them. */

import { useMemo, useRef, useState, type MouseEvent } from 'react';

import { acres } from '../desk/format';
import { at, listed, type Piece } from '../desk/plan';
import type { Finding, Gather, GroundFacts, Ring } from '../desk/types';
import { follow, lengthOf, lineBetween, nearest, pathOf, pointAt, shorterWay, type Spot } from './geometry';
import { placeFlags, TALL, TEXT, type Flag } from './flags';
import GroundMap, { type View } from './GroundMap';
import { Handle } from './Handle';

export type Tool = 'select' | 'add' | 'split';

interface Place {
  ring: number;
  feet: number;
}

interface Props {
  ground: GroundFacts;
  rings: Ring[];
  plan: Piece[];
  numbers: Map<number, string>;
  findings: Finding[];
  gathers: Gather[];
  showMeasured: boolean;
  selected: number | null;
  hovered: number | null;
  tool: Tool;
  onTool: (tool: Tool) => void;
  onHover: (id: number | null) => void;
  onSelect: (id: number | null) => void;
  onDrag: (id: number, end: 'from' | 'to', feet: number, done: boolean) => void;
  onAdd: (ring: number, from: number, to: number) => void;
  onSplit: (id: number, feet: number) => void;
}

const SNAP_PX = 28;
const POST_FT = 6;

export default function PlanMap(props: Props) {
  const { ground, rings, plan, tool } = props;
  const [start, setStart] = useState<Place | null>(null);
  const [pointer, setPointer] = useState<Spot | null>(null);
  const corners = useMemo(() => rings.flatMap((ring) => ring.corners), [rings]);

  const click = (spot: Spot, view: View) => {
    if (tool === 'select') {
      props.onSelect(null);
      return;
    }
    const here = snap(rings, view, spot, start?.ring);
    if (!here) return;
    if (tool === 'split') {
      const piece = at(plan, rings, here.ring, here.feet);
      if (piece) props.onSplit(piece.id, here.feet);
    } else if (!start) {
      setStart(here);
    } else {
      setStart(null);
      props.onAdd(here.ring, ...shorterWay(start.feet, here.feet, rings[here.ring]?.length_ft ?? 0));
    }
  };

  return (
    <GroundMap
      ground={ground}
      fit={corners}
      label="Site plan"
      drawing={tool !== 'select'}
      onClick={(_, spot, view) => click(spot, view)}
      onPoint={setPointer}
      tools={
        <>
          <div className="tool-group" role="group" aria-label="Tools">
            {(['select', 'add', 'split'] as const).map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={tool === name}
                onClick={() => {
                  setStart(null);
                  props.onTool(name);
                }}
              >
                {{ select: 'Select', add: 'Add run', split: 'Split' }[name]}
              </button>
            ))}
          </div>
          {tool !== 'select' && (
            <p className="map-hint" role="status">
              {tool === 'split'
                ? 'Click the line where it is to be cut.'
                : start
                  ? 'Now click where the run ends.'
                  : 'Click the outline where the new run begins.'}
            </p>
          )}
        </>
      }
    >
      {(view) => {
        const here = tool === 'select' || !pointer ? null : snap(rings, view, pointer, start?.ring);
        return (
          <>
            <Lines {...props} view={view} />
            {tool === 'add' && start && here && <Draft view={view} rings={rings} start={start} here={here} />}
            {here && <Dot spot={view.project(pointAt(ringAt(rings, here.ring), here.feet))} />}
            {start && <Dot spot={view.project(pointAt(ringAt(rings, start.ring), start.feet))} />}
          </>
        );
      }}
    </GroundMap>
  );
}

const ringAt = (rings: Ring[], index: number): Ring => {
  const ring = rings[index];
  if (!ring) throw new Error(`there is no ring ${index}`);
  return ring;
};

function snap(rings: Ring[], view: View, spot: Spot, only?: number): Place | null {
  const found = nearest(only === undefined ? rings : [ringAt(rings, only)], view.project, spot);
  return found && found.away <= SNAP_PX ? { ring: only ?? found.ring, feet: found.feet } : null;
}

const Dot = ({ spot: [x, y] }: { spot: Spot }) => <circle className="dot" cx={x} cy={y} r="6" />;

function Draft({ view, rings, start, here }: { view: View; rings: Ring[]; start: Place; here: Place }) {
  const ring = ringAt(rings, start.ring);
  const [from, to] = shorterWay(start.feet, here.feet, ring.length_ft);
  const end = to < from ? to + ring.length_ft : to;
  const spots = lineBetween(ring, from, end).map(view.project);
  const [x, y] = view.project(pointAt(ring, here.feet));
  return (
    <>
      <path className="draft" d={pathOf(spots)} />
      <text className="draft-feet" x={x + 14} y={y - 12}>
        {Math.round(end - from).toLocaleString('en-US')} ft
      </text>
    </>
  );
}

function Lines(props: Props & { view: View }) {
  const { view, rings, plan, numbers, selected, hovered, tool } = props;
  const outlines = rings.map((ring) => ring.corners.map(view.project));
  const lineOf = (piece: { ring: number; from_ft: number; to_ft: number }) =>
    lineBetween(ringAt(rings, piece.ring), piece.from_ft, piece.to_ft).map(view.project);
  const drawn = plan.map((piece) => ({ piece, line: lineOf(piece) }));
  const flags = placeFlags(
    drawn
      .filter(({ piece }) => piece.decision !== 'none')
      .map(({ piece, line }) => ({
        id: piece.id,
        line,
        ring: outlines[piece.ring] ?? [],
        isHole: piece.ring > 0,
        number: numbers.get(piece.id) ?? '?',
        words: `${listed(piece).toLocaleString('en-US')}'`,
        always: piece.id === selected || piece.id === hovered,
      })),
  );
  const decisions = new Map(plan.map((piece) => [piece.id, piece.decision]));
  const pressed = useRef<Spot>([0, 0]);
  const touch = (id: number) => ({
    onPointerEnter: () => props.onHover(id),
    onPointerLeave: () => props.onHover(null),
    onPointerDown: ({ clientX, clientY }: MouseEvent) => (pressed.current = [clientX, clientY]),
    onClick: ({ clientX, clientY }: MouseEvent) => {
      // A press that moved the map is not a choice of the run it began on.
      const moved = Math.hypot(clientX - pressed.current[0], clientY - pressed.current[1]) > 4;
      if (tool === 'select' && !moved) props.onSelect(id);
    },
  });
  const active = drawn.find(({ piece }) => piece.id === selected);
  const frame = `M0 0H${view.wide}V${view.tall}H0Z`;

  return (
    <>
      <path className="outside" d={frame + outlines.map((outline) => pathOf(outline, true)).join('')} />
      {props.showMeasured &&
        props.findings
          .filter((finding) => finding.decision === 'fence')
          .map((finding) => (
            <path
              key={`${finding.ring}-${finding.from_ft}`}
              className="measured"
              d={pathOf(lineOf(finding))}
            />
          ))}
      {outlines.map((outline, index) => (
        <path key={index} className="outline" d={pathOf(outline, true)} />
      ))}
      {drawn.map(({ piece, line }) => (
        <g
          key={piece.id}
          className={`piece ${piece.decision}`}
          data-piece={numbers.get(piece.id) ?? 'none'}
          data-state={piece.id === selected ? 'selected' : piece.id === hovered ? 'hovered' : undefined}
        >
          {piece.id === selected && <path className="casing" d={pathOf(line)} />}
          {piece.decision === 'undecided' && <path className="hollow" d={pathOf(line)} />}
          <path className="line" d={pathOf(line)} />
          {piece.decision === 'fence' && (
            <Posts line={line} feetPerPixel={view.feetPerPixel} outward={piece.ring === 0 ? 1 : -1} />
          )}
          <path className="hit" d={pathOf(line)} {...touch(piece.id)} />
        </g>
      ))}
      {props.gathers.map((gather) => {
        const [x, y] = view.project(pointAt(ringAt(rings, gather.ring), gather.at_ft));
        return (
          <g key={`${gather.ring}-${gather.at_ft}`} className="gather" transform={`translate(${x} ${y})`}>
            <title>{`Water from ${acres(gather.sqft)} gathers here`}</title>
            <path d="M0 -8L7.5 5H-7.5Z" />
          </g>
        );
      })}
      {flags.map(
        ({ id, tiedTo, spot }) => tiedTo && <path key={id} className="tie" d={pathOf([tiedTo, spot])} />,
      )}
      {flags.map((flag) => (
        <FlagMark key={flag.id} flag={flag} kind={decisions.get(flag.id) ?? 'fence'} touch={touch(flag.id)} />
      ))}
      {active && tool === 'select' && plan.filter(({ ring }) => ring === active.piece.ring).length > 1 && (
        <>
          {(['from', 'to'] as const).map((end) => (
            <Handle
              key={end}
              spot={(end === 'from' ? active.line[0] : active.line.at(-1)) ?? [0, 0]}
              onDrag={(spot, done) => {
                const found = nearest([ringAt(rings, active.piece.ring)], view.project, spot);
                if (found) props.onDrag(active.piece.id, end, found.feet, done);
              }}
            />
          ))}
        </>
      )}
    </>
  );
}

/** A tick for every few posts across the run, and hachures down the slope on the side off the site. */
function Posts({ line, feetPerPixel, outward }: { line: Spot[]; feetPerPixel: number; outward: 1 | -1 }) {
  const every = [1, 2, 5, 10, 20].find((posts) => (posts * POST_FT) / feetPerPixel >= 13) ?? 20;
  const step = Math.max(6, (every * POST_FT) / feetPerPixel);
  const place = follow(line, outward);
  const stroke = (from: number, to: number, distance: number) => {
    const { spot, off } = place(distance);
    const point = (reach: number) =>
      `${(spot[0] + off[0] * reach).toFixed(1)} ${(spot[1] + off[1] * reach).toFixed(1)}`;
    return `M${point(from)}L${point(to)}`;
  };
  const count = Math.floor(lengthOf(line) / step);
  const middles = Array.from({ length: count }, (_, index) => (index + 0.5) * step);
  return (
    <>
      <path
        className="hachures"
        d={middles.map((middle) => stroke(7, 22, middle) + stroke(7, 16, middle + step / 2)).join('')}
      />
      <path className="posts" d={middles.map((middle) => stroke(-5.5, 5.5, middle)).join('')} />
    </>
  );
}

function FlagMark({ flag, kind, touch }: { flag: Flag; kind: string; touch: object }) {
  const left = -flag.wide / 2;
  const wordsWide = flag.wide - flag.numberWide;
  return (
    <g
      className={`flag ${kind}`}
      transform={`translate(${flag.spot[0].toFixed(1)} ${flag.spot[1].toFixed(1)}) rotate(${flag.turned.toFixed(1)})`}
      fontSize={TEXT}
      {...touch}
    >
      <rect className="flag-number" x={left} y={-TALL / 2} width={flag.numberWide} height={TALL} />
      <text className="flag-number-text" x={left + flag.numberWide / 2} y={TEXT * 0.35}>
        {flag.number}
      </text>
      {flag.words && (
        <>
          <rect
            className="flag-words"
            x={left + flag.numberWide}
            y={-TALL / 2}
            width={wordsWide}
            height={TALL}
          />
          <text className="flag-words-text" x={left + flag.numberWide + wordsWide / 2} y={TEXT * 0.35}>
            {flag.words}
          </text>
        </>
      )}
    </g>
  );
}
