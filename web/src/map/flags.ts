/**
 * Where the flags stand: the number of a run and its footage, on the straightest part of the run, on the side without
 * hachures, and off every other flag and run. The same idea as in the server's drawing.py.
 */

import { inside, type Spot } from './geometry';

export interface Flag {
  id: number;
  spot: Spot;
  turned: number;
  number: string;
  /** Empty where there is only room for the number. */
  words: string;
  wide: number;
  numberWide: number;
  /** The place on the run, when the flag stands apart from it. */
  tiedTo: Spot | null;
}

export interface Wanted {
  id: number;
  line: Spot[];
  ring: Spot[];
  isHole: boolean;
  number: string;
  words: string;
  /** Selected and hovered runs keep their flag even where it covers something. */
  always: boolean;
}

export const TEXT = 15;
export const TALL = 21;
const NARROW: Record<string, number> = { "'": 0.17, ',': 0.21, ' ': 0.2, '?': 0.42 };
const wide = (words: string): number =>
  words ? Array.from(words).reduce((sum, letter) => sum + TEXT * (NARROW[letter] ?? 0.478), 0) + 11 : 0;

interface Box {
  spot: Spot;
  turned: number;
  half: Spot;
}

export function placeFlags(wanted: Wanted[]): Flag[] {
  const placed: { flag: Flag; box: Box }[] = [];
  const size = (line: Spot[]) => Math.max(...sides(line).map(({ length }) => length), 0);
  for (const run of [...wanted].sort(
    (a, b) => Number(b.always) - Number(a.always) || size(b.line) - size(a.line),
  )) {
    let best: { cost: number; flag: Flag; box: Box } | null = null;
    for (const [extra, flag] of places(run)) {
      const box: Box = { spot: flag.spot, turned: flag.turned, half: [flag.wide / 2 + 1, TALL / 2 + 1] };
      const covered =
        placed.filter((other) => overlap(box, other.box)).length +
        wanted.filter((other) => touches(box, other.line)).length;
      const cost = extra + 3 * covered;
      if (!best || cost < best.cost) best = { cost, flag, box };
    }
    if (best && (best.cost < 2.5 || run.always)) placed.push(best);
  }
  return placed.map(({ flag }) => flag);
}

function sides(line: Spot[]): { start: Spot; end: Spot; length: number }[] {
  return line
    .slice(1)
    .map((end, index) => {
      const start = line[index] ?? end;
      return { start, end, length: Math.hypot(end[0] - start[0], end[1] - start[1]) };
    })
    .sort((a, b) => b.length - a.length);
}

/** Places to try, each with what it costs to prefer another: the middle of the longest side comes first. */
function* places(run: Wanted): Generator<[number, Flag]> {
  const all = sides(run.line);
  const longest = all[0]?.length ?? 1;
  const numberWide = wide(run.number);
  const full = numberWide + wide(run.words);
  for (const { start, end, length } of all.slice(0, 4)) {
    const angle = Math.atan2(end[1] - start[1], end[0] - start[0]);
    const across: Spot = [Math.sin(angle), -Math.cos(angle)];
    const degrees = (angle * 180) / Math.PI;
    const turned = degrees > 90 ? degrees - 180 : degrees <= -90 ? degrees + 180 : degrees;
    for (const [share, offMiddle] of [
      [0.5, 0],
      [0.3, 0.1],
      [0.7, 0.1],
      [0.1, 0.2],
      [0.9, 0.2],
    ] as const) {
      const onLine: Spot = [start[0] + share * (end[0] - start[0]), start[1] + share * (end[1] - start[1])];
      for (const side of [-1, 1]) {
        for (const distance of [20, 32, 46]) {
          const spot: Spot = [
            onLine[0] + across[0] * side * distance,
            onLine[1] + across[1] * side * distance,
          ];
          const onHachures = inside(run.ring, spot) === run.isHole;
          const cost =
            offMiddle +
            (onHachures ? 0.25 : 0) +
            0.3 * (1 - length / (longest || 1)) +
            0.01 * (distance - 20);
          const tiedTo = distance > 20 ? onLine : null;
          const flag = { id: run.id, spot, turned, number: run.number, numberWide, tiedTo };
          yield [cost, { ...flag, words: run.words, wide: full }];
          if (!run.always) yield [cost + 0.8, { ...flag, words: '', wide: numberWide }];
        }
      }
    }
  }
}

const turn = ([x, y]: Spot, degrees: number): Spot => {
  const [cos, sin] = [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180)];
  return [x * cos - y * sin, x * sin + y * cos];
};

/** Whether two turned boxes overlap: they do not when a line along a side of one of them parts them. */
function overlap(one: Box, other: Box): boolean {
  if (
    Math.hypot(one.spot[0] - other.spot[0], one.spot[1] - other.spot[1]) >
    one.half[0] + other.half[0] + 2 * TALL
  ) {
    return false;
  }
  return !parted(one, other) && !parted(other, one);
}

function parted(one: Box, other: Box): boolean {
  const corners = [
    [-1, -1],
    [1, -1],
    [1, 1],
    [-1, 1],
  ].map(([a, b]) => {
    const [x, y] = turn([(a ?? 0) * other.half[0], (b ?? 0) * other.half[1]], other.turned);
    return turn([x + other.spot[0] - one.spot[0], y + other.spot[1] - one.spot[1]], -one.turned);
  });
  return ([0, 1] as const).some(
    (axis) =>
      Math.min(...corners.map((corner) => corner[axis])) > one.half[axis] ||
      Math.max(...corners.map((corner) => corner[axis])) < -one.half[axis],
  );
}

/** Whether a line passes under a box. */
function touches(box: Box, line: Spot[]): boolean {
  const own = line.map(([x, y]) => turn([x - box.spot[0], y - box.spot[1]], -box.turned));
  return own.slice(1).some((end, index) => {
    const start = own[index] ?? end;
    let [enters, leaves] = [0, 1];
    for (const axis of [0, 1] as const) {
      const step = end[axis] - start[axis];
      const [near, far] = [-box.half[axis] - 3 - start[axis], box.half[axis] + 3 - start[axis]];
      if (Math.abs(step) < 1e-9) {
        if (near > 0 || far < 0) return false;
        continue;
      }
      enters = Math.max(enters, Math.min(near / step, far / step));
      leaves = Math.min(leaves, Math.max(near / step, far / step));
    }
    return enters <= leaves;
  });
}
