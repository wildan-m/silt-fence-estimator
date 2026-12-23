/** Places along a ring, on the ground and on the screen. */

import type { LonLat, Ring } from '../desk/types';

export type Spot = [number, number];

/** The place a number of feet along a ring. The same rule as in the server's drawing.py. */
export function pointAt(ring: Ring, feet: number): LonLat {
  const at = ((feet % ring.length_ft) + ring.length_ft) % ring.length_ft;
  let side = ring.corner_ft.length - 1;
  while (side > 0 && (ring.corner_ft[side] ?? 0) > at) side -= 1;
  const from = ring.corner_ft[side] ?? 0;
  const to = ring.corner_ft[side + 1] ?? ring.length_ft;
  const start = ring.corners[side];
  const end = ring.corners[(side + 1) % ring.corners.length];
  if (!start || !end) throw new Error('a ring without corners');
  const share = to > from ? Math.min(1, (at - from) / (to - from)) : 0;
  return [start[0] + share * (end[0] - start[0]), start[1] + share * (end[1] - start[1])];
}

/** The line from one place to another, clockwise, with every corner it passes. */
export function lineBetween(ring: Ring, from: number, to: number): LonLat[] {
  const length = to - from;
  const passed = ring.corner_ft
    .map((corner) => (((corner - from) % ring.length_ft) + ring.length_ft) % ring.length_ft)
    .filter((ahead) => ahead > 0.05 && ahead < length - 0.05)
    .sort((a, b) => a - b);
  return [0, ...passed, length].map((ahead) => pointAt(ring, from + ahead));
}

/** Between two places on a ring there are two ways round. A run takes the shorter one. */
export function shorterWay(one: number, other: number, length: number): [number, number] {
  const ahead = (((other - one) % length) + length) % length;
  return ahead <= length / 2 ? [one, other] : [other, one];
}

/** The nearest place on any ring: which ring, how far along it, and how far away on the screen. */
export function nearest(
  rings: Ring[],
  project: (place: LonLat) => Spot,
  spot: Spot,
): { ring: number; feet: number; away: number } | null {
  let best: { ring: number; feet: number; away: number } | null = null;
  rings.forEach((ring, number) => {
    const corners = ring.corners.map(project);
    corners.forEach((start, side) => {
      const end = corners[(side + 1) % corners.length];
      if (!end) return;
      const [dx, dy] = [end[0] - start[0], end[1] - start[1]];
      const size = dx * dx + dy * dy;
      const along = size ? ((spot[0] - start[0]) * dx + (spot[1] - start[1]) * dy) / size : 0;
      const share = Math.min(1, Math.max(0, along));
      const away = Math.hypot(spot[0] - start[0] - share * dx, spot[1] - start[1] - share * dy);
      if (best && away >= best.away) return;
      const from = ring.corner_ft[side] ?? 0;
      const to = ring.corner_ft[side + 1] ?? ring.length_ft;
      best = { ring: number, feet: from + share * (to - from), away };
    });
  });
  return best;
}

/** Follows a line on the screen: the spot a distance along it, and the direction off the site there. */
export function follow(line: Spot[], outward: 1 | -1): (at: number) => { spot: Spot; off: Spot } {
  const along = [0];
  line.forEach((spot, index) => {
    const before = line[index - 1];
    if (before) along.push((along.at(-1) ?? 0) + Math.hypot(spot[0] - before[0], spot[1] - before[1]));
  });
  return (at) => {
    let side = 0;
    while (side < line.length - 2 && (along[side + 1] ?? 0) < at) side += 1;
    const start = line[side] ?? [0, 0];
    const end = line[side + 1] ?? start;
    const [dx, dy] = [end[0] - start[0], end[1] - start[1]];
    const size = Math.hypot(dx, dy) || 1;
    const share = (at - (along[side] ?? 0)) / size;
    // The screen counts downward, so the left hand of a clockwise line, which is off the site, is (dy, -dx).
    return {
      spot: [start[0] + share * dx, start[1] + share * dy],
      off: [(dy / size) * outward, (-dx / size) * outward],
    };
  };
}

export const lengthOf = (line: Spot[]): number =>
  line.reduce((sum, spot, index) => {
    const before = line[index - 1];
    return before ? sum + Math.hypot(spot[0] - before[0], spot[1] - before[1]) : 0;
  }, 0);

export const pathOf = (line: Spot[], closed = false): string =>
  line.length
    ? `M${line.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}${closed ? 'Z' : ''}`
    : '';

export const inside = (ring: Spot[], [x, y]: Spot): boolean =>
  ring.reduce((within, [ax, ay], index) => {
    const [bx, by] = ring[(index + 1) % ring.length] ?? [0, 0];
    return ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax ? !within : within;
  }, false);
