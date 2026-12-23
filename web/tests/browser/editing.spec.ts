import { expect, test } from '@playwright/test';

import { anotherPerson, nothingSerious, openSite, rowsOf, signIn, sumOf, totals } from './desk';

test('the map and the list point at each other', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Pipeline spread 3');
  await rowsOf(page, 'fence').nth(2).hover();
  await expect(page.locator('.piece[data-piece="3"]')).toHaveAttribute('data-state', 'hovered');
  await page.locator('.flag', { hasText: '827' }).hover();
  await expect(rowsOf(page, 'fence').nth(2)).toHaveAttribute('data-state', 'hovered');
  await page.locator('.flag', { hasText: '827' }).click();
  await expect(rowsOf(page, 'fence').nth(2)).toHaveAttribute('data-state', 'selected');
  await expect(page.locator('.handle')).toHaveCount(2);
});

test('runs are split, joined, moved and undone from the list, with the keyboard alone', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Pipeline spread 3');
  const before = await totals(page);
  const runs = await rowsOf(page, 'fence').count();

  await rowsOf(page, 'fence').nth(2).getByRole('button').first().focus();
  await page.keyboard.press('Enter');
  const from = page.getByLabel('From', { exact: true });
  await expect(from).toHaveValue('15+81');

  await page.getByLabel('Split at').focus();
  await page.keyboard.type('20+00');
  await page.keyboard.press('Enter');
  await expect(rowsOf(page, 'fence')).toHaveCount(runs + 1);
  expect((await totals(page)).fence).toBe(before.fence);

  await page.getByRole('button', { name: 'Join run 3' }).focus();
  await page.keyboard.press('Enter');
  await expect(rowsOf(page, 'fence')).toHaveCount(runs);

  await page.getByLabel('To', { exact: true }).focus();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type('2350');
  await page.keyboard.press('Enter');
  const shorter = await totals(page);
  expect(shorter.fence).toBeLessThan(before.fence);
  expect(await sumOf(page, 'fence')).toBe(shorter.fence);
  await expect(page.getByText(`measured ${before.fence.toLocaleString('en-US')}, by hand -`)).toBeVisible();

  await page.getByLabel('To', { exact: true }).fill('here');
  await page.keyboard.press('Enter');
  await expect(page.getByText('Write 3+25 or 325')).toBeVisible();
  await page.keyboard.press('Escape');

  await page.getByRole('button', { name: 'Undo' }).focus();
  for (let step = 0; step < 3; step += 1) await page.keyboard.press('Enter');
  expect(await totals(page)).toEqual(before);
  await expect(page.getByRole('button', { name: 'Undo' })).toBeDisabled();
  await expect(page.getByRole('link', { name: 'Make a quote' })).toBeVisible();
});

test('undecided stretches are decided one after the other', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Grain bin yard');
  const open = rowsOf(page, 'undecided');
  const many = await open.count();
  expect(many).toBeGreaterThan(2);

  // The next stretch moves up under the pointer. A double click must not decide that one as well.
  await open.first().getByRole('button', { name: 'Fence', exact: true }).dblclick();
  await expect(open).toHaveCount(many - 1);
  await expect(open.first()).toHaveAttribute('data-state', 'selected');

  await open.first().getByRole('button', { name: 'No fence' }).focus();
  await page.keyboard.press('Enter');
  await expect(open).toHaveCount(many - 2);
  await expect(open.first().locator('.row-main')).toBeFocused();
});

test('an end is dragged along the outline, and one undo brings it back', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Grain bin yard');
  const before = await totals(page);
  await page.locator('.flag', { hasText: '407' }).click();
  const handle = await page.locator('.handle').last().boundingBox();
  if (!handle) throw new Error('the handle has no place');
  await page.mouse.move(handle.x + 9, handle.y + 9);
  await page.mouse.down();
  await page.mouse.move(handle.x + 70, handle.y - 20, { steps: 8 });
  await expect(page.getByTestId('fence-feet')).not.toHaveText(`${before.fence.toLocaleString('en-US')} ft`);
  await page.mouse.up();
  const after = await totals(page);
  expect(after.fence).toBeLessThan(before.fence);
  expect(after.fence + after.undecided).toBe(before.fence + before.undecided);
  await page.keyboard.press('ControlOrMeta+z');
  expect(await totals(page)).toEqual(before);
});

test('a run is added on the map with two clicks', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Grain bin yard');
  const before = await totals(page);
  await page.getByRole('button', { name: 'Add run' }).click();
  await page.mouse.click(420, 205);
  await page.mouse.click(520, 160);
  await expect(rowsOf(page, 'fence').first()).toHaveAttribute('data-state', 'selected');
  const after = await totals(page);
  expect(after.fence).toBeGreaterThan(before.fence + 100);
  await expect(page.getByRole('button', { name: 'Select' })).toHaveAttribute('aria-pressed', 'true');
});

test('the second of two people is told, and nothing is overwritten without a word', async ({
  page,
  browser,
}) => {
  await signIn(page, 'Estimator 1');
  await openSite(page, 'Interstate frontage pad');
  const other = await anotherPerson(browser, 'Estimator 2');
  await openSite(other, 'Interstate frontage pad');

  await rowsOf(other, 'undecided').first().getByRole('button', { name: 'Fence', exact: true }).click();
  await other.getByRole('button', { name: 'Save plan' }).click();
  await expect(other.getByText('Version 2, Estimator 2')).toBeVisible();

  await rowsOf(page, 'undecided').last().getByRole('button', { name: 'No fence' }).click();
  await page.getByRole('button', { name: 'Save plan' }).click();
  await expect(page.getByRole('alert')).toContainText('Estimator 2 saved another version');
  await nothingSerious(page);
  await page.getByRole('button', { name: 'Drop mine, show theirs' }).click();
  await expect(page.getByText('Version 2, Estimator 2')).toBeVisible();
  expect(await totals(page)).toEqual(await totals(other));
  await expect(page.getByRole('button', { name: 'Undo' })).toBeDisabled();

  await rowsOf(other, 'undecided').first().getByRole('button', { name: 'Fence', exact: true }).click();
  await other.getByRole('button', { name: 'Save plan' }).click();
  await expect(other.getByText('Version 3, Estimator 2')).toBeVisible();
  await rowsOf(page, 'undecided').last().getByRole('button', { name: 'No fence' }).click();
  await page.getByRole('button', { name: 'Save plan' }).click();
  await page.getByRole('button', { name: 'Replace theirs with mine' }).click();
  await expect(page.getByText('Version 4, Estimator 1')).toBeVisible();
  await page.getByRole('button', { name: 'Changes 3' }).click();
  await expect(page.locator('.changes > li')).toHaveCount(4);
  await expect(page.locator('.changes')).toContainText('Measured by the tool');
});

test('unsaved work is not left behind without a question', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Borrow pit 4');
  await rowsOf(page, 'undecided').first().getByRole('button', { name: 'Fence', exact: true }).click();
  await page.getByRole('link', { name: 'Prices' }).click();
  await expect(page.getByRole('dialog')).toContainText('Leave without saving?');
  await page.getByRole('button', { name: 'Stay here' }).click();
  await expect(page.getByText('Not saved yet')).toBeVisible();
  await page.getByRole('link', { name: 'Prices' }).click();
  await page.getByRole('button', { name: 'Leave and drop them' }).click();
  await expect(page.getByRole('heading', { name: 'Prices' })).toBeVisible();
});

test('a session that ends does not take unsaved work with it', async ({ page }) => {
  await signIn(page);
  await openSite(page, 'Borrow pit 4');
  await rowsOf(page, 'undecided').first().getByRole('button', { name: 'Fence', exact: true }).click();

  await page.getByRole('link', { name: 'Sign out' }).click();
  await page.getByRole('button', { name: 'Stay here' }).click();
  expect((await page.request.get('/api/session')).status()).toBe(200);

  await page.context().clearCookies();
  await page.getByRole('button', { name: 'Save plan' }).click();
  const [tab] = await Promise.all([
    page.context().waitForEvent('page'),
    page.getByRole('alert').getByRole('link', { name: 'Sign in' }).click(),
  ]);
  await tab.close();
  await signIn(await page.context().newPage());
  await page.getByRole('button', { name: 'Save plan' }).click();
  await expect(page.getByText('Version 2, Estimator 1')).toBeVisible();
  await page.getByRole('link', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/sign-in$/);
  await expect.poll(async () => (await page.request.get('/api/session')).status()).toBe(401);
});
