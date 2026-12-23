import { expect, test } from '@playwright/test';

import { groundDrawn, nothingSerious, signIn } from './desk';

const SCREENS = [
  '/',
  '/sites/new',
  '/sites/2/outline',
  '/sites/4',
  '/sites/3',
  '/sites/3/quote',
  '/prices',
  '/accuracy',
  '/nothing-here',
];

for (const [name, viewport] of [
  ['the office window', { width: 1512, height: 690 }],
  ['a phone', { width: 390, height: 844 }],
] as const) {
  test.describe(name, () => {
    test.use({ viewport });

    test('every screen fits, passes the scan and asks nobody else for anything', async ({ page }) => {
      const elsewhere: string[] = [];
      const faults: string[] = [];
      page.on('request', (request) => {
        const { hostname, protocol } = new URL(request.url());
        if (protocol.startsWith('http') && hostname !== '127.0.0.1') elsewhere.push(request.url());
      });
      page.on('pageerror', (fault) => faults.push(fault.message));
      await signIn(page);
      for (const screen of SCREENS) {
        await page.goto(screen);
        await expect(page.locator('h1').first()).toBeVisible();
        if (/\/sites\/\d+(\/outline)?$/.test(screen)) await groundDrawn(page);
        await page.waitForLoadState('networkidle');
        const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(over, `${screen} is wider than the window`).toBeLessThanOrEqual(0);
        await nothingSerious(page);
      }
      expect(elsewhere).toEqual([]);
      expect(faults).toEqual([]);
    });
  });
}
