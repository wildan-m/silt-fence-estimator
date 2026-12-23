/**
 * What an estimator can do to a plan. Every function takes a plan and gives back a new one, or a sentence that says
 * why it cannot be done.
 *
 * A plan covers every ring end to end: each piece begins where the one before it ends, and the last one runs over the
 * first corner to the first. The server checks the same rule again when the plan is saved.
 */

import { count, station, wholeFeet } from './format';
import type { Decision, Drainage, FenceType, PriceBook, Ring, Stretch, Totals } from './types';

export interface Piece extends Stretch {
  /** Stays with a piece while its ends move, so that the screen can follow it. */
  id: number;
}

export type Outcome = { plan: Piece[]; id: number } | { refused: string };

export const SHORTEST_FT = 1;
const tenth = (feet: number): number => Math.round(feet * 10) / 10;

/** A distance brought into one turn of a ring: from 0 up to its length. */
function around(feet: number, length: number): number {
  const once = tenth(((feet % length) + length) % length);
  return once >= length ? 0 : once;
}

let lastId = 0;
export const identify = (stretches: Stretch[]): Piece[] =>
  stretches.map((stretch) => ({ ...stretch, id: ++lastId }));
export const bare = (plan: Piece[]): Stretch[] =>
  plan.map(({ ring, from_ft, to_ft, decision, fence_type }) => ({
    ring,
    from_ft,
    to_ft,
    decision,
    fence_type,
  }));

export const feetOf = (piece: Stretch): number => tenth(piece.to_ft - piece.from_ft);
export const listed = (piece: Stretch): number => wholeFeet(feetOf(piece));

export function totals(plan: Stretch[]): Totals {
  const sum = (decision: Decision) =>
    plan.filter((piece) => piece.decision === decision).reduce((feet, piece) => feet + listed(piece), 0);
  return {
    fence_ft: sum('fence'),
    undecided_ft: sum('undecided'),
    none_ft: sum('none'),
    runs: plan.filter((piece) => piece.decision === 'fence').length,
    undecided_stretches: plan.filter((piece) => piece.decision === 'undecided').length,
  };
}

export const samePlan = (one: Stretch[], other: Stretch[]): boolean =>
  JSON.stringify(bare(one as Piece[])) === JSON.stringify(bare(other as Piece[]));

/** Whether every stretch is still where, and what, the tool measured. The type of fence is nobody's measurement. */
export const asMeasured = (plan: Stretch[], findings: Omit<Stretch, 'fence_type'>[]): boolean => {
  const plain = (stretch: Omit<Stretch, 'fence_type'>): Stretch => ({ ...stretch, fence_type: 'standard' });
  return samePlan(plan.map(plain), findings.map(plain));
};

/** The undecided stretch to go on with after one of them: the next one along, or else the first. */
export function nextUndecided(plan: Piece[], id: number): Piece | undefined {
  const here = plan.findIndex((piece) => piece.id === id);
  const open = plan.filter((piece) => piece.decision === 'undecided' && piece.id !== id);
  return open.find((piece) => plan.indexOf(piece) > here) ?? open[0];
}

function find(plan: Piece[], id: number): Piece {
  const piece = plan.find((candidate) => candidate.id === id);
  if (!piece) throw new Error(`there is no piece ${id}`);
  return piece;
}

/** The pieces before and after one, going round the ring. A ring in one piece has no neighbors. */
export function neighbors(plan: Piece[], id: number): { before: Piece; after: Piece } | null {
  const piece = find(plan, id);
  const ring = plan.filter((candidate) => candidate.ring === piece.ring);
  if (ring.length < 2) return null;
  const index = ring.indexOf(piece);
  const before = ring[(index + ring.length - 1) % ring.length];
  const after = ring[(index + 1) % ring.length];
  return before && after ? { before, after } : null;
}

/** Puts pieces in the order the server keeps them, each starting inside its ring. */
function ordered(plan: Piece[], rings: Ring[]): Piece[] {
  return plan
    .map((piece) => {
      const length = rings[piece.ring]?.length_ft ?? 0;
      const turns = Math.floor(tenth(piece.from_ft) / length) * length;
      return { ...piece, from_ft: tenth(piece.from_ft - turns), to_ft: tenth(piece.to_ft - turns) };
    })
    .sort((a, b) => a.ring - b.ring || a.from_ft - b.from_ft);
}

/** Two pieces without fence that touch are one: there is nothing between them to keep apart. */
function withoutSeams(plan: Piece[], rings: Ring[]): Piece[] {
  for (const piece of plan) {
    if (piece.decision !== 'none') continue;
    const next = neighbors(plan, piece.id)?.after;
    if (next?.decision !== 'none') continue;
    const joined = { ...piece, to_ft: tenth(piece.to_ft + feetOf(next)) };
    const rest = plan.filter((other) => other !== piece && other !== next);
    return withoutSeams(ordered([...rest, joined], rings), rings);
  }
  return plan;
}

const change = (plan: Piece[], id: number, values: Partial<Stretch>): Piece[] =>
  plan.map((piece) => (piece.id === id ? { ...piece, ...values } : piece));

export function decide(plan: Piece[], rings: Ring[], id: number, decision: Decision): Outcome {
  const { ring, from_ft } = find(plan, id);
  return settled(change(plan, id, { decision }), rings, ring, from_ft);
}

/** A plan without seams, and the piece that holds a place: the one that was changed may have become part of another. */
function settled(plan: Piece[], rings: Ring[], ring: number, place: number): Outcome {
  const tidy = withoutSeams(ordered(plan, rings), rings);
  const piece = at(tidy, rings, ring, place + 0.05);
  if (!piece) throw new Error(`nothing covers ${place} ft`);
  return { plan: tidy, id: piece.id };
}

export const setType = (plan: Piece[], id: number, fence_type: FenceType): Outcome => ({
  plan: change(plan, id, { fence_type }),
  id,
});

/** The piece that holds a place on a ring. */
export function at(plan: Piece[], rings: Ring[], ring: number, feet: number): Piece | undefined {
  const length = rings[ring]?.length_ft ?? 0;
  const place = around(feet, length);
  const holds = (piece: Piece, where: number) => piece.from_ft <= where && where < piece.to_ft;
  return plan.find((piece) => piece.ring === ring && (holds(piece, place) || holds(piece, place + length)));
}

/** A place given on the ring, counted on from the start of a piece, so that it can be past the first corner. */
function onward(piece: Stretch, feet: number, length: number): number {
  return tenth(piece.from_ft + around(feet - piece.from_ft, length));
}

/** How far each end of a piece can move before it would swallow a neighbor. */
export function reach(plan: Piece[], id: number): { from: [number, number]; to: [number, number] } | null {
  const piece = find(plan, id);
  const beside = neighbors(plan, id);
  if (!beside) return null;
  const before = feetOf(beside.before) - SHORTEST_FT;
  const after = feetOf(beside.after) - SHORTEST_FT;
  return {
    from: [tenth(piece.from_ft - before), tenth(piece.to_ft - SHORTEST_FT)],
    to: [tenth(piece.from_ft + SHORTEST_FT), tenth(piece.to_ft + after)],
  };
}

/** Moves one end along the ring; the neighbor gives or takes what is left. A dragged end stops where it has to. */
export function moveEnd(
  plan: Piece[],
  rings: Ring[],
  id: number,
  end: 'from' | 'to',
  feet: number,
  whenTooFar: 'refuse' | 'stop',
): Outcome {
  const piece = find(plan, id);
  const beside = neighbors(plan, id);
  const limits = reach(plan, id);
  const length = rings[piece.ring]?.length_ft ?? 0;
  if (!beside || !limits) {
    return { refused: 'This stretch goes all the way round, so it has no end to move. Split it first.' };
  }
  const [least, most] = limits[end];
  // The same place on the ring can be written with or without a full turn: take the one nearest to the end it moves.
  const middle = (least + most) / 2;
  const place = tenth(feet + Math.round((middle - feet) / length) * length);
  if (whenTooFar === 'refuse' && (place < least || place > most)) {
    const neighbor = end === 'from' ? beside.before : beside.after;
    return {
      refused:
        `${station(feet)} is out of reach: this end can go from ${station(least % length)} to ${station(most % length)}. ` +
        `Past that is ${sayDecision(neighbor.decision)} of ${count(listed(neighbor))} ft. Join it first.`,
    };
  }
  const stops = Math.min(most, Math.max(least, place));
  const neighbor = end === 'from' ? beside.before : beside.after;
  const moved = plan.map((other) => {
    if (other.id === id) return { ...other, [end === 'from' ? 'from_ft' : 'to_ft']: stops };
    if (other.id !== neighbor.id) return other;
    // Counted from the neighbor's own far end, which stays where it is.
    return end === 'from'
      ? { ...other, to_ft: tenth(other.to_ft + (stops - piece.from_ft)) }
      : { ...other, from_ft: tenth(other.from_ft + (stops - piece.to_ft)) };
  });
  return { plan: ordered(moved, rings), id };
}

export function split(plan: Piece[], rings: Ring[], id: number, feet: number): Outcome {
  const piece = find(plan, id);
  const length = rings[piece.ring]?.length_ft ?? 0;
  const place = onward(piece, feet, length);
  if (place < piece.from_ft + SHORTEST_FT || place > piece.to_ft - SHORTEST_FT) {
    return {
      refused: `${station(feet)} is not inside this stretch. It runs from ${station(piece.from_ft)} to ${station(piece.to_ft % length)}.`,
    };
  }
  const [first] = identify([{ ...piece, from_ft: place }]);
  if (!first) throw new Error('nothing was split off');
  const cut = plan.map((other) => (other.id === id ? { ...other, to_ft: place } : other));
  return { plan: ordered([...cut, first], rings), id: first.id };
}

/** One piece out of two. The answer and the fence type of the selected one count for both. */
export function join(plan: Piece[], rings: Ring[], id: number, side: 'before' | 'after'): Outcome {
  const piece = find(plan, id);
  const other = neighbors(plan, id)?.[side];
  if (!other) return { refused: 'There is nothing to join it with.' };
  const joined =
    side === 'after'
      ? { ...piece, to_ft: tenth(piece.to_ft + feetOf(other)) }
      : { ...piece, from_ft: other.from_ft, to_ft: tenth(other.from_ft + feetOf(other) + feetOf(piece)) };
  const rest = plan.filter((candidate) => candidate.id !== id && candidate.id !== other.id);
  return settled([...rest, joined], rings, piece.ring, joined.from_ft);
}

/** Puts a new run where there was no fence, or decides part of an undecided stretch. */
export function addRun(plan: Piece[], rings: Ring[], ring: number, from: number, to: number): Outcome {
  const length = rings[ring]?.length_ft ?? 0;
  if (from > length + 0.05 || to > length + 0.05) {
    return { refused: `This line is ${station(length)} long. Both ends have to be on it.` };
  }
  const start = around(from, length);
  const size = around(to - from, length);
  if (size < SHORTEST_FT) return { refused: `A run needs at least ${SHORTEST_FT} ft.` };

  const kept = plan.filter((piece) => piece.ring !== ring);
  for (const piece of plan.filter((candidate) => candidate.ring === ring)) {
    // Counted from the start of the new run, which then covers 0 to `size`, and again `length` to `length + size`.
    const begins = around(piece.from_ft - start, length);
    const ends = begins + feetOf(piece);
    const goesRound = feetOf(piece) > length - 0.05;
    const parts: [number, number][] = goesRound
      ? [[size, length]]
      : [
          [Math.max(begins, size), Math.min(ends, length)],
          [Math.max(begins, length + size), ends],
        ];
    const left = parts.filter(([a, b]) => b - a > 0.05);
    const covered = feetOf(piece) - left.reduce((sum, [a, b]) => sum + b - a, 0);
    if (covered < 0.05) {
      kept.push(piece);
      continue;
    }
    if (piece.decision === 'fence') {
      return {
        refused: `There is fence already from ${station(piece.from_ft)} to ${station(piece.to_ft % length)}.`,
      };
    }
    if (left.some(([a, b]) => b - a < SHORTEST_FT - 0.01)) {
      return {
        refused: 'That would leave less than a foot beside the new run. Move the end onto its neighbor.',
      };
    }
    kept.push(
      ...identify(left.map(([a, b]) => ({ ...piece, from_ft: tenth(start + a), to_ft: tenth(start + b) }))),
    );
  }
  const [run] = identify([
    { ring, from_ft: start, to_ft: tenth(start + size), decision: 'fence', fence_type: 'standard' },
  ]);
  if (!run) throw new Error('no run was made');
  return { plan: withoutSeams(ordered([...kept, run], rings), rings), id: run.id };
}

export const sayDecision = (decision: string): string =>
  ({ fence: 'fence', none: 'no fence', undecided: 'an undecided stretch' })[decision] ?? decision;

// ---- the drainage rule

/** Square feet of the site that drain to a piece: the most that leaves over any part of it, as in result.py. */
export function drainsTo(piece: Stretch, drains: Drainage[]): number {
  const ring = drains[piece.ring];
  if (!ring) return 0;
  const steps = ring.sqft.length;
  const first = piece.from_ft / ring.step_ft;
  const last = piece.to_ft / ring.step_ft;
  let most = 0;
  let soFar = 0;
  for (
    let step = Math.floor(first);
    step < Math.min(Math.ceil(last), Math.floor(first) + steps + 1);
    step++
  ) {
    const share = Math.min(last, step + 1) - Math.max(first, step);
    if (share > 0) soFar = Math.max(0, soFar + share * (ring.sqft[step % steps] ?? 0));
    most = Math.max(most, soFar);
  }
  return Math.round(most);
}

/** The largest area the design rule lets drain to a run of this length and type. */
export const mostSqft = (piece: Stretch, book: PriceBook): number =>
  ((piece.fence_type === 'standard' ? book.standard_sqft_per_100ft : book.backed_sqft_per_100ft) *
    feetOf(piece)) /
  100;
