/** What the server sends and takes, as src/silt_fence_estimator/desk/api.py defines it. */

import type { Polygon } from 'geojson';

export type Decision = 'fence' | 'none' | 'undecided';
export type FenceType = 'standard' | 'wire' | 'super';
export type LonLat = [number, number];
export type State =
  'new' | 'measuring' | 'failed' | 'undecided' | 'measured' | 'edited' | 'quoted' | 'expired';

export interface Stretch {
  ring: number;
  from_ft: number;
  to_ft: number;
  decision: Decision;
  fence_type: FenceType;
}

export interface Totals {
  fence_ft: number;
  undecided_ft: number;
  none_ft: number;
  runs: number;
  undecided_stretches: number;
}

export interface Change {
  ring: number;
  from_ft: number;
  to_ft: number;
  what: 'decision' | 'type' | 'cut' | 'join';
  before: string;
  after: string;
}

export interface SavedPlan {
  id: number;
  measurement_id: number;
  version: number;
  saved_at: string;
  saved_by: string;
  stretches: Stretch[];
  changes: Change[];
  totals: Totals;
}

export interface Ring {
  length_ft: number;
  corners: LonLat[];
  corner_ft: number[];
}

export type Why = 'slope' | 'channel' | 'bank' | 'crest' | 'missing' | 'object' | 'flat' | 'uneven';

export interface Finding {
  ring: number;
  from_ft: number;
  to_ft: number;
  decision: Decision;
  why: Why;
  reason: string;
  falls_out: number;
  falls_along: number;
  confidence: number;
  read_otherwise_ft: number;
  unread_ft: number;
}

export interface Gather {
  ring: number;
  at_ft: number;
  sqft: number;
}

export interface Drainage {
  step_ft: number;
  sqft: number[];
}

export interface Result {
  acres: number;
  outline_ft: number;
  rings: Ring[];
  findings: Finding[];
  gathers: Gather[];
  drains: Drainage[];
  roughness_in: number;
}

export interface Terrain {
  corners: LonLat[];
  interval_ft: number;
  contours: { ft: number; index: boolean; line: LonLat[] }[];
  low_ft: number;
  high_ft: number;
}

export interface GroundFacts {
  id: number;
  credit: string;
  surveyed: string;
  fetched_on: string;
  terrain: Terrain;
}

export interface Problem {
  code: string;
  message: string;
  can_retry: boolean;
}

export interface Job {
  id: number;
  kind: 'ground' | 'measure';
  state: 'running' | 'done' | 'failed';
  step: string;
  share: number;
  problem: Problem | null;
}

export interface QuoteSummary {
  id: number;
  number: string;
  version: number;
  customer: string;
  note: string;
  extras: Extras;
  fence_ft: number;
  total_cents: number;
  issued_at: string;
  issued_by: string;
  expires_on: string;
  expired: boolean;
  replaced: boolean;
  link: string;
}

export interface SiteLine {
  id: number;
  name: string;
  place: string;
  state: State;
  fence_ft: number | null;
  undecided_ft: number | null;
  acres: number | null;
  outline_ft: number | null;
  last_quote: QuoteSummary | null;
  touched_at: string;
  touched_by: string;
}

export interface SiteDetail {
  id: number;
  name: string;
  place: string;
  lon: number;
  lat: number;
  state: State;
  boundary: Polygon | null;
  boundary_from: string | null;
  ground: GroundFacts | null;
  job: Job | null;
  measurement_id: number | null;
  measured_at: string | null;
  measured_by: string | null;
  result: Result | null;
  plan: SavedPlan | null;
  history: SavedPlan[];
  quotes: QuoteSummary[];
}

export interface Match {
  label: string;
  lon: number;
  lat: number;
}

export interface PriceBook {
  standard_per_ft: number;
  wire_per_ft: number;
  super_per_ft: number;
  outlet_each: number;
  gate_each: number;
  mobilization: number;
  minimum_job: number;
  hard_ground_percent: number;
  warn_about_area: boolean;
  standard_sqft_per_100ft: number;
  backed_sqft_per_100ft: number;
}

export interface Prices {
  edition: number;
  book: PriceBook;
  saved_at: string;
  saved_by: string;
  fence_names: Record<FenceType, string>;
}

export interface Extras {
  outlets: number;
  gates: number;
  hard_ground_ft: number;
}

export interface PriceLine {
  kind: 'fence' | 'hard_ground' | 'outlet' | 'gate' | 'mobilization' | 'minimum';
  label: string;
  quantity: number;
  unit: string;
  each_cents: number | null;
  total_cents: number;
}

export interface Price {
  lines: PriceLine[];
  fence_ft: number;
  total_cents: number;
}

export interface PriceNow {
  edition: number;
  plan_id: number;
  totals: Totals;
  price: Price;
}

export interface QuoteRequest {
  request_id: string;
  plan_id: number;
  edition: number;
  expected_cents: number;
  customer: string;
  note: string;
  valid_days: number;
  extras: Extras;
}

export interface QuotedRun {
  label: string;
  ring: number;
  start: string;
  end: string;
  feet: number;
  fence_type: FenceType;
  fence_name: string;
  drains_acres: number;
}

export interface PublicQuote {
  business: { name: string; trade: string; phone: string; email: string };
  number: string;
  version: number;
  replaced: boolean;
  site_name: string;
  place: string;
  customer: string;
  note: string;
  issued_on: string;
  expires_on: string;
  acres: number;
  outline_ft: number;
  runs: QuotedRun[];
  gathers: number;
  price: Price;
  drawing_wide: string;
  drawing_narrow: string;
  ground: string;
}
