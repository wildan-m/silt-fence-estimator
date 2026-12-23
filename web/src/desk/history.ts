/** Undo and redo, as plain values. */

export interface History<T> {
  past: T[];
  now: T;
  future: T[];
}

const MOST_STEPS = 200;

export const begin = <T>(now: T): History<T> => ({ past: [], now, future: [] });

export const step = <T>(history: History<T>, now: T): History<T> => ({
  past: [...history.past, history.now].slice(-MOST_STEPS),
  now,
  future: [],
});

export function undo<T>(history: History<T>): History<T> {
  const now = history.past.at(-1);
  return now === undefined
    ? history
    : { past: history.past.slice(0, -1), now, future: [history.now, ...history.future] };
}

export function redo<T>(history: History<T>): History<T> {
  const [now, ...future] = history.future;
  return now === undefined ? history : { past: [...history.past, history.now], now, future };
}
