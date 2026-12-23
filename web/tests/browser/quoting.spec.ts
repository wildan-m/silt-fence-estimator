import { expect, test } from '@playwright/test';

import { groundDrawn, nothingSerious, openSite, rowsOf, signIn, totals } from './desk';

test('a quote waits for every decision, then goes out as a link that stays as it was', async ({
  page,
  browser,
}) => {
  await signIn(page);
  await openSite(page, 'Stockpile with pond');
  await page.getByRole('link', { name: 'Make a quote' }).click();
  await expect(page.getByText('still undecided')).toBeVisible();
  await page.getByLabel('Customer', { exact: true }).fill('Test Contractor 6');
  await expect(page.getByRole('button', { name: 'Issue the quote' })).toBeDisabled();
  await nothingSerious(page);
  await page.getByRole('link', { name: 'Decide them on the plan' }).click();
  await groundDrawn(page);

  while ((await rowsOf(page, 'undecided').count()) > 0) {
    const left = await rowsOf(page, 'undecided').count();
    await rowsOf(page, 'undecided').first().getByRole('button', { name: 'Fence', exact: true }).click();
    await expect(rowsOf(page, 'undecided')).toHaveCount(left - 1);
  }
  const { fence } = await totals(page);
  await page.getByRole('button', { name: 'Save plan' }).click();
  await page.getByRole('link', { name: 'Make a quote' }).click();

  await page.getByLabel('Customer', { exact: true }).fill('Test Contractor 6');
  await page.getByLabel('Stone outlets').fill('2');
  await page.getByLabel('Gates').fill('x');
  await expect(page.getByText('A whole number from 0 to 200')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Issue the quote' })).toBeDisabled();
  await page.getByLabel('Gates').fill('1');
  await expect(page.locator('.price-table')).toContainText('Construction gate');
  const total = await page.locator('.price-table tfoot td').innerText();
  await page.getByRole('button', { name: 'Issue the quote' }).dblclick();
  await expect(page.locator('.quotes > li')).toHaveCount(1);
  await expect(page.getByRole('button', { name: /^TEC-.* is issued$/ })).toBeDisabled();
  await page.getByLabel('Note to the customer').fill('Gate on the north side.');
  await expect(page.getByRole('button', { name: 'Issue version 2' })).toBeEnabled();

  const link = await page.getByRole('link', { name: 'Open', exact: true }).getAttribute('href');
  const customer = await (await browser.newContext()).newPage();
  await customer.goto(link ?? '');
  await expect(customer.getByRole('heading', { name: /Silt fence quote TEC-/ })).toBeVisible();
  await expect(customer.locator('.public-total')).toContainText(total);
  await expect(customer.locator('.public-total')).toContainText(`${fence.toLocaleString('en-US')} ft`);
  await nothingSerious(customer);
  const pdf = await customer.request.get(
    (await customer.getByRole('link', { name: 'Get the PDF' }).getAttribute('href')) ?? '',
  );
  expect(pdf.headers()['content-type']).toBe('application/pdf');
  expect((await pdf.body()).subarray(0, 5).toString()).toBe('%PDF-');

  await page.getByRole('link', { name: 'Prices' }).click();
  await page.getByLabel('Silt fence', { exact: true }).fill('9.99');
  await page.getByRole('button', { name: /^Save as edition/ }).click();
  await expect(page.getByLabel('Silt fence', { exact: true })).toHaveValue('9.99');
  await expect(page.getByRole('button', { name: /^Save as edition/ })).toBeDisabled();
  await customer.reload();
  await expect(customer.locator('.public-total')).toContainText(total);
});

test('an expired link and a wrong one say what they are, and nothing else opens', async ({
  page,
  browser,
}) => {
  await signIn(page);
  await openSite(page, 'Boat ramp parking');
  await page.getByRole('button', { name: /^Quotes/ }).click();
  const link = await page.getByRole('link', { name: 'Open', exact: true }).getAttribute('href');
  const stranger = await (await browser.newContext()).newPage();
  await stranger.goto(link ?? '');
  await expect(stranger.getByRole('heading', { name: 'This quote has expired' })).toBeVisible();
  await nothingSerious(stranger);
  await stranger.goto('/q/not-a-link');
  await expect(stranger.getByRole('heading', { name: 'There is no quote at this address' })).toBeVisible();
  await stranger.goto('/sites/7');
  await expect(stranger).toHaveURL(/\/sign-in\?next=%2Fsites%2F7$/);
});
