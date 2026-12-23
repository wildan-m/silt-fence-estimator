/** Every request the screens make. A refusal comes back as a Refusal with the sentence the server wrote. */

import type {
  Extras,
  Job,
  Match,
  PriceBook,
  PriceNow,
  Prices,
  PublicQuote,
  QuoteRequest,
  QuoteSummary,
  SavedPlan,
  SiteDetail,
  SiteLine,
  Stretch,
} from './types';

export class Refusal extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly detail: Record<string, unknown>,
  ) {
    super(message);
  }
}

const UNREACHABLE = 'The desk does not answer. Check that it is running, then try again.';

async function ask<T>(method: string, path: string, body?: unknown, raw?: BodyInit): Promise<T> {
  const init: RequestInit = { method, credentials: 'same-origin' };
  if (raw !== undefined) init.body = raw;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { 'Content-Type': 'application/json' };
  }
  let answer: Response;
  try {
    answer = await fetch(`/api${path}`, init);
  } catch {
    throw new Refusal(0, 'unreachable', UNREACHABLE, {});
  }
  if (answer.status === 204) return undefined as T;
  const isDrawing = answer.headers.get('Content-Type')?.startsWith('image/svg');
  const found: unknown = await (isDrawing ? answer.text() : answer.json()).catch(() => null);
  if (answer.ok) return found as T;
  const detail = (found ?? {}) as { code?: string; message?: string; [more: string]: unknown };
  throw new Refusal(answer.status, detail.code ?? 'fault', detail.message ?? UNREACHABLE, detail);
}

export const api = {
  whoAmI: () => ask<{ person: string }>('GET', '/session'),
  signIn: (password: string, person: string) =>
    ask<{ person: string }>('POST', '/session', { password, person }),
  signOut: () => ask<undefined>('DELETE', '/session'),

  sites: () => ask<SiteLine[]>('GET', '/sites'),
  site: (id: number) => ask<SiteDetail>('GET', `/sites/${id}`),
  addSite: (name: string, place: string, lon: number, lat: number) =>
    ask<{ id: number }>('POST', '/sites', { name, place, lon, lat }),
  findPlace: (text: string) => ask<Match[]>('POST', '/places', { text }),
  getGround: (id: number, spanFt: number) =>
    ask<{ started: true }>('POST', `/sites/${id}/ground`, { span_ft: spanFt }),
  setBoundary: (id: number, content: BodyInit, cameFrom: string) =>
    ask<{ acres: number }>(
      'PUT',
      `/sites/${id}/boundary?came_from=${encodeURIComponent(cameFrom)}`,
      undefined,
      content,
    ),
  measure: (id: number) => ask<{ started: true }>('POST', `/sites/${id}/measure`),
  job: (id: number) => ask<Job | null>('GET', `/sites/${id}/job`),
  savePlan: (id: number, measurementId: number, baseVersion: number, stretches: Stretch[]) =>
    ask<SavedPlan>('PUT', `/sites/${id}/plan`, {
      measurement_id: measurementId,
      base_version: baseVersion,
      stretches,
    }),

  planDrawing: (id: number) => ask<string>('GET', `/sites/${id}/plan.svg`),

  price: (id: number, extras: Extras) => ask<PriceNow>('POST', `/sites/${id}/price`, { extras }),
  issueQuote: (id: number, request: QuoteRequest) =>
    ask<QuoteSummary>('POST', `/sites/${id}/quotes`, request),
  prices: () => ask<Prices>('GET', '/prices'),
  savePrices: (baseEdition: number, book: PriceBook) =>
    ask<Prices>('PUT', '/prices', { base_edition: baseEdition, book }),

  accuracy: <T>() => ask<T>('GET', '/accuracy'),
  publicQuote: (token: string) => ask<PublicQuote>('GET', `/public/quotes/${encodeURIComponent(token)}`),
};
