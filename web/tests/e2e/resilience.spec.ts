import { expect, type Page, test } from '@playwright/test';

/**
 * When things go wrong (#124): a dropped request is tried again, a failure that stays says so in a
 * note with a way to try again instead of replacing the page, and the sky fits a small phone.
 */

const picks = (page: Page) => page.getByRole('region', { name: 'Your picks' }).getByRole('button');
const toast = (page: Page) => page.getByRole('status', { name: 'Notifications' });

async function ready(page: Page): Promise<void> {
  await page.goto('./');
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeEnabled({ timeout: 30_000 });
}

async function deal(page: Page): Promise<void> {
  await page.getByRole('button', { name: /Survival crews/ }).click();
  const skip = page.getByRole('button', { name: 'Skip' });
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
}

test('a dropped shard request is tried again, and the hand is dealt', async ({ page }) => {
  const dropped = new Set<string>();
  await page.route('**/data/catalogue/rows/*.bin', (route) => {
    const url = route.request().url();
    if (dropped.has(url)) return route.continue();
    dropped.add(url);
    return route.abort('connectionreset');
  });
  await ready(page);
  await deal(page);
  await expect(picks(page)).toHaveCount(10, { timeout: 20_000 });
  expect(dropped.size).toBeGreaterThan(0);
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('a hand that cannot be dealt says so, keeps the page, and deals on "Try again"', async ({ page }) => {
  let gone = true;
  await page.route('**/data/catalogue/rows/*.bin', (route) => (gone ? route.fulfill({ status: 404, body: '' }) : route.continue()));
  await ready(page);
  await deal(page);
  await expect(toast(page)).toContainText('The hand could not be dealt', { timeout: 20_000 });
  // The page is still there: the box, the presets and your sky.
  await expect(page.getByRole('combobox', { name: 'Add a game or ask in your own words' })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'The sky did not load' })).toHaveCount(0);
  gone = false;
  await toast(page).getByRole('button', { name: 'Try again' }).click();
  await page
    .getByRole('button', { name: 'Skip' })
    .click({ timeout: 5_000 })
    .catch(() => undefined);
  await expect(picks(page)).toHaveCount(10, { timeout: 20_000 });
});

test('a page that cannot load its games says so in place of the page', async ({ page }) => {
  await page.route('**/data/model.json', (route) => route.fulfill({ status: 404, body: '' }));
  await page.goto('./');
  await expect(page.getByRole('heading', { name: 'The sky did not load' })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole('alert')).toContainText('model.json: HTTP 404');
});

test.describe('on a small phone', () => {
  test.use({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });

  test('the page and the sky are as wide as the screen, from the first paint on', async ({ page }) => {
    await ready(page);
    const sizes = await page.evaluate(() => {
      const canvas = document.querySelector<HTMLCanvasElement>('canvas.atlas')!;
      return {
        inner: window.innerWidth,
        scroll: document.documentElement.scrollWidth,
        canvas: canvas.getBoundingClientRect().width,
        pixels: canvas.width,
        dpr: Math.min(2, window.devicePixelRatio || 1),
      };
    });
    expect(sizes.inner).toBe(360);
    expect(sizes.scroll).toBeLessThanOrEqual(360);
    expect(sizes.canvas).toBe(360);
    expect(sizes.pixels).toBe(360 * sizes.dpr);
  });
});
