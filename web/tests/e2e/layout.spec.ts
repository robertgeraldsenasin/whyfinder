import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';

/**
 * The redesign (ADR-0024, #118): light and dark themes that follow the device, the tabs and the
 * pick's sheet on a phone, and the hand as art cards with one reason each.
 */

async function axe(page: Page): Promise<void> {
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))));
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

const picks = (page: Page) => page.getByRole('region', { name: 'Your picks' }).getByRole('button');

async function dealt(page: Page): Promise<void> {
  await page.goto('./');
  const preset = page.getByRole('button', { name: /Survival crews/ });
  await expect(preset).toBeEnabled({ timeout: 30_000 });
  await preset.click();
  const skip = page.getByRole('button', { name: 'Skip' });
  if (await skip.isVisible()) await skip.click();
  await expect(picks(page)).toHaveCount(10, { timeout: 15_000 });
  await expect(skip).toBeHidden();
}

test.describe('by day', () => {
  test.use({ colorScheme: 'light' });

  test('a light device gets the light theme, with no WCAG 2.1 AA violations anywhere', async ({ page, isMobile }) => {
    await page.goto('./');
    await expect(page.getByRole('button', { name: /Puzzles and stories/ })).toBeEnabled({ timeout: 30_000 });
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
    await axe(page);
    await page.getByRole('button', { name: /Survival crews/ }).click();
    await page.getByRole('button', { name: 'Skip' }).click();
    await expect(picks(page)).toHaveCount(10);
    if (isMobile) await picks(page).first().click();
    await expect(page.getByRole('heading', { name: 'Because you love' })).toBeVisible();
    await axe(page);
    if (isMobile) await page.getByRole('button', { name: 'Close the pick' }).click();
    await page.getByRole('tab', { name: /^Your sky/ }).click();
    await axe(page);
    await page.getByRole('link', { name: 'Under the hood' }).click();
    await expect(page.getByRole('heading', { name: 'Your history becomes a vector' })).toBeVisible();
    await axe(page);
    await page.getByRole('link', { name: 'Architecture' }).click();
    await expect(page.getByRole('heading', { name: /41 million recommendations/ })).toBeVisible();
    await axe(page);
  });

  test('by day the sky shows only through its band', async ({ page }) => {
    await dealt(page);
    const clip = await page.evaluate(() => getComputedStyle(document.querySelector('.atlas')!).clipPath);
    expect(clip).toMatch(/^inset\(/);
    await page.getByRole('link', { name: 'Architecture' }).click();
    // No band on the page: no sky.
    await expect.poll(() => page.evaluate(() => getComputedStyle(document.querySelector('.atlas')!).clipPath)).toBe('inset(0px 0px 100%)');
  });

  test('the theme can be chosen, and the choice is remembered', async ({ page }) => {
    await page.goto('./');
    await page.getByRole('button', { name: 'Settings' }).click();
    const dialog = page.getByRole('dialog', { name: 'Settings' });
    await expect(dialog.getByRole('radio', { name: 'System', exact: true })).toBeChecked();
    await dialog.getByRole('radio', { name: 'Dark', exact: true }).check();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await page.reload();
    // Set before the first paint, from the saved choice.
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await page.getByRole('button', { name: 'Settings' }).click();
    await page.getByRole('dialog', { name: 'Settings' }).getByRole('radio', { name: 'System', exact: true }).check();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  });
});

test.describe('at night', () => {
  test.use({ colorScheme: 'dark' });

  test('no WCAG 2.1 AA violations at night either, the open sheet included', async ({ page, isMobile }) => {
    await dealt(page);
    if (isMobile) await picks(page).first().click();
    await expect(page.getByRole('heading', { name: 'Because you love' })).toBeVisible();
    await axe(page);
    if (isMobile) await page.getByRole('button', { name: 'Close the pick' }).click();
    await page.getByRole('tab', { name: /^Your sky/ }).click();
    await axe(page);
    await page.getByRole('link', { name: 'Under the hood' }).click();
    await expect(page.getByRole('heading', { name: 'Your history becomes a vector' })).toBeVisible();
    await axe(page);
  });

  test('a dark device gets the dark theme, the sky across the whole page', async ({ page }) => {
    await dealt(page);
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    expect(await page.evaluate(() => getComputedStyle(document.querySelector('.atlas')!).clipPath)).toBe('none');
  });
});

test('every card shows its art, its tier and the reason that carried it most', async ({ page }) => {
  await dealt(page);
  for (const card of await picks(page).all()) {
    await expect(card.locator('.art')).toBeVisible();
    await expect(card).toContainText(/Twin star|Close orbit|Same constellation|Neighbouring sky|Distant light/);
    await expect(card).toContainText(/Because you love (Rust|DayZ|Arma 3)( and (Rust|DayZ|Arma 3))?/);
  }
});

test.describe('on a phone', () => {
  test.skip(({ isMobile }) => !isMobile, 'phone layouts only');

  test('the tabs show your hand, a bigger star map and your sky', async ({ page }) => {
    await dealt(page);
    const band = page.locator('.stage[data-stage]');
    const small = (await band.boundingBox())!.height;
    await expect(page.getByRole('tab', { name: /^Your hand/ })).toHaveAttribute('aria-selected', 'true');
    await page.getByRole('tab', { name: 'Star map' }).click();
    await expect.poll(async () => (await band.boundingBox())!.height).toBeGreaterThan(small * 1.5);
    await expect(page.getByRole('region', { name: 'Your picks' })).toBeHidden();
    await page.getByRole('tab', { name: /^Your sky/ }).click();
    await expect(page.getByRole('list', { name: 'Your games and hours played' }).getByRole('listitem')).toHaveCount(3);
    // Arrow keys move between tabs.
    await page.getByRole('tab', { name: /^Your sky/ }).press('ArrowRight');
    await expect(page.getByRole('tab', { name: /^Your hand/ })).toHaveAttribute('aria-selected', 'true');
    await expect(picks(page)).toHaveCount(10);
  });

  test("a pick's sheet leaves the band in view, steps through the hand and closes", async ({ page }) => {
    await dealt(page);
    await picks(page).nth(2).click();
    const sheet = page.getByRole('dialog', { name: /./ }).filter({ has: page.locator('#pick-detail') });
    await expect(sheet).toBeVisible();
    await expect(sheet).toContainText('Pick 3 of 10');
    // The band sits above the sheet, so the reason lines it draws are in view.
    const band = (await page.locator('.stage[data-stage]').boundingBox())!;
    const box = (await sheet.boundingBox())!;
    expect(band.y).toBeGreaterThanOrEqual(0);
    expect(band.y + band.height).toBeLessThanOrEqual(box.y + 2);
    await sheet.getByRole('button', { name: 'Next pick' }).click();
    await expect(sheet).toContainText('Pick 4 of 10');
    await expect(picks(page).nth(3)).toHaveAttribute('aria-pressed', 'true');
    await sheet.getByRole('button', { name: 'Previous pick' }).click();
    await expect(sheet).toContainText('Pick 3 of 10');
    // Open fully, then close with Esc: focus goes back to the card.
    await sheet.getByRole('button', { name: 'Open the pick fully' }).click();
    await expect(sheet.getByRole('button', { name: 'Show the sky above' })).toHaveAttribute('aria-expanded', 'true');
    await page.keyboard.press('Escape');
    await expect(sheet).toBeHidden();
    await expect(picks(page).nth(2)).toBeFocused();
    // The back gesture closes the sheet and leaves the page where it was.
    await picks(page).nth(1).click();
    await expect(page.locator('#pick-detail')).toBeVisible();
    await page.goBack();
    await expect(page.locator('#pick-detail')).toBeHidden();
    await expect(picks(page)).toHaveCount(10);
  });
});
