import { describe, expect, it } from 'vitest';

import { parseStation, station } from './format';
import { begin, redo, step, undo } from './history';
import {
  addRun,
  asMeasured,
  at,
  bare,
  decide,
  drainsTo,
  feetOf,
  identify,
  join,
  moveEnd,
  neighbors,
  nextUndecided,
  reach,
  samePlan,
  setType,
  split,
  totals,
  type Outcome,
  type Piece,
} from './plan';
import type { Decision, Ring, Stretch } from './types';

const ring = (length_ft: number): Ring => ({ length_ft, corners: [], corner_ft: [] });
const RINGS = [ring(400), ring(100.3)];
const stretch = (number: number, from_ft: number, to_ft: number, decision: Decision): Stretch => ({
  ring: number,
  from_ft,
  to_ft,
  decision,
  fence_type: 'standard',
});
const start = (): Piece[] =>
  identify([
    stretch(0, 50, 150, 'fence'),
    stretch(0, 150, 180, 'undecided'),
    stretch(0, 180, 300, 'none'),
    stretch(0, 300, 450, 'fence'),
    stretch(1, 0, 100.3, 'none'),
  ]);
const id = (plan: Piece[], index: number): number => plan[index]?.id ?? -1;
const done = (outcome: Outcome): Piece[] => {
  if ('refused' in outcome) throw new Error(outcome.refused);
  return outcome.plan;
};
const refusal = (outcome: Outcome): string => ('refused' in outcome ? outcome.refused : 'it was not refused');
const spans = (plan: Piece[]): string[] =>
  plan.map((piece) => `${piece.ring}: ${piece.from_ft} to ${piece.to_ft} ${piece.decision}`);

/** The rule the server checks: every ring covered once, end to end, nothing under a foot. */
function whole(plan: Piece[], rings: Ring[]): void {
  rings.forEach((line, number) => {
    const here = plan.filter((piece) => piece.ring === number);
    expect(here.length).toBeGreaterThan(0);
    here.forEach((piece, index) => {
      const next = here[(index + 1) % here.length] ?? piece;
      const begins = next.from_ft + (index === here.length - 1 ? line.length_ft : 0);
      expect(Math.abs(piece.to_ft - begins)).toBeLessThan(0.05);
      expect(piece.from_ft).toBeGreaterThanOrEqual(0);
      expect(piece.from_ft).toBeLessThan(line.length_ft);
      expect(feetOf(piece)).toBeGreaterThanOrEqual(1);
    });
  });
}

describe('totals', () => {
  it('add up the listed whole feet', () => {
    expect(totals(start())).toEqual({
      fence_ft: 250,
      undecided_ft: 30,
      none_ft: 220,
      runs: 2,
      undecided_stretches: 1,
    });
  });
});

describe('deciding', () => {
  it('moves feet from undecided to fence and to nowhere else', () => {
    const plan = start();
    const after = totals(done(decide(plan, RINGS, id(plan, 1), 'fence')));
    expect(after).toMatchObject({ fence_ft: 280, undecided_ft: 0, none_ft: 220, runs: 3 });
  });

  it('joins no fence with the no fence beside it', () => {
    const plan = start();
    const outcome = decide(plan, RINGS, id(plan, 1), 'none');
    expect(spans(done(outcome))[1]).toBe('0: 150 to 300 none');
    expect('id' in outcome && done(outcome).some((piece) => piece.id === outcome.id)).toBe(true);
  });

  it('keeps the type of fence with the run', () => {
    const plan = start();
    expect(done(setType(plan, id(plan, 0), 'wire'))[0]?.fence_type).toBe('wire');
  });
});

describe('moving an end', () => {
  it('gives the neighbor what the run loses', () => {
    const plan = start();
    const moved = done(moveEnd(plan, RINGS, id(plan, 0), 'to', 120, 'refuse'));
    expect(spans(moved).slice(0, 2)).toEqual(['0: 50 to 120 fence', '0: 120 to 180 undecided']);
  });

  it('runs over the first corner, typed either way', () => {
    const plan = start();
    for (const typed of [20, 420]) {
      const moved = done(moveEnd(plan, RINGS, id(plan, 3), 'to', typed, 'refuse'));
      expect(spans(moved)).toContain('0: 300 to 420 fence');
      expect(spans(moved)).toContain('0: 20 to 150 fence');
    }
    const back = done(moveEnd(plan, RINGS, id(plan, 0), 'from', 390, 'refuse'));
    expect(spans(back)).toContain('0: 390 to 550 fence');
    expect(spans(back)).toContain('0: 300 to 390 fence');
  });

  it('does not swallow a neighbor, and says what is in the way', () => {
    const plan = start();
    expect(refusal(moveEnd(plan, RINGS, id(plan, 0), 'to', 200, 'refuse'))).toBe(
      '2+00 is out of reach: this end can go from 0+51 to 1+79. Past that is an undecided stretch of 30 ft. Join it first.',
    );
    const stopped = done(moveEnd(plan, RINGS, id(plan, 0), 'to', 200, 'stop'));
    expect(spans(stopped).slice(0, 2)).toEqual(['0: 50 to 179 fence', '0: 179 to 180 undecided']);
  });

  it('knows how far each end can go', () => {
    const plan = start();
    expect(reach(plan, id(plan, 0))).toEqual({ from: [-99, 149], to: [51, 179] });
    expect(reach(plan, id(plan, 4))).toBeNull();
    expect(refusal(moveEnd(plan, RINGS, id(plan, 4), 'to', 50, 'refuse'))).toContain('all the way round');
  });
});

describe('splitting and joining', () => {
  it('come back to the same plan', () => {
    const plan = start();
    const outcome = split(plan, RINGS, id(plan, 0), 90);
    expect(spans(done(outcome)).slice(0, 2)).toEqual(['0: 50 to 90 fence', '0: 90 to 150 fence']);
    const joined = join(done(outcome), RINGS, 'id' in outcome ? outcome.id : -1, 'before');
    expect(samePlan(done(joined), plan)).toBe(true);
  });

  it('split past the first corner', () => {
    const plan = start();
    const cut = done(split(plan, RINGS, id(plan, 3), 25));
    expect(spans(cut)[0]).toBe('0: 25 to 50 fence');
    expect(spans(cut)).toContain('0: 300 to 425 fence');
  });

  it('refuse a place outside the run', () => {
    const plan = start();
    expect(refusal(split(plan, RINGS, id(plan, 0), 150))).toBe(
      '1+50 is not inside this stretch. It runs from 0+50 to 1+50.',
    );
  });

  it('give the joined piece the answer of the selected one', () => {
    const plan = start();
    expect(spans(done(join(plan, RINGS, id(plan, 0), 'after')))[0]).toBe('0: 50 to 180 fence');
    expect(spans(done(join(plan, RINGS, id(plan, 1), 'before')))[0]).toBe('0: 50 to 180 undecided');
    expect(refusal(join(plan, RINGS, id(plan, 4), 'after'))).toBe('There is nothing to join it with.');
  });
});

describe('adding a run', () => {
  it('cuts it out of the ground without fence', () => {
    const plan = done(addRun(start(), RINGS, 0, 200, 250));
    expect(spans(plan).slice(1, 6)).toEqual([
      '0: 150 to 180 undecided',
      '0: 180 to 200 none',
      '0: 200 to 250 fence',
      '0: 250 to 300 none',
      '0: 300 to 450 fence',
    ]);
  });

  it('works on a ring in one piece, over its first corner', () => {
    const plan = done(addRun(start(), RINGS, 1, 90, 10));
    expect(spans(plan).slice(-2)).toEqual(['1: 10 to 90 none', '1: 90 to 110.3 fence']);
  });

  it('can settle an undecided stretch and take in the ground beside it', () => {
    const plan = done(addRun(start(), RINGS, 0, 150, 200));
    expect(spans(plan).slice(0, 3)).toEqual([
      '0: 50 to 150 fence',
      '0: 150 to 200 fence',
      '0: 200 to 300 none',
    ]);
  });

  it('refuses to lie on another run, past the end, or to be nothing', () => {
    expect(refusal(addRun(start(), RINGS, 0, 140, 200))).toBe('There is fence already from 0+50 to 1+50.');
    expect(refusal(addRun(start(), RINGS, 0, 290, 20))).toBe('There is fence already from 3+00 to 0+50.');
    expect(refusal(addRun(start(), RINGS, 0, 200, 500))).toBe(
      'This line is 4+00 long. Both ends have to be on it.',
    );
    expect(refusal(addRun(start(), RINGS, 0, 200, 200))).toBe('A run needs at least 1 ft.');
    expect(refusal(addRun(start(), RINGS, 0, 180.5, 200))).toContain('less than a foot');
  });
});

describe('any order of edits', () => {
  it('leaves every ring covered, and undo goes all the way back', () => {
    let seed = 7;
    const random = (below: number): number => {
      seed = (seed * 48271) % 2147483647;
      return seed % below;
    };
    const first = start();
    let history = begin(first);
    let steps = 0;
    for (let turn = 0; turn < 3000; turn++) {
      const plan = history.now;
      const piece = plan[random(plan.length)];
      if (!piece) continue;
      const length = RINGS[piece.ring]?.length_ft ?? 1;
      const feet = random(Math.round(length * 10)) / 10;
      const outcomes: (() => Outcome)[] = [
        () => decide(plan, RINGS, piece.id, (['fence', 'none', 'undecided'] as const)[random(3)] ?? 'none'),
        () => moveEnd(plan, RINGS, piece.id, random(2) ? 'from' : 'to', feet, random(2) ? 'refuse' : 'stop'),
        () => split(plan, RINGS, piece.id, feet),
        () => join(plan, RINGS, piece.id, random(2) ? 'before' : 'after'),
        () => addRun(plan, RINGS, piece.ring, feet, random(Math.round(length * 10)) / 10),
        () => setType(plan, piece.id, random(2) ? 'wire' : 'super'),
      ];
      const outcome = outcomes[random(outcomes.length)]?.();
      if (!outcome || 'refused' in outcome) continue;
      whole(outcome.plan, RINGS);
      expect(outcome.plan.some((candidate) => candidate.id === outcome.id)).toBe(true);
      expect(new Set(outcome.plan.map((candidate) => candidate.id)).size).toBe(outcome.plan.length);
      const sums = totals(outcome.plan);
      const listed = sums.fence_ft + sums.undecided_ft + sums.none_ft;
      expect(Math.abs(listed - 500.3)).toBeLessThanOrEqual(outcome.plan.length / 2 + 1);
      history = step(history, outcome.plan);
      steps += 1;
    }
    expect(steps).toBeGreaterThan(500);
    const last = history.now;
    for (let turn = 0; turn < 200; turn++) history = undo(history);
    expect(undo(history)).toBe(history);
    for (let turn = 0; turn < 200; turn++) history = redo(history);
    expect(history.now).toBe(last);
    expect(redo(history)).toBe(history);
  });

  it('a new edit after an undo drops what was undone', () => {
    const history = step(undo(step(begin('a'), 'b')), 'c');
    expect(history).toEqual({ past: ['a'], now: 'c', future: [] });
  });
});

describe('places', () => {
  it('are found on both sides of the first corner', () => {
    const plan = start();
    expect(at(plan, RINGS, 0, 10)?.id).toBe(id(plan, 3));
    expect(at(plan, RINGS, 0, 399)?.id).toBe(id(plan, 3));
    expect(at(plan, RINGS, 0, 160)?.id).toBe(id(plan, 1));
    expect(neighbors(plan, id(plan, 0))?.before.id).toBe(id(plan, 3));
  });

  it('are read however an estimator types them', () => {
    expect(['3+25', '325', ' 325 ft', '3+25.5', "1,325'"].map(parseStation)).toEqual([
      325, 325, 325, 325.5, 1325,
    ]);
    expect(['', '3+2', 'x', '-5', '3+25+1'].map(parseStation)).toEqual([null, null, null, null, null]);
    expect([0, 7.4, 325.5, 1099.6].map(station)).toEqual(['0+00', '0+07', '3+26', '11+00']);
  });
});

describe('what drains to a run', () => {
  const drains = [{ step_ft: 10, sqft: [100, 200, 300, 400] }];

  it('is the sum of its steps, with a share of the ones it cuts', () => {
    expect(drainsTo(stretch(0, 5, 20, 'fence'), drains)).toBe(250);
    expect(drainsTo(stretch(0, 30, 50, 'fence'), drains)).toBe(500);
    expect(drainsTo(stretch(0, 0, 40, 'fence'), drains)).toBe(1000);
  });

  it('is never less than nothing', () => {
    expect(drainsTo(stretch(0, 0, 10, 'fence'), [{ step_ft: 10, sqft: [-50, 0] }])).toBe(0);
  });
});

it('leaves the numbers of pieces out of what is saved', () => {
  expect(bare(start())[0]).toEqual(stretch(0, 50, 150, 'fence'));
});

describe('what the panel says about a plan', () => {
  it('calls it measured only while every stretch is where the tool put it', () => {
    const plan = start();
    const findings = bare(plan);
    expect(asMeasured(plan, findings)).toBe(true);
    expect(asMeasured(done(setType(plan, id(plan, 0), 'wire')), findings)).toBe(true);

    // The same feet in another place: one run is ten feet shorter, another ten feet longer.
    const shorter = done(moveEnd(plan, RINGS, id(plan, 0), 'to', 140, 'refuse'));
    const moved = done(moveEnd(shorter, RINGS, id(shorter, 3), 'from', 290, 'refuse'));
    expect(totals(moved).fence_ft).toBe(totals(plan).fence_ft);
    expect(asMeasured(moved, findings)).toBe(false);
  });

  it('goes on to the next undecided stretch, and round to the first after the last', () => {
    const plan = identify([
      stretch(0, 0, 100, 'undecided'),
      stretch(0, 100, 200, 'fence'),
      stretch(0, 200, 300, 'undecided'),
      stretch(0, 300, 400, 'undecided'),
      stretch(1, 0, 100.3, 'none'),
    ]);
    const next = (index: number) => nextUndecided(plan, id(plan, index))?.id;
    expect([0, 2, 3].map(next)).toEqual([id(plan, 2), id(plan, 3), id(plan, 0)]);
    const last = done(decide(done(decide(plan, RINGS, id(plan, 2), 'none')), RINGS, id(plan, 3), 'none'));
    expect(nextUndecided(last, id(plan, 0))).toBeUndefined();
  });
});
