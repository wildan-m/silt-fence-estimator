/** Loading something for a screen: what came, what went wrong, and a way to ask again. */

import { useCallback, useEffect, useEffectEvent, useState } from 'react';

import { Refusal } from './api';
import { NAME } from './business';

export const asRefusal = (fault: unknown): Refusal =>
  fault instanceof Refusal
    ? fault
    : new Refusal(0, 'fault', fault instanceof Error ? fault.message : String(fault), {});

export interface Loaded<T> {
  data: T | null;
  refusal: Refusal | null;
  reload: () => void;
}

/** `key` says what is being loaded: a new key starts over, the same key keeps what is on screen while asking again. */
export function useLoad<T>(key: string, load: () => Promise<T>): Loaded<T> {
  const [turn, setTurn] = useState(0);
  const [state, setState] = useState<{ key: string; data: T | null; refusal: Refusal | null }>({
    key,
    data: null,
    refusal: null,
  });
  const start = useEffectEvent(load);
  useEffect(() => {
    let wanted = true;
    start().then(
      (data) => wanted && setState({ key, data, refusal: null }),
      (fault: unknown) => {
        if (!wanted) return;
        const refusal = asRefusal(fault);
        if (refusal.code === 'sign_in') {
          const back = window.location.pathname + window.location.search;
          window.location.assign(`/sign-in?next=${encodeURIComponent(back)}`);
          return;
        }
        setState((before) => ({ key, data: before.key === key ? before.data : null, refusal }));
      },
    );
    return () => {
      wanted = false;
    };
  }, [key, turn]);
  const reload = useCallback(() => setTurn((before) => before + 1), []);
  const current = state.key === key ? state : { data: null, refusal: null };
  return { data: current.data, refusal: current.refusal, reload };
}

export function usePageTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} - ${NAME}`;
  }, [title]);
}
