import { expect, type Page, test } from '@playwright/test';

/**
 * Phone checks (#102): what broke on a real phone and what the desktop-shaped tests missed. A tap
 * must reach the control drawn under the finger, the chosen star must sit in the sky's band, the
 * sky must let the page scroll, and a tapped card must show its detail.
 */
test.skip(({ isMobile }) => !isMobile, 'phone layouts only');

async function dealt(page: Page): Promise<void> {
  await page.goto('./');
  const preset = page.getByRole('button', { name: /Survival crews/ });
  await expect(preset).toBeEnabled({ timeout: 30_000 });
  await preset.click();
  const skip = page.getByRole('button', { name: 'Skip' });
  // The show may end on its own while the click waits: then there is nothing to skip.
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
  await expect(picks(page)).toHaveCount(10, { timeout: 15_000 });
  // A phone turns the Ace's card over in its sheet once the show is over: close it.
  await expect(page.locator('#pick-detail')).toBeVisible({ timeout: 8_000 });
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
}

const picks = (page: Page) => page.getByRole('region', { name: 'Your picks' }).getByRole('button');

/** Visible controls whose centre is on the screen but whose tap lands on something else. */
async function missedTaps(page: Page): Promise<string[]> {
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))));
  return page.evaluate(() => {
    const sel = 'a[href],button,input,select,textarea,[role=button],[role=option],[role=radio],[role=link]';
    const out: string[] = [];
    const band = document.querySelector('[data-stage]')?.getBoundingClientRect();
    for (const el of document.querySelectorAll<HTMLElement>(sel)) {
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1 || el.closest('[aria-hidden="true"],[inert]')) continue;
      const s = getComputedStyle(el);
      if (s.visibility === 'hidden' || Number(s.opacity) === 0) continue;
      const x = r.left + r.width / 2;
      const y = r.top + r.height / 2;
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue;
      // A pick's marker outside the sky's band sits behind the panels with its star: covered, rightly.
      if (el.classList.contains('marker') && band && (y < band.top || y > band.bottom)) continue;
      // The tabs stay at the top as the page scrolls: what passes under them is covered, rightly.
      const bar = document.querySelector('[role="tablist"]')?.getBoundingClientRect();
      if (bar && !el.closest('[role="tablist"]') && y >= bar.top && y <= bar.bottom) continue;
      const hit = document.elementFromPoint(x, y);
      // Two picked stars closer than a marker overlap on a dense map; either tap is a pick.
      if (el.classList.contains('marker') && hit?.classList.contains('marker')) continue;
      if (!hit || !(hit === el || el.contains(hit) || (hit.closest('label') as HTMLLabelElement | null)?.control === el)) {
        out.push(`${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') ?? el.textContent ?? '').trim().slice(0, 40)}" under ${hit?.tagName.toLowerCase()}.${hit?.className}`);
      }
    }
    return out;
  });
}

const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

test('every control takes a tap at its centre, and nothing scrolls sideways', async ({ page }) => {
  await page.goto('./');
  await expect(page.getByRole('button', { name: /Survival crews/ })).toBeEnabled({ timeout: 30_000 });
  expect(await missedTaps(page)).toEqual([]);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  await dealt(page);
  for (const y of [0, 700, 1400, 2100]) {
    await page.evaluate((top) => window.scrollTo({ top, behavior: 'instant' }), y);
    expect(await missedTaps(page)).toEqual([]);
  }
  expect(await sideways(page)).toBeLessThanOrEqual(0);
});

test('a pick chosen while scrolled down is centred in the sky when you scroll back', async ({ page }) => {
  await dealt(page);
  await picks(page).nth(6).scrollIntoViewIfNeeded();
  await picks(page).nth(6).click();
  await page.waitForTimeout(800);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
  await expect
    .poll(
      () =>
        page.evaluate(() => {
          const band = document.querySelector('.stage[data-stage]')!.getBoundingClientRect();
          const m = document.querySelector('button.marker[aria-pressed="true"]')!.getBoundingClientRect();
          const x = m.left + m.width / 2;
          const y = m.top + m.height / 2;
          return x > band.left && x < band.right && y > band.top && y < band.bottom;
        }),
      { timeout: 6_000 },
    )
    .toBe(true);
});

test('a swipe on the sky scrolls the page', async ({ page }) => {
  await dealt(page);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
  const band = await page.locator('.stage[data-stage]').boundingBox();
  const x = band!.x + band!.width / 2;
  const y = band!.y + band!.height * 0.7;
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
  for (let k = 1; k <= 10; k++) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x, y: y - 22 * k }] });
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(50);
});

test('tapping a card brings its detail into view', async ({ page }) => {
  await dealt(page);
  await picks(page).nth(2).scrollIntoViewIfNeeded();
  await picks(page).nth(2).click();
  await expect(page.locator('#pick-detail')).toBeInViewport({ timeout: 5_000 });
  await expect(page.locator('#pick-detail')).toContainText('Pick 3 of 10');
});

test.describe('held sideways', () => {
  test.use({ viewport: { width: 915, height: 412 } });

  test('one column, and every tap reaches what it touches', async ({ page }) => {
    await dealt(page);
    const sky = await page.locator('.stage[data-stage]').boundingBox();
    const hand = await page.getByRole('region', { name: 'Your picks' }).boundingBox();
    expect(hand!.y).toBeGreaterThan(sky!.y + sky!.height - 1); // the hand sits below the sky
    for (const y of [0, 500, 1000, 1500]) {
      await page.evaluate((top) => window.scrollTo({ top, behavior: 'instant' }), y);
      expect(await missedTaps(page)).toEqual([]);
    }
    expect(await sideways(page)).toBeLessThanOrEqual(0);
  });

  test("a pick's sheet comes from the side and the band narrows beside it", async ({ page }) => {
    await dealt(page);
    await picks(page).nth(1).click();
    const sheet = page.getByRole('dialog').filter({ has: page.locator('#pick-detail') });
    await expect(sheet).toBeVisible();
    await page.waitForTimeout(500);
    const band = (await page.locator('.stage[data-stage]').boundingBox())!;
    const box = (await sheet.boundingBox())!;
    expect(band.x + band.width).toBeLessThanOrEqual(box.x + 2);
    // The chosen pick is framed in what is left of the band.
    await expect
      .poll(() =>
        page.evaluate(() => {
          const b = document.querySelector('[data-stage]')!.getBoundingClientRect();
          const m = document.querySelector('button.marker[aria-pressed="true"]')!.getBoundingClientRect();
          const x = m.left + m.width / 2;
          return x > b.left && x < b.right;
        }),
      )
      .toBe(true);
    await page.getByRole('button', { name: 'Close the pick' }).click();
    await expect(sheet).toBeHidden();
    await expect.poll(async () => (await page.locator('.stage[data-stage]').boundingBox())!.width).toBeGreaterThan(band.width + 100);
  });
});
