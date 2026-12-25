import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';

/**
 * The silver observatory (#151, ADR-0027): the chart's frame on the stage, and dramatic effects
 * that are on at first, turn off with one press, stay off, and never run against reduced motion.
 */

const picks = (page: Page) => page.getByRole('region', { name: 'Your picks' }).getByRole('button');
const drama = (page: Page) => page.getByRole('button', { name: 'Dramatic effects' });
const html = (page: Page) => page.locator('html');

async function ready(page: Page): Promise<void> {
  await page.goto('./');
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeEnabled({ timeout: 30_000 });
}

/** Deal the Survival crews hand, skip the show if it is still on, and wait for the cards. */
async function deal(page: Page): Promise<void> {
  await page.getByRole('button', { name: /Survival crews/ }).click();
  await page
    .getByRole('button', { name: 'Skip' })
    .click({ timeout: 5_000 })
    .catch(() => undefined);
  await expect(picks(page)).toHaveCount(10, { timeout: 15_000 });
  await expect(page.locator('#pick-detail')).toBeVisible({ timeout: 8_000 });
}

async function axe(page: Page): Promise<void> {
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))));
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

/**
 * How much brighter the row of sky under the frame's bottom rule is than the row just outside the
 * frame, read from the canvas itself: about nothing without a frame, well above it with one.
 */
function ruleContrast(page: Page): Promise<number> {
  return page.evaluate(() => {
    const r = document.querySelector<HTMLElement>('[data-stage]')!.getBoundingClientRect();
    const canvas = document.querySelector<HTMLCanvasElement>('canvas.atlas')!;
    const dpr = canvas.width / canvas.clientWidth;
    const inset = r.height < 260 || r.width < 300 ? 7 : 8;
    const g = canvas.getContext('2d')!;
    const x = Math.round((r.left + inset + 30) * dpr);
    const w = Math.round((r.width - inset * 2 - 60) * dpr);
    const brightest = (y: number): number => {
      let best = 0;
      for (const dy of [-1, 0, 1]) {
        const d = g.getImageData(x, Math.round(y * dpr) + dy, w, 1).data;
        let sum = 0;
        for (let i = 0; i < d.length; i += 4) sum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
        best = Math.max(best, sum / (d.length / 4));
      }
      return best;
    };
    return brightest(r.bottom - inset - 0.5) - brightest(r.bottom - inset + 4);
  });
}

test('dramatic effects are on at first, and one press turns them off for good', async ({ page }) => {
  await ready(page);
  await expect(html(page)).toHaveAttribute('data-drama', 'on');
  await expect(drama(page)).toHaveAttribute('aria-pressed', 'true');

  await drama(page).click();
  await expect(html(page)).toHaveAttribute('data-drama', 'off');
  await expect(drama(page)).toHaveAttribute('aria-pressed', 'false');

  await page.reload();
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeEnabled({ timeout: 30_000 });
  await expect(html(page)).toHaveAttribute('data-drama', 'off');

  // Settings shows the same switch, and turns them back on.
  await page.getByRole('button', { name: 'Settings' }).click();
  const box = page.getByRole('checkbox', { name: 'Dramatic effects' });
  await expect(box).not.toBeChecked();
  await box.check();
  await expect(html(page)).toHaveAttribute('data-drama', 'on');
  await expect(drama(page)).toHaveAttribute('aria-pressed', 'true');
});

test('the dealt card catches the light only with dramatic effects on', async ({ page }) => {
  await ready(page);
  await deal(page);
  const sheen = () => page.locator('#pick-detail .face').evaluate((el) => getComputedStyle(el, '::after').content);
  expect(await sheen()).not.toBe('none');
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
  await drama(page).click();
  await picks(page).nth(1).click();
  await expect(page.locator('#pick-detail')).toBeVisible();
  expect(await sheen()).toBe('none');
});

test('the stage carries the chart frame once a hand is dealt, and the title screen has none', async ({ page }) => {
  await ready(page);
  await drama(page).click();
  await expect.poll(() => ruleContrast(page), { timeout: 5_000 }).toBeLessThan(12);
  await deal(page);
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
  await expect.poll(() => ruleContrast(page), { timeout: 10_000 }).toBeGreaterThan(25);
});

test('Under the hood carries the chart frame on its sky too', async ({ page }) => {
  await ready(page);
  await drama(page).click();
  await deal(page);
  await page.getByRole('link', { name: 'Under the hood' }).click();
  await expect(page.locator('[data-stage]')).toBeVisible();
  await expect.poll(() => ruleContrast(page), { timeout: 10_000 }).toBeGreaterThan(25);
});

test('no accessibility violations with effects on or off, by day or by night', async ({ page }) => {
  await ready(page);
  await deal(page);
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(html(page)).toHaveAttribute('data-theme', colorScheme);
    await axe(page);
  }
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
  await drama(page).click();
  await expect(html(page)).toHaveAttribute('data-drama', 'off');
  await axe(page);
  await page.getByRole('button', { name: 'Settings' }).click();
  await expect(page.getByRole('checkbox', { name: 'Dramatic effects' })).toBeVisible();
  await axe(page);
});

test.describe('when the device asks for reduced motion', () => {
  test.use({ reducedMotion: 'reduce' });

  test('dramatic effects stay off whatever the setting says, and the button says why', async ({ page }) => {
    await ready(page);
    await expect(html(page)).toHaveAttribute('data-drama', 'off');
    await expect(drama(page)).toHaveAttribute('aria-pressed', 'true');
    await expect(drama(page)).toHaveAttribute('title', /reduced motion/);
    await page.getByRole('button', { name: /Survival crews/ }).click();
    await expect(picks(page)).toHaveCount(10, { timeout: 15_000 });
    await expect(page.locator('#pick-detail .face').first()).toBeAttached({ timeout: 8_000 });
    expect(await page.locator('#pick-detail .face').first().evaluate((el) => getComputedStyle(el, '::after').content)).toBe('none');
    // The chart frame is not an effect: it is there all the same.
    const close = page.getByRole('button', { name: 'Close the pick' });
    if (await close.count()) await close.click();
    await expect.poll(() => ruleContrast(page), { timeout: 10_000 }).toBeGreaterThan(25);
  });
});
