import { describe, expect, it } from 'vitest';

import { asPolygon, asText, cornersOf, liesOn, readCorners, sizeOf } from './outline';
import type { LonLat } from './types';

const PAD: LonLat[] = [
  [-83.280529, 33.720662],
  [-83.279288, 33.720787],
  [-83.278878, 33.719865],
  [-83.279634, 33.719263],
  [-83.280667, 33.71952],
];

describe('an outline while it is drawn', () => {
  it('has the size the server works out for it', () => {
    // pyproj.Geod(ellps="WGS84").polygon_area_perimeter on the same five corners says
    // 5.089709 acres and 1,801.0387 ft.
    const { acres, feet } = sizeOf([PAD]);
    expect(acres).toBeCloseTo(5.089709, 4);
    expect(feet).toBeCloseTo(1801.0387, 2);
  });

  it('is smaller by its hole, and has the line around that to walk as well', () => {
    const hole: LonLat[] = [
      [-83.28, 33.72],
      [-83.2797, 33.72],
      [-83.2797, 33.7203],
      [-83.28, 33.7203],
    ];
    const { acres, feet } = sizeOf([PAD, hole]); // pyproj again, the two rings one by one
    expect(acres).toBeCloseTo(4.861074, 4);
    expect(feet).toBeCloseTo(2201.834, 2);
  });

  it('is on a piece of ground as soon as one corner is', () => {
    const ground = (west: number): LonLat[] => [
      [west, 33.73],
      [west + 0.01, 33.73],
      [west + 0.01, 33.71],
      [west, 33.71],
    ];
    expect(liesOn(PAD, ground(-83.285))).toBe(true);
    expect(liesOn(PAD, ground(-83.2792))).toBe(true);
    expect(liesOn(PAD, ground(-83.27))).toBe(false);
  });

  it('does not mind which way round it is drawn', () => {
    expect(sizeOf([[...PAD].reverse()]).acres).toBeCloseTo(sizeOf([PAD]).acres, 9);
  });

  it('has no size yet with one corner or none', () => {
    expect(sizeOf([[]])).toEqual({ acres: 0, feet: 0 });
    expect(sizeOf([PAD.slice(0, 1)])).toEqual({ acres: 0, feet: 0 });
  });

  it('comes back from its own text', () => {
    expect(readCorners(asText(PAD))).toEqual({ corners: PAD });
  });

  it.each([
    ['33.72, -83.28\n33.73 -83.28\n\n33.73;-83.27', 3],
    ['', 0],
  ])('reads corners with commas, blanks or semicolons', (typed, many) => {
    const read = readCorners(typed);
    expect('corners' in read && read.corners.length).toBe(many);
  });

  it('names the line it cannot read', () => {
    expect(readCorners('33.72, -83.28\n33.73')).toEqual({ line: 2 });
    expect(readCorners('north, west')).toEqual({ line: 1 });
  });

  it('is sent closed and read back open', () => {
    const polygon = asPolygon(PAD);
    expect(polygon.coordinates[0]).toHaveLength(6);
    expect(cornersOf(polygon)).toEqual(PAD);
    expect(cornersOf(null)).toEqual([]);
  });
});
