/** The price list and the design rule. Saving makes a new edition; issued quotes keep the one they were made with. */

import { useState, type SubmitEvent } from 'react';

import { api, type Refusal } from '../desk/api';
import { acres, between, dateAndTime, parseCents, parseWhole } from '../desk/format';
import type { PriceBook, Prices } from '../desk/types';
import { asRefusal, useLoad, usePageTitle } from '../desk/useLoad';
import { Fault, Field, Notice, Waiting } from '../parts/parts';

type MoneyField =
  | 'standard_per_ft'
  | 'wire_per_ft'
  | 'super_per_ft'
  | 'outlet_each'
  | 'gate_each'
  | 'mobilization'
  | 'minimum_job';
type WholeField = 'hard_ground_percent' | 'standard_sqft_per_100ft' | 'backed_sqft_per_100ft';

const GROUPS: { title: string; fields: { field: MoneyField; label: string; unit?: string }[] }[] = [
  {
    title: 'Fence, by the foot',
    fields: [
      { field: 'standard_per_ft', label: 'Silt fence', unit: 'a foot' },
      { field: 'wire_per_ft', label: 'Wire-backed silt fence', unit: 'a foot' },
      { field: 'super_per_ft', label: 'Super silt fence (chain link)', unit: 'a foot' },
    ],
  },
  {
    title: 'Pieces and the job',
    fields: [
      { field: 'outlet_each', label: 'Stone outlet', unit: 'each' },
      { field: 'gate_each', label: 'Construction gate', unit: 'each' },
      { field: 'mobilization', label: 'Mobilization', unit: 'a job' },
      { field: 'minimum_job', label: 'Minimum job price', unit: 'a job' },
    ],
  },
];

const asDollars = (cents: number): string => (cents / 100).toFixed(2);

const LIMITS: Record<WholeField, [number, number]> = {
  hard_ground_percent: [0, 300],
  standard_sqft_per_100ft: [1_000, 200_000],
  backed_sqft_per_100ft: [1_000, 200_000],
};

export default function PricesPage() {
  usePageTitle('Prices');
  const { data, refusal, reload } = useLoad('prices', api.prices);
  if (refusal && !data) {
    return (
      <main className="prices" id="content">
        <Fault refusal={refusal} retry={reload} />
      </main>
    );
  }
  if (!data) return <Waiting what="Getting the prices" />;
  return <Editor key={data.edition} prices={data} onSaved={reload} />;
}

function Editor({ prices, onSaved }: { prices: Prices; onSaved: () => void }) {
  const { book } = prices;
  const [money, setMoney] = useState(
    () =>
      Object.fromEntries(
        GROUPS.flatMap(({ fields }) => fields.map(({ field }) => [field, asDollars(book[field])])),
      ) as Record<MoneyField, string>,
  );
  const [whole, setWhole] = useState<Record<WholeField, string>>({
    hard_ground_percent: String(book.hard_ground_percent),
    standard_sqft_per_100ft: String(book.standard_sqft_per_100ft),
    backed_sqft_per_100ft: String(book.backed_sqft_per_100ft),
  });
  const [warn, setWarn] = useState(book.warn_about_area);
  const [fault, setFault] = useState<Refusal | null>(null);
  const [busy, setBusy] = useState(false);

  const cents = Object.fromEntries(
    Object.entries(money).map(([field, typed]) => [field, parseCents(typed)]),
  ) as Record<MoneyField, number | null>;
  const numbers = Object.fromEntries(
    Object.entries(whole).map(([field, typed]) => [field, parseWhole(typed, ...LIMITS[field as WholeField])]),
  ) as Record<WholeField, number | null>;
  const wrong = [...Object.values(cents), ...Object.values(numbers)].includes(null);
  const next = { ...book, ...cents, ...numbers, warn_about_area: warn } as PriceBook;
  const changed = JSON.stringify(next) !== JSON.stringify(book);

  const save = async (event: SubmitEvent) => {
    event.preventDefault();
    setBusy(true);
    setFault(null);
    try {
      await api.savePrices(prices.edition, next);
      onSaved();
    } catch (refusal) {
      setFault(asRefusal(refusal));
      setBusy(false);
    }
  };
  const area = (field: WholeField, label: string) => (
    <Field
      label={label}
      unit="sq ft per 100 ft"
      inputMode="numeric"
      value={whole[field]}
      hint={numbers[field] === null ? undefined : acres(numbers[field])}
      fault={numbers[field] === null ? between(...LIMITS[field]) : undefined}
      onChange={(event) => setWhole({ ...whole, [field]: event.target.value })}
    />
  );

  return (
    <main className="prices" id="content">
      <form onSubmit={(event) => void save(event)}>
        <div className="page-head">
          <h1>Prices</h1>
          <p>
            Edition {prices.edition}, {prices.saved_by}, {dateAndTime(prices.saved_at)}. Quotes that are
            already out keep the prices they were issued with.
          </p>
          <button className="main" disabled={busy || wrong || !changed}>
            {busy ? 'Saving' : `Save as edition ${prices.edition + 1}`}
          </button>
        </div>
        {fault?.code === 'newer_prices' ? (
          <Notice
            kind="fault"
            actions={
              <button type="button" onClick={onSaved}>
                Drop mine, show the new prices
              </button>
            }
          >
            {fault.message}
          </Notice>
        ) : (
          fault && <Fault refusal={fault} />
        )}
        <div className="price-columns">
          {GROUPS.map(({ title, fields }) => (
            <fieldset key={title} className="sheet">
              <legend>{title}</legend>
              {fields.map(({ field, label, unit }) => (
                <Field
                  key={field}
                  label={label}
                  className="money-field"
                  unit={unit ?? ''}
                  inputMode="decimal"
                  value={money[field]}
                  fault={
                    cents[field] === null ? 'Dollars and cents, like 3.65. The most is 100,000' : undefined
                  }
                  onChange={(event) => setMoney({ ...money, [field]: event.target.value })}
                />
              ))}
              {title.startsWith('Fence') && (
                <Field
                  label="Extra for hard ground"
                  unit="% of the fence price"
                  inputMode="numeric"
                  value={whole.hard_ground_percent}
                  fault={
                    numbers.hard_ground_percent === null ? between(...LIMITS.hard_ground_percent) : undefined
                  }
                  onChange={(event) => setWhole({ ...whole, hard_ground_percent: event.target.value })}
                />
              )}
            </fieldset>
          ))}
          <fieldset className="sheet">
            <legend>Design rule</legend>
            <p className="hint">
              The largest area that may drain to a length of fence. The first values are from the Tennessee
              Erosion and Sediment Control Handbook: a quarter acre to 100 ft without backing, one acre to 150
              ft with it.
            </p>
            {area('standard_sqft_per_100ft', 'Silt fence without backing')}
            {area('backed_sqft_per_100ft', 'Wire-backed and super silt fence')}
            <label className="check">
              <input type="checkbox" checked={warn} onChange={(event) => setWarn(event.target.checked)} />
              Warn on the plan when more drains to a run
            </label>
          </fieldset>
        </div>
      </form>
    </main>
  );
}
