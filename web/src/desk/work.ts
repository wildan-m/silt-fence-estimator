/** What is on the desk while a plan is edited: the stored version, the steps since, and what is selected. */

import type { History } from './history';
import { begin, redo, step, undo } from './history';
import { identify, samePlan, type Outcome, type Piece } from './plan';
import type { Finding, Ring, SavedPlan, Stretch } from './types';

export interface Work {
  stored: SavedPlan;
  history: History<Piece[]>;
  /** The plan as it looks while a handle is being dragged. It becomes one step when the handle is let go. */
  draft: Piece[] | null;
  selected: number | null;
  /** Why the last thing could not be done. */
  refused: string | null;
}

export type Action =
  | { do: 'edit'; outcome: Outcome }
  | { do: 'drag'; outcome: Outcome; done: boolean }
  | { do: 'select'; id: number | null }
  | { do: 'undo' }
  | { do: 'redo' }
  | { do: 'stored'; plan: SavedPlan }
  | { do: 'open'; plan: SavedPlan };

export const open = (stored: SavedPlan): Work => ({
  stored,
  history: begin(identify(stored.stretches)),
  draft: null,
  selected: null,
  refused: null,
});

export const onScreen = (work: Work): Piece[] => work.draft ?? work.history.now;
export const isChanged = (work: Work): boolean => !samePlan(work.history.now, work.stored.stretches);

export function work(before: Work, action: Action): Work {
  switch (action.do) {
    case 'edit':
      if ('refused' in action.outcome) return { ...before, draft: null, refused: action.outcome.refused };
      return {
        ...before,
        history: samePlan(action.outcome.plan, before.history.now)
          ? before.history
          : step(before.history, action.outcome.plan),
        draft: null,
        selected: action.outcome.id,
        refused: null,
      };
    case 'drag':
      if ('refused' in action.outcome) return before;
      if (action.done) return work(before, { do: 'edit', outcome: action.outcome });
      return { ...before, draft: action.outcome.plan, refused: null };
    case 'select':
      return { ...before, selected: action.id, refused: null };
    case 'undo':
      return { ...before, history: undo(before.history), draft: null, refused: null };
    case 'redo':
      return { ...before, history: redo(before.history), draft: null, refused: null };
    case 'stored':
      return { ...before, stored: action.plan };
    case 'open':
      return open(action.plan);
  }
}

/** What the tool had measured under a piece, the longest first. An edited piece can lie on several findings. */
export function measuredUnder(
  piece: Stretch,
  findings: Finding[],
  rings: Ring[],
): { finding: Finding; feet: number }[] {
  const length = rings[piece.ring]?.length_ft ?? 0;
  return findings
    .filter((finding) => finding.ring === piece.ring)
    .map((finding) => {
      const shared = [-length, 0, length].map(
        (turn) =>
          Math.min(piece.to_ft, finding.to_ft + turn) - Math.max(piece.from_ft, finding.from_ft + turn),
      );
      return { finding, feet: shared.reduce((sum, feet) => sum + Math.max(0, feet), 0) };
    })
    .filter(({ feet }) => feet > 0.05)
    .sort((a, b) => b.feet - a.feet);
}
