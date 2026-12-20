import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';

/**
 * Quality of life (#122): forgiving search, memory, share links, feedback on picks, another hand,
 * the filters panel, undo, and "/" to search.
 */

const picks = (page: Page) => page.getByRole('region', { name: 'Your picks' }).getByRole('button');
const toast = (page: Page) => page.getByRole('status', { name: 'Notifications' });
const box = (page: Page) => page.getByRole('combobox', { name: 'Add a game or ask in your own words' });
const titles = async (page: Page) =>
  (await picks(page).locator('.name').allTextContents()).map((t) => t.trim());

async function axe(page: Page): Promise<void> {
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))));
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

/** Deal the Survival crews hand, skip the show, and close the Ace's sheet a phone opens. */
async function dealt(page: Page): Promise<void> {
  await page.goto('./');
  const preset = page.getByRole('button', { name: /Survival crews/ });
  await expect(preset).toBeEnabled({ timeout: 30_000 });
  await preset.click();
  await page.getByRole('button', { name: 'Skip' }).click();
  await expect(picks(page)).toHaveCount(10, { timeout: 15_000 });
  await expect(page.locator('#pick-detail')).toBeVisible({ timeout: 8_000 });
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
}

/** Open a pick's detail: beside the sky, or in its sheet on a phone. */
async function open(page: Page, n: number): Promise<void> {
  await picks(page).nth(n).click();
  await expect(page.locator('#pick-detail')).toBeVisible();
}

test('search forgives: trademark signs, numerals, initials and a typo', async ({ page }) => {
  await page.goto('./');
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeEnabled({ timeout: 30_000 });
  for (const [q, want] of [
    ['dark souls 3', /^DARK SOULS™ III/],
    ['rdr2', /^Red Dead Redemption 2/],
    ['baldurs gate 3', /^Baldur's Gate 3/],
    ['stardwe valley', /^Stardew Valley/],
  ] as const) {
    await box(page).fill(q);
    await expect(page.getByRole('option').first()).toHaveAccessibleName(want);
  }
  // Nothing for nonsense, and nothing for one letter.
  await box(page).fill('zzqqxxkk');
  await expect(page.getByRole('option')).toHaveCount(0);
  await box(page).fill('x');
  await expect(page.getByRole('option')).toHaveCount(0);
});

test('"/" goes to the box, but not while you type elsewhere', async ({ page, isMobile }) => {
  test.skip(isMobile, 'a keyboard shortcut');
  await page.goto('./');
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeEnabled({ timeout: 30_000 });
  await page.locator('body').press('/');
  await expect(box(page)).toBeFocused();
  await box(page).press('/');
  await expect(box(page)).toHaveValue('/');
});

test('your sky is remembered: a reload brings the same hand back at once', async ({ page }) => {
  await dealt(page);
  const first = await titles(page);
  await page.reload();
  await expect(picks(page)).toHaveCount(10, { timeout: 30_000 });
  // No show for a returning visitor, and the same ten picks.
  await expect(page.getByRole('button', { name: 'Skip' })).toBeHidden();
  expect(await titles(page)).toEqual(first);
});

test('a share link opens a sky and its filters anywhere, and can be undone', async ({ page }) => {
  await dealt(page);
  // Your own sky is remembered; the link replaces it, with a way back.
  await page.goto('./?sky=620.30,400.12,999999999.5&tag=Puzzle');
  await expect(picks(page)).toHaveCount(10, { timeout: 30_000 });
  await expect(toast(page)).toContainText('You opened a shared sky of 2 games (1 not in this catalogue)');
  await expect(page).not.toHaveURL(/sky=/);
  await expect(page.getByRole('list', { name: 'Filters' }).getByRole('button')).toHaveText(['Puzzle']);
  await page.getByRole('button', { name: 'Back to mine' }).click();
  await page.getByRole('tab', { name: /^Your sky/ }).click();
  await expect(page.getByRole('list', { name: 'Your games and hours played' }).getByRole('listitem')).toHaveCount(3);
});

test('a share link from your sky carries it', async ({ page, context, isMobile }) => {
  test.skip(isMobile, 'the phone opens its share sheet instead');
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await dealt(page);
  await page.getByRole('tab', { name: /^Your sky/ }).click();
  await page.getByRole('button', { name: 'Share your sky' }).click();
  await expect(toast(page)).toContainText('Link copied');
  const link = await page.evaluate(() => navigator.clipboard.readText());
  expect(link).toMatch(/\?sky=252490\.\d+%2C221100\.\d+%2C107410\.\d+$/);
});

test('a pick can be saved, hidden or played, and each can be undone', async ({ page }) => {
  await dealt(page);
  await open(page, 1);
  const pick = (await page.locator('#pick-title').textContent())!.trim();
  // Save for later: kept across a reload, listed in Your sky.
  await page.getByRole('button', { name: 'Save for later' }).click();
  await expect(page.getByRole('button', { name: 'Saved', exact: true })).toHaveAttribute('aria-pressed', 'true');
  // Not for me: gone from the hand, listed in Your sky; Undo brings it back.
  await page.getByRole('button', { name: 'Not for me' }).click();
  await expect(toast(page)).toContainText(`${pick} won't be dealt again.`);
  await expect.poll(() => titles(page)).not.toContain(pick);
  await expect(picks(page)).toHaveCount(10);
  await page.getByRole('button', { name: 'Undo' }).click();
  await expect.poll(() => titles(page)).toContain(pick);
  // Hidden again (a phone's sheet closes with the old hand), then shown again from Your sky.
  const at = (await titles(page)).indexOf(pick);
  if (!(await page.locator('#pick-title').filter({ hasText: pick }).count())) await open(page, at);
  await page.getByRole('button', { name: 'Not for me' }).click();
  await expect.poll(() => titles(page)).not.toContain(pick);
  const sheet = page.getByRole('button', { name: 'Close the pick' });
  if (await sheet.count()) await sheet.click();
  await page.getByRole('tab', { name: /^Your sky/ }).click();
  await expect(page.getByRole('list', { name: 'Saved for later' })).toContainText(pick);
  await expect(page.getByRole('list', { name: 'Not for you' })).toContainText(pick);
  await axe(page);
  await page.reload();
  await page.getByRole('tab', { name: /^Your sky/ }).click();
  await expect(page.getByRole('list', { name: 'Saved for later' })).toContainText(pick);
  await page.getByRole('list', { name: 'Not for you' }).getByRole('button', { name: 'Deal again' }).click();
  await expect(page.getByRole('list', { name: 'Not for you' })).toHaveCount(0);
  // I've played it: the pick joins your sky.
  await page.getByRole('tab', { name: /^Your hand/ }).click();
  await open(page, 0);
  const ace = (await page.locator('#pick-title').textContent())!.trim();
  await page.getByRole('button', { name: "I've played it" }).click();
  await expect(toast(page)).toContainText(`${ace} joined your sky.`);
  await expect(page.getByRole('button', { name: "I've played it" })).toBeDisabled();
  // The hand stays on screen, marked out of date, until you deal the new one.
  await expect(page.getByText('Your sky has changed since this hand was dealt.')).toBeVisible();
  await expect(picks(page)).toHaveCount(10);
  await page.getByRole('button', { name: 'Deal the new hand' }).first().click();
  const skip = page.getByRole('button', { name: 'Skip' });
  // The show may end on its own while the click waits: then there is nothing to skip.
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
  await expect(page.getByText('Your sky has changed since this hand was dealt.')).toBeHidden({ timeout: 15_000 });
  await expect.poll(() => titles(page)).not.toContain(ace);
});

test('another hand deals ten new picks, and the first one comes back', async ({ page }) => {
  await dealt(page);
  const first = await titles(page);
  await page.getByRole('button', { name: 'Deal another hand' }).click();
  const skip = page.getByRole('button', { name: 'Skip' });
  // The show may end on its own while the click waits: then there is nothing to skip.
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
  await expect.poll(async () => (await titles(page)).filter((t) => first.includes(t)).length, { timeout: 15_000 }).toBe(0);
  await expect(picks(page)).toHaveCount(10);
  // A phone turns the new Ace over in its sheet: close it to reach the hand.
  await expect(page.locator('#pick-detail')).toBeVisible({ timeout: 8_000 });
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
  await page.getByRole('button', { name: 'Back to the first hand' }).click();
  // The show may end on its own while the click waits: then there is nothing to skip.
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
  await expect.poll(() => titles(page), { timeout: 15_000 }).toEqual(first);
});

test('the filters panel sets what a description would, with a live count', async ({ page }) => {
  await dealt(page);
  await page.getByRole('button', { name: 'Filters' }).click();
  const dialog = page.getByRole('dialog', { name: 'Filters' });
  await expect(dialog).toBeVisible();
  const count = dialog.locator('.count');
  const all = await count.textContent();
  await dialog.getByRole('radio', { name: 'Under $10' }).check();
  await expect(count).not.toHaveText(all!);
  await axe(page);
  await dialog.getByRole('button', { name: 'Show my picks' }).click();
  await expect(dialog).toBeHidden();
  const skip = page.getByRole('button', { name: 'Skip' });
  // The show may end on its own while the click waits: then there is nothing to skip.
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
  await expect(picks(page)).toHaveCount(10, { timeout: 15_000 });
  await expect(page.locator('#pick-detail')).toBeVisible({ timeout: 8_000 });
  await expect(page.getByRole('list', { name: 'Filters' }).getByRole('button')).toHaveText(['Under $10']);
  await expect(page.getByRole('button', { name: /^Filters\s*1$/ })).toBeVisible();
  // Every pick now costs under $10, as its detail says.
  if (!(await page.getByRole('button', { name: 'Close the pick' }).count())) await open(page, 0);
  await expect(page.locator('#pick-detail .facts')).toContainText(/Free|\$\d(\.\d\d)?\b/);
  // Esc closes the panel without changes; Clear filters empties it.
  const sheet = page.getByRole('button', { name: 'Close the pick' });
  if (await sheet.count()) await sheet.click();
  await page.getByRole('button', { name: /^Filters/ }).click();
  await dialog.getByRole('button', { name: 'Clear filters' }).click();
  await expect(dialog.getByRole('radio', { name: 'Any price' })).toBeChecked();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('list', { name: 'Filters' })).toHaveCount(0);
});

test('removing a game and starting over can both be undone', async ({ page }) => {
  await dealt(page);
  await page.getByRole('tab', { name: /^Your sky/ }).click();
  await page.getByRole('button', { name: 'Remove Rust' }).click();
  await expect(toast(page)).toContainText('Removed Rust.');
  await page.getByRole('button', { name: 'Undo' }).click();
  await expect(page.getByRole('list', { name: 'Your games and hours played' }).getByRole('listitem')).toHaveCount(3);
  await page.getByRole('button', { name: 'Start over' }).click();
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeVisible();
  await page.getByRole('button', { name: 'Undo' }).click();
  await expect(picks(page)).toHaveCount(10);
});

test('a review label shows where Steam has one', async ({ page }) => {
  await dealt(page);
  await open(page, 0);
  await expect(page.locator('#pick-detail .reviews')).toContainText(/(Overwhelmingly|Very|Mostly)? ?(Positive|Mixed|Negative)\s+\d+% of [\d,]+ reviews/);
  await expect(picks(page).first()).toContainText(/\d+% positive/);
});
