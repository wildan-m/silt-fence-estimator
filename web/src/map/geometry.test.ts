import { describe, expect, it } from 'vitest';

import type { LonLat, Ring } from '../desk/types';
import { placeFlags, type Wanted } from './flags';
import { follow, inside, lengthOf, lineBetween, nearest, pointAt, shorterWay, type Spot } from './geometry';

/** A square of 100 ft sides, clockwise from its north-west corner, on a made-up ground of one degree a foot. */
const square: Ring = {
  length_ft: 400,
  corners: [
    [0, 100],
    [100, 100],
    [100, 0],
    [0, 0],
  ],
  corner_ft: [0, 100, 200, 300],
};
const onScreen = ([lon, lat]: LonLat): Spot => [lon * 2, 200 - lat * 2];

describe('places along a ring', () => {
  it('are joined the shorter way round, whichever is clicked first', () => {
    expect(shorterWay(50, 120, 400)).toEqual([50, 120]);
    expect(shorterWay(120, 50, 400)).toEqual([50, 120]);
    expect(shorterWay(30, 380, 400)).toEqual([380, 30]);
    expect(shorterWay(380, 30, 400)).toEqual([380, 30]);
  });

  it('are counted clockwise from the first corner, as often round as you like', () => {
    expect(pointAt(square, 50)).toEqual([50, 100]);
    expect(pointAt(square, 150)).toEqual([100, 50]);
    expect(pointAt(square, 350)).toEqual([0, 50]);
    expect(pointAt(square, 750)).toEqual([0, 50]);
    expect(pointAt(square, -50)).toEqual([0, 50]);
  });

  it('carry every corner between two of them', () => {
    expect(lineBetween(square, 350, 520)).toEqual([
      [0, 50],
      [0, 100],
      [100, 100],
      [100, 80],
    ]);
    expect(lineBetween(square, 0, 400)).toHaveLength(5);
  });

  it('are found again from a spot on the screen', () => {
    const found = nearest([square], onScreen, [206, 100]);
    expect(found).toEqual({ ring: 0, feet: 150, away: 6 });
    const near = nearest([square], onScreen, onScreen(pointAt(square, 317.4)));
    expect(near?.feet).toBeCloseTo(317.4, 6);
  });

  it('know which way leads off the site', () => {
    const line = lineBetween(square, 0, 200).map(onScreen);
    expect(follow(line, 1)(50).off).toEqual([0, -1]);
    expect(follow(line, 1)(300).off).toEqual([1, -0]);
    expect(follow(line, -1)(50).off).toEqual([-0, 1]);
    expect(lengthOf(line)).toBe(400);
    expect(inside(square.corners.map(onScreen), [100, 100])).toBe(true);
    expect(inside(square.corners.map(onScreen), [100, -1])).toBe(false);
  });
});

describe('flags', () => {
  const ring = square.corners.map(onScreen);
  const wanted = (id: number, from: number, to: number, always = false): Wanted => ({
    id,
    line: lineBetween(square, from, to).map(onScreen),
    ring,
    isHole: false,
    number: String(id),
    words: `${to - from}'`,
    always,
  });

  it('stand inside the site, off the hachures, along the longest side', () => {
    const [flag] = placeFlags([wanted(1, 10, 120)]);
    expect(flag?.words).toBe("110'");
    expect(flag?.turned).toBe(0);
    expect(inside(ring, flag?.spot ?? [0, 0])).toBe(true);
  });

  it('are read from the left or from below, never upside down', () => {
    const turned = [wanted(1, 10, 90), wanted(2, 110, 190), wanted(3, 210, 290), wanted(4, 310, 390)];
    for (const flag of placeFlags(turned)) expect(Math.abs(flag.turned)).toBeLessThanOrEqual(90);
    expect(placeFlags(turned)).toHaveLength(4);
  });

  it('keep off one another, and a selected one is always there', () => {
    const crowd = Array.from({ length: 24 }, (_, index) => wanted(index + 1, index * 4, index * 4 + 4));
    const flags = placeFlags(crowd);
    expect(flags.length).toBeLessThan(24);
    for (const one of flags)
      for (const other of flags)
        if (one !== other && one.turned === 0 && other.turned === 0) {
          const [dx, dy] = [Math.abs(one.spot[0] - other.spot[0]), Math.abs(one.spot[1] - other.spot[1])];
          expect(dx >= (one.wide + other.wide) / 2 || dy >= 21).toBe(true);
        }
    crowd[12] = wanted(13, 48, 52, true);
    expect(placeFlags(crowd).find((flag) => flag.id === 13)?.words).toBe("4'");
  });
});
