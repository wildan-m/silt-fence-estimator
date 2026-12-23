/** Figures and dates the way the office writes them. */

import { TIME_ZONE } from './business';

const whole = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });

/** Whole feet, halves up, the same rule as the server's. */
export const wholeFeet = (feet: number): number => Math.floor(feet + 0.5);
export const count = (value: number): string => whole.format(value);
export const dollars = (cents: number): string => money.format(cents / 100);
/** 0.25 acre, 1.02 acres, and never 0.00 for a little that is there. */
export function acres(sqft: number): string {
  const size = (sqft / 43_560).toFixed(2);
  if (sqft > 0 && size === '0.00') return 'under 0.01 acre';
  return `${size} ${Number(size) > 1 ? 'acres' : 'acre'}`;
}
/** Keeps a unit on the line of its number. */
export const held = (words: string): string => words.replace(/(\d) (?=%|ft|acre)/g, '$1\u00a0');

/** Survey notation: 325.4 ft from the start is 3+25. */
export function station(feet: number): string {
  const rounded = wholeFeet(feet);
  return `${Math.floor(rounded / 100)}+${String(rounded % 100).padStart(2, '0')}`;
}

/** Reads 3+25, 3+25.5, 325, 1,325 or 325 ft. Anything else is null. */
export function parseStation(text: string): number | null {
  const plain = text
    .trim()
    .replace(/\s*(ft|feet|')$/i, '')
    .replaceAll(',', '');
  const notation = /^(\d+)\+(\d{2}(?:\.\d+)?)$/.exec(plain);
  if (notation) return Number(notation[1]) * 100 + Number(notation[2]);
  return /^\d+(\.\d+)?$/.test(plain) ? Number(plain) : null;
}

/** A whole number within its limits, or null. */
export function parseWhole(typed: string, least: number, most: number): number | null {
  const value = /^\d{1,7}$/.test(typed.trim()) ? Number(typed) : -1;
  return value >= least && value <= most ? value : null;
}
export const between = (least: number, most: number): string =>
  `A whole number from ${count(least)} to ${count(most)}`;

const MOST_DOLLARS = 100_000;

/** 3.65, $3.65 or 1,200 as whole cents. Fractions of a cent are refused, not rounded away. */
export function parseCents(typed: string): number | null {
  const plain = typed.trim().replace(/^\$/, '').replaceAll(',', '');
  const parts = /^(\d{1,6})(?:\.(\d{1,2}))?$/.exec(plain);
  const cents = parts ? Number(parts[1]) * 100 + Number((parts[2] ?? '').padEnd(2, '0')) : null;
  return cents !== null && cents <= MOST_DOLLARS * 100 ? cents : null;
}

const form = (parts: Intl.DateTimeFormatOptions, timeZone: string) =>
  new Intl.DateTimeFormat('en-US', { ...parts, timeZone });
const DAY = { month: 'short', day: 'numeric' } as const;
const FULL_DAY = { ...DAY, year: 'numeric' } as const;
const clock = form({ hour: 'numeric', minute: '2-digit' }, TIME_ZONE);
const year = form({ year: 'numeric' }, TIME_ZONE);

/** Takes a moment, or a bare date such as 2026-12-24, which is that day everywhere. The present year is left out. */
export function shortDate(iso: string): string {
  const bare = iso.length === 10;
  const moment = new Date(bare ? `${iso}T12:00:00Z` : iso);
  const parts = year.format(moment) === year.format(new Date()) ? DAY : FULL_DAY;
  return form(parts, bare ? 'UTC' : TIME_ZONE).format(moment);
}

export const longDate = (iso: string): string => form(FULL_DAY, 'UTC').format(new Date(`${iso}T12:00:00Z`));
export const dateAndTime = (iso: string): string => `${shortDate(iso)}, ${clock.format(new Date(iso))}`;

export const plural = (number: number, one: string, many = `${one}s`): string =>
  `${count(number)} ${number === 1 ? one : many}`;
