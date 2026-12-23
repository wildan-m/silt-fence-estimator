import AxeBuilder from '@axe-core/playwright';
import { expect, type Browser, type Locator, type Page } from '@playwright/test';

export async function signIn(page: Page, person = 'Estimator 1'): Promise<void> {
  await page.goto('/sign-in');
  await page.getByLabel('Office password').fill('hold-the-line');
  await page.getByLabel('Your name').fill(person);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Sites' })).toBeVisible();
}

export async function anotherPerson(browser: Browser, person: string): Promise<Page> {
  const page = await (await browser.newContext({ viewport: { width: 1512, height: 690 } })).newPage();
  await signIn(page, person);
  return page;
}

/** Opens a seeded site by its name and waits until its ground is drawn. */
export async function openSite(page: Page, name: string): Promise<void> {
  await page.goto('/');
  await page.getByRole('link', { name, exact: true }).click();
  await groundDrawn(page);
}

export const groundDrawn = (page: Page): Promise<void> =>
  expect(page.locator('.map-node[data-ready=yes]')).toBeVisible({ timeout: 15_000 });

export const feetIn = async (place: Locator): Promise<number> =>
  Number((await place.innerText()).replace(/[^\d]/g, ''));

export const totals = async (page: Page): Promise<{ fence: number; undecided: number }> => ({
  fence: await feetIn(page.getByTestId('fence-feet')),
  undecided: await feetIn(page.getByTestId('undecided-feet')),
});

export const rowsOf = (page: Page, group: 'fence' | 'undecided' | 'none'): Locator =>
  page.locator(`.group.${group} .row`);

/** The feet of all rows of one kind, added up from what the list shows. */
export async function sumOf(page: Page, group: 'fence' | 'undecided'): Promise<number> {
  const shown = await page.locator(`.group.${group} .row-feet`).allInnerTexts();
  return shown.reduce((sum, feet) => sum + Number(feet.replace(/[^\d]/g, '')), 0);
}

export async function nothingSerious(page: Page): Promise<void> {
  const { violations } = await new AxeBuilder({ page }).analyze();
  const serious = violations.filter(({ impact }) => impact === 'serious' || impact === 'critical');
  expect(serious.map(({ id, nodes }) => `${id}: ${nodes.map(({ html }) => html).join(' | ')}`)).toEqual([]);
}
