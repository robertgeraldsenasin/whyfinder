import { type CDPSession, expect, type Page, test } from '@playwright/test';

/**
 * The sky's camera on a phone (#102): it must never get stuck. Two fingers zoom it either way, the
 * buttons zoom and recentre it, choosing another pick keeps your zoom but brings the pick into view,
 * a tapped star's card stays on the screen, a pinch-zoomed page can always be pinched back out, and
 * turning the phone fits the stars to the new band.
 */

async function dealt(page: Page): Promise<void> {
  await page.goto('./');
  const preset = page.getByRole('button', { name: /Survival crews/ });
  await expect(preset).toBeEnabled({ timeout: 30_000 });
  await preset.click();
  const skip = page.getByRole('button', { name: 'Skip' });
  // The show may end on its own while the click waits: then there is nothing to skip.
  await skip.click({ timeout: 5_000 }).catch(() => undefined);
  await expect(page.locator('button.marker')).toHaveCount(10, { timeout: 15_000 });
  // A phone turns the Ace's card over in its sheet once the show is over: close it.
  await expect(page.locator('#pick-detail')).toBeVisible({ timeout: 8_000 });
  const close = page.getByRole('button', { name: 'Close the pick' });
  if (await close.count()) await close.click();
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
  await settled(page);
}

/** Mean distance between the picks' markers on screen: bigger when zoomed in. */
const spread = (page: Page) =>
  page.evaluate(() => {
    const c = [...document.querySelectorAll('button.marker')].map((m) => {
      const r = m.getBoundingClientRect();
      return [r.left + r.width / 2, r.top + r.height / 2];
    });
    let sum = 0;
    let n = 0;
    for (let i = 0; i < c.length; i++)
      for (let j = i + 1; j < c.length; j++) {
        sum += Math.hypot(c[i][0] - c[j][0], c[i][1] - c[j][1]);
        n++;
      }
    return sum / Math.max(1, n);
  });

/** Wait for the camera's spring to come to rest (the markers stop moving). */
async function settled(page: Page): Promise<number> {
  let last = -1;
  for (let k = 0; k < 40; k++) {
    const s = await spread(page);
    if (Math.abs(s - last) < 0.5) return s;
    last = s;
    await page.waitForTimeout(120);
  }
  return last;
}

/** A spot in the sky's band with bare sky (no marker, no control) for `gap` px either side. */
const bareSky = (page: Page, gap: number) =>
  page.evaluate((g) => {
    const band = document.querySelector('[data-stage]')!.getBoundingClientRect();
    for (let y = band.top + band.height * 0.35; y < band.bottom - 20; y += 9) {
      for (let x = band.left + g + 10; x < band.right - g - 60; x += 9) {
        const ok = [x - g, x, x + g].every((px) => document.elementFromPoint(px, y)?.classList.contains('atlas'));
        if (ok) return { x, y };
      }
    }
    return null;
  }, gap);

async function pinch(cdp: CDPSession, page: Page, at: { x: number; y: number }, from: number, to: number): Promise<void> {
  const points = (d: number) => [
    { x: at.x - d / 2, y: at.y, id: 0 },
    { x: at.x + d / 2, y: at.y, id: 1 },
  ];
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: points(from) });
  for (let i = 1; i <= 10; i++) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: points(from + ((to - from) * i) / 10) });
    await page.waitForTimeout(16);
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
}

test.describe('on a phone', () => {
  test.skip(({ isMobile }) => !isMobile, 'phone gestures');

  test('two fingers zoom the sky in and back out, and the page does not zoom', async ({ page }) => {
    await dealt(page);
    const cdp = await page.context().newCDPSession(page);
    const at = await bareSky(page, 100);
    expect(at, 'a bare patch of sky to pinch').not.toBeNull();
    const before = await settled(page);
    await pinch(cdp, page, at!, 60, 200);
    const zoomedIn = await settled(page);
    expect(zoomedIn).toBeGreaterThan(before * 1.6);
    expect(await page.evaluate(() => window.visualViewport?.scale ?? 1)).toBeCloseTo(1, 2);
    // The second pinch may start on a pick's marker now that the stars have spread: it still pinches.
    await pinch(cdp, page, at!, 200, 30);
    expect(await settled(page)).toBeLessThan(zoomedIn / 2);
  });

  test('the buttons zoom and recentre, and recentring puts every pick back in the band', async ({ page }) => {
    await dealt(page);
    const framed = await settled(page);
    const zoomIn = page.getByRole('button', { name: 'Zoom in' });
    await zoomIn.click();
    await zoomIn.click();
    expect(await settled(page)).toBeGreaterThan(framed * 2);
    await page.getByRole('button', { name: 'Recentre the sky' }).click();
    expect(Math.abs((await settled(page)) - framed)).toBeLessThan(framed * 0.05);
    const inBand = await page.evaluate(() => {
      const band = document.querySelector('[data-stage]')!.getBoundingClientRect();
      return [...document.querySelectorAll('button.marker')].every((m) => {
        const r = m.getBoundingClientRect();
        const x = r.left + r.width / 2;
        const y = r.top + r.height / 2;
        return x >= band.left && x <= band.right && y >= band.top && y <= band.bottom;
      });
    });
    expect(inBand).toBe(true);
    await page.getByRole('button', { name: 'Zoom out' }).click();
    expect(await settled(page)).toBeLessThan(framed);
  });

  test('choosing another pick keeps your zoom and brings that pick into view', async ({ page }) => {
    await dealt(page);
    const zoomIn = page.getByRole('button', { name: 'Zoom in' });
    await zoomIn.click();
    const zoomed = await settled(page);
    const list = page.getByRole('region', { name: 'Your picks' }).getByRole('button');
    await list.nth(7).click();
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    const after = await settled(page);
    // Zoom kept (or eased out a little to fit the reasons), not thrown back to the starting frame.
    expect(after).toBeGreaterThan(zoomed * 0.6);
    const visible = await page.evaluate(() => {
      const band = document.querySelector('[data-stage]')!.getBoundingClientRect();
      const r = document.querySelector('button.marker[aria-pressed="true"]')!.getBoundingClientRect();
      const x = r.left + r.width / 2;
      const y = r.top + r.height / 2;
      return x > band.left && x < band.right && y > band.top && y < band.bottom;
    });
    expect(visible).toBe(true);
  });

  test("a tapped star's card stays on the screen, even at the edge", async ({ page }) => {
    await dealt(page);
    const target = await page.evaluate(() => {
      const band = document.querySelector('[data-stage]')!.getBoundingClientRect();
      // The rightmost bare spot near the band's right edge: tapping it opens the nearest star.
      for (let x = band.right - 30; x > band.left + band.width * 0.6; x -= 6)
        for (let y = band.top + 60; y < band.bottom - 30; y += 6)
          if (document.elementFromPoint(x, y)?.classList.contains('atlas')) return { x, y };
      return null;
    });
    expect(target).not.toBeNull();
    // Zoom in so stars are spread out, then tap stars near the right edge until one opens.
    for (let k = 0; k < 3; k++) await page.getByRole('button', { name: 'Zoom in' }).click();
    await settled(page);
    let opened = false;
    for (let dy = 0; dy < 200 && !opened; dy += 7) {
      await page.touchscreen.tap(target!.x, target!.y + dy);
      opened = await page.getByRole('dialog').isVisible();
      if (!opened) await page.waitForTimeout(350); // not a double tap
    }
    expect(opened, 'a star near the right edge').toBe(true);
    await page.waitForTimeout(400);
    const box = (await page.getByRole('dialog').boundingBox())!;
    const vw = page.viewportSize()!.width;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(vw);
  });

  test('a pinch-zoomed page hands pinches on the sky back to the browser', async ({ page }) => {
    await dealt(page);
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Emulation.setPageScaleFactor', { pageScaleFactor: 2 });
    await expect.poll(() => page.evaluate(() => getComputedStyle(document.querySelector('.atlas')!).touchAction)).toBe('manipulation');
    await cdp.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 });
    await expect.poll(() => page.evaluate(() => getComputedStyle(document.querySelector('.atlas')!).touchAction)).toBe('pan-y');
  });

  test('turning the phone fits the picks to the new band', async ({ page }) => {
    await dealt(page);
    const { width, height } = page.viewportSize()!;
    await page.setViewportSize({ width: height, height: width });
    await page.waitForTimeout(300);
    await settled(page);
    const inBand = await page.evaluate(() => {
      const band = document.querySelector('[data-stage]')!.getBoundingClientRect();
      const pts = [...document.querySelectorAll('button.marker')].map((m) => {
        const r = m.getBoundingClientRect();
        return [r.left + r.width / 2, r.top + r.height / 2];
      });
      return pts.filter(([x, y]) => x >= band.left - 2 && x <= band.right + 2 && y >= band.top - 2 && y <= band.bottom + 2).length;
    });
    expect(inBand).toBe(10);
  });
});

test.describe('with a mouse and keys', () => {
  test.skip(({ isMobile }) => isMobile, 'desktop input');

  test('the wheel zooms, + and − zoom, and 0 recentres', async ({ page }) => {
    await dealt(page);
    const framed = await settled(page);
    const band = (await page.locator('.stage[data-stage]').boundingBox())!;
    await page.mouse.move(band.x + band.width / 2, band.y + band.height / 2);
    await page.mouse.wheel(0, -400);
    const wheeled = await settled(page);
    expect(wheeled).toBeGreaterThan(framed * 1.3);
    await page.locator('body').click({ position: { x: 5, y: 5 } });
    await page.keyboard.press('0');
    expect(Math.abs((await settled(page)) - framed)).toBeLessThan(framed * 0.05);
    await page.keyboard.press('+');
    expect(await settled(page)).toBeGreaterThan(framed * 1.3);
    await page.keyboard.press('-');
    await page.keyboard.press('-');
    expect(await settled(page)).toBeLessThan(framed);
  });
});
