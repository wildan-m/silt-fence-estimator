import { expect, test } from '@playwright/test';

import { groundDrawn, nothingSerious, signIn, sumOf, totals } from './desk';

const [LON, LAT] = [-83.28, 33.72]; // in the clip of Greene County, Georgia
const CORNERS: [number, number][] = [
  [0.42, 0.3],
  [0.6, 0.26],
  [0.66, 0.55],
  [0.55, 0.74],
  [0.4, 0.66],
];

test('a new site from coordinates to measured runs, drawn by hand', async ({ page }) => {
  await signIn(page);
  await page.getByRole('link', { name: 'New site' }).click();
  await page.getByLabel('Address or coordinates').fill('33.7200, -83.2800');
  await page.getByRole('button', { name: 'Find' }).click();
  await page.getByLabel('Name of the site').fill('Ball field terrace');
  await nothingSerious(page);
  await page.getByRole('button', { name: 'Get the ground' }).dblclick();
  await groundDrawn(page);

  const map = await page.locator('.ground-map').boundingBox();
  if (!map) throw new Error('the map has no size');
  const click = ([across, down]: [number, number]) =>
    page.mouse.click(map.x + map.width * across, map.y + map.height * down);
  await expect(page.getByRole('button', { name: 'Measure', exact: true })).toBeDisabled();
  for (const corner of CORNERS) await click(corner);
  await expect(page.getByText('5 corners, still open')).toBeVisible();
  // A hand that trembles on the first corner closes the outline and does not drag it.
  await page.mouse.move(map.x + map.width * 0.42, map.y + map.height * 0.3);
  await page.mouse.down();
  await page.mouse.move(map.x + map.width * 0.42 + 2, map.y + map.height * 0.3 + 1);
  await page.mouse.up();
  await expect(page.getByText('5 corners', { exact: false })).not.toContainText('still open');
  await nothingSerious(page);

  await page.getByRole('button', { name: 'Measure', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Ball field terrace' })).toBeVisible();
  await groundDrawn(page);
  const { fence, undecided } = await totals(page);
  expect(fence).toBeGreaterThan(100);
  expect(await sumOf(page, 'fence')).toBe(fence);
  expect(await sumOf(page, 'undecided')).toBe(undecided);
  await nothingSerious(page);

  await page.getByRole('link', { name: 'Sites' }).click();
  await expect(page.getByRole('link', { name: 'Ball field terrace' })).toHaveCount(1);
});

test('an outline that crosses itself is refused, and the place is marked on the map', async ({ page }) => {
  await signIn(page);
  await page.getByRole('link', { name: 'Timber deck 9' }).click();
  await groundDrawn(page);
  const corners = page.getByLabel('Corners, one to a line');
  await corners.fill('34.2370, -81.7000\n34.2380');
  await expect(page.getByText('Line 2 is not latitude, longitude.')).toBeVisible();

  const [lat, lon] = await page.evaluate(async () => {
    const site = (await (await fetch('/api/sites/1')).json()) as { lat: number; lon: number };
    return [site.lat, site.lon];
  });
  const bow = [
    [0, 0],
    [0.001, 0.001],
    [0.001, 0],
    [0, 0.001],
  ].map(([north = 0, east = 0]) => `${lat + north}, ${lon + east}`);
  await corners.fill(bow.join('\n'));
  await page.getByRole('button', { name: 'Measure', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('cross');
  await expect(page.locator('.fault-mark')).toBeVisible();
  await expect(corners).toHaveValue(bow.join('\n'));
});

test('an outline comes from a file: refused by name, with a hole, or away from the ground on file', async ({
  page,
}) => {
  await signIn(page);
  const created = await page.request.post('/api/sites', {
    data: { name: 'From a file', place: '', lon: LON, lat: LAT },
  });
  const { id } = (await created.json()) as { id: number };
  await page.request.post(`/api/sites/${id}/ground`, { data: {} });
  await expect.poll(async () => (await page.request.get(`/api/sites/${id}/job`)).text()).toContain('"done"');
  await page.goto(`/sites/${id}/outline`);
  await groundDrawn(page);
  const upload = (name: string, text: string) =>
    page
      .locator('input[type=file]')
      .setInputFiles({ name, mimeType: 'application/octet-stream', buffer: Buffer.from(text) });
  const square = (half: number, away = 0) => [
    [LON + away - half, LAT - half],
    [LON + away + half, LAT - half],
    [LON + away + half, LAT + half],
    [LON + away - half, LAT + half],
    [LON + away - half, LAT - half],
  ];
  const polygon = (...coordinates: number[][][]) => JSON.stringify({ type: 'Polygon', coordinates });

  await upload('notes.txt', 'the pad by the road');
  await expect(page.getByRole('alert')).toContainText('notes.txt was not taken');

  await upload('hole.geojson', polygon(square(0.0007), square(0.0002)));
  await expect(page.getByText('measured with its hole')).toBeVisible();
  await expect(page.locator('.outline')).toHaveCount(2);

  await upload('elsewhere.geojson', polygon(square(0.0007, 0.05)));
  await expect(page.getByText('This outline is not on the ground on file')).toBeVisible();
  await expect(page.locator('.ground-map')).toHaveCount(0);

  await upload('pad.geojson', polygon(square(0.0006)));
  await groundDrawn(page);
  await page.getByRole('button', { name: 'Measure', exact: true }).dblclick();
  await expect(page).toHaveURL(new RegExp(`/sites/${id}$`));
  await groundDrawn(page);
});

test('a place that is out of reach says why, and what still works', async ({ page }) => {
  await signIn(page);
  await page.getByRole('link', { name: 'New site' }).click();
  await page.getByLabel('Address or coordinates').fill('10.0, 10.0');
  await page.getByRole('button', { name: 'Find' }).click();
  await expect(page.getByRole('alert')).toBeVisible();

  await page.getByLabel('Address or coordinates').fill('36.1000, -80.2000');
  await page.getByRole('button', { name: 'Find' }).click();
  await page.getByLabel('Name of the site').fill('Far off');
  await page.getByRole('button', { name: 'Get the ground' }).click();
  await expect(page.getByRole('alert')).toContainText('set to work without the network');
  await expect(page.getByLabel('Corners, one to a line')).toBeVisible();
});
