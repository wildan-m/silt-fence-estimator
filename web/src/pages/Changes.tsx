/** Who changed what: every version of the plan, back to what the tool measured. */

import { count, dateAndTime, station } from '../desk/format';
import { sayDecision } from '../desk/plan';
import type { Change, Ring, SavedPlan } from '../desk/types';

const TYPES: Record<string, string> = {
  standard: 'silt fence',
  wire: 'wire-backed',
  super: 'super silt fence',
};

function say(change: Change, rings: Ring[]): string {
  const length = rings[change.ring]?.length_ft ?? 1;
  const hole = change.ring ? ` on hole ${change.ring}` : '';
  const from = station(change.from_ft % length);
  const to = station(change.to_ft % length);
  switch (change.what) {
    case 'cut':
      return `Split at ${from}${hole}`;
    case 'join':
      return `Joined at ${from}${hole}`;
    case 'type':
      return `${from} to ${to}${hole}: ${TYPES[change.before] ?? ''} to ${TYPES[change.after] ?? ''}`;
    case 'decision':
      return `${from} to ${to}${hole}: ${sayDecision(change.before)} to ${sayDecision(change.after)}, ${count(change.to_ft - change.from_ft)} ft`;
  }
}

export function Changes({ history, rings }: { history: SavedPlan[]; rings: Ring[] }) {
  return (
    <ol className="changes">
      {history.map((plan, index) => {
        const by = plan.totals.fence_ft - (history[index + 1]?.totals.fence_ft ?? plan.totals.fence_ft);
        return (
          <li key={plan.version}>
            <div className="change-head">
              <strong>{plan.version === 1 ? 'Measured by the tool' : `Version ${plan.version}`}</strong>
              <span>
                {plan.version === 1 ? `started by ${plan.saved_by}` : plan.saved_by},{' '}
                {dateAndTime(plan.saved_at)}
              </span>
              <span className="change-feet">
                {count(plan.totals.fence_ft)} ft
                {by !== 0 && ` (${by > 0 ? '+' : '-'}${count(Math.abs(by))})`}
              </span>
            </div>
            {plan.changes.length > 0 && (
              <ul>
                {plan.changes.map((change) => (
                  <li key={`${change.what}-${change.ring}-${change.from_ft}`}>{say(change, rings)}</li>
                ))}
              </ul>
            )}
          </li>
        );
      })}
    </ol>
  );
}
