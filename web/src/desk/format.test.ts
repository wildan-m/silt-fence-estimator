import { describe, expect, it, vi } from 'vitest';

import {
  acres,
  dateAndTime,
  longDate,
  parseCents,
  parseStation,
  parseWhole,
  shortDate,
  station,
} from './format';

describe('dates', () => {
  it('shows a moment in the time of the office, wherever the browser is', () => {
    vi.setSystemTime('2026-12-24T03:00:00Z');
    expect(dateAndTime('2026-12-24T02:30:00+00:00')).toBe('Dec 23, 9:30 PM');
    expect(dateAndTime('2025-12-31T17:05:00+00:00')).toBe('Dec 31, 2025, 12:05 PM');
    vi.useRealTimers();
  });

  it('leaves a bare date on its own day', () => {
    expect(longDate('2027-01-08')).toBe('Jan 8, 2027');
    expect(shortDate('2019-03-01')).toBe('Mar 1, 2019');
  });
});

describe('stations', () => {
  it('writes feet the way a surveyor does', () => {
    expect([0, 5, 99.6, 325.4, 1_250].map(station)).toEqual(['0+00', '0+05', '1+00', '3+25', '12+50']);
  });

  it.each([
    ['3+25', 325],
    ['3+25.5', 325.5],
    [' 1,325 ft ', 1325],
    ["40'", 40],
    ['0', 0],
  ])('reads %s', (typed, feet) => expect(parseStation(typed)).toBe(feet));

  it.each(['', '3+2', '-5', 'ten', '3+250', '1e3'])('refuses "%s"', (typed) =>
    expect(parseStation(typed)).toBeNull(),
  );
});

it('writes an area in acres, and a little of it not as none', () => {
  expect([0, 217, 218, 10_890, 196_020].map(acres)).toEqual([
    '0.00 acre',
    'under 0.01 acre',
    '0.01 acre',
    '0.25 acre',
    '4.50 acres',
  ]);
});

describe('money and counts as they are typed', () => {
  it.each([
    ['3.65', 365],
    ['$3.65', 365],
    ['1,200', 120_000],
    ['0.5', 50],
    [' 100,000.00 ', 10_000_000],
  ])('reads %s', (typed, cents) => expect(parseCents(typed)).toBe(cents));

  it.each(['', '3.655', '-1', 'free', '100000.01', '1.2.3'])('refuses "%s" as a price', (typed) =>
    expect(parseCents(typed)).toBeNull(),
  );

  it('takes whole numbers within their limits, and nothing else', () => {
    expect(['0', ' 12 ', '200'].map((typed) => parseWhole(typed, 0, 200))).toEqual([0, 12, 200]);
    for (const typed of ['201', '-1', '1.5', '', 'x', '1e2']) expect(parseWhole(typed, 0, 200)).toBeNull();
    expect(parseWhole('0', 1, 180)).toBeNull();
  });
});
