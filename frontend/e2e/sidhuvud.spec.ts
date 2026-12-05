import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// Sidhuvudet (#251): sökrutan till vänster med snabbtangenten /, en kort statusrad med panel, temaknappen som
// ikon, högtidsraden på en egen rad och en gemensam behållare för sidhuvudet, innehållet och sidfoten.

const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

/** En dag utan högtidstema, så att högtidsraden inte visas av en slump. */
async function oppna(page: Page, sokvag = '/', iso = '2026-11-20T12:00:00+01:00') {
  await page.clock.setFixedTime(new Date(iso))
  await page.goto(sokvag)
  await expect(page.getByTestId('statusindikator')).toBeVisible()
}

/** Vänster- och högerkanten på ett elements innehåll, utan utfyllnad. */
async function innehallskanter(page: Page, valjare: string) {
  return page.locator(valjare).evaluate((el) => {
    const r = el.getBoundingClientRect()
    const s = getComputedStyle(el)
    return { vanster: r.left + parseFloat(s.paddingLeft), hoger: r.right - parseFloat(s.paddingRight) }
  })
}

async function kanter(page: Page, valjare: string) {
  const r = (await page.locator(valjare).boundingBox())!
  return { vanster: r.x, hoger: r.x + r.width }
}

for (const bredd of [1280, 1440, 1920]) {
  test(`sidhuvudet, innehållet och sidfoten linjerar vid ${bredd} px`, async ({ page }) => {
    await page.setViewportSize({ width: bredd, height: 900 })
    await oppna(page, '/ekonomi')
    const huvud = await innehallskanter(page, '.huvudrad')
    const main = await innehallskanter(page, 'main')
    const fot = await innehallskanter(page, '[data-testid="sidfot"]')
    expect(huvud).toEqual(main)
    expect(fot).toEqual(main)
    // Sökrutan står längst till vänster och temaknappen längst till höger i samma behållare.
    expect((await kanter(page, 'form[role="search"]')).vanster).toBeCloseTo(main.vanster, 0)
    expect((await kanter(page, '[data-testid="temavaljare"]')).hoger).toBeCloseTo(main.hoger, 0)
    // Behållaren är högst 1440 px och vänsterställd mot sidomenyn.
    const nav = (await page.locator('#navigering').boundingBox())!
    expect(main.vanster - (nav.x + nav.width)).toBeCloseTo(48, 0)
    expect(main.hoger - main.vanster).toBeLessThanOrEqual(1440 - 2 * 48)
    // Sökrutan är högst 560 px och statusraden står mellan den och temaknappen.
    const sok = (await page.locator('form[role="search"]').boundingBox())!
    expect(sok.width).toBeLessThanOrEqual(560)
    const status = (await page.getByTestId('statusknapp').boundingBox())!
    expect(status.x).toBeGreaterThan(sok.x + sok.width)
    await expect(page.getByTestId('statusknapp')).toContainText(/Uppdaterad|Delvis inaktuell|Ingen insamling än/)
    // Den blå bakgrunden går över hela bredden.
    const sidhuvud = (await page.getByTestId('sidhuvud').boundingBox())!
    expect(Math.round(sidhuvud.x + sidhuvud.width)).toBe(bredd)
  })
}

test('smal skärm: Meny, statusikonen och temaknappen på en rad, sökrutan i full bredd under', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await oppna(page, '/ekonomi')
  const meny = (await page.getByTestId('menyknapp').boundingBox())!
  const status = (await page.getByTestId('statusknapp').boundingBox())!
  const tema = (await page.getByTestId('temavaljare').boundingBox())!
  const sok = (await page.locator('form[role="search"]').boundingBox())!
  // Rad 1.
  expect(Math.abs(status.y + status.height / 2 - (meny.y + meny.height / 2))).toBeLessThan(4)
  expect(Math.abs(tema.y + tema.height / 2 - (meny.y + meny.height / 2))).toBeLessThan(4)
  expect(status.width).toBeLessThanOrEqual(44) // bara ikonen
  await expect(page.getByTestId('statusknapp')).toHaveAccessibleName(/^Datainsamlingens status: /)
  // Rad 2: sökrutan i full bredd, linjerad med innehållet.
  expect(sok.y).toBeGreaterThan(meny.y + meny.height)
  const main = await innehallskanter(page, 'main')
  expect(sok.x).toBeCloseTo(main.vanster, 0)
  expect(sok.x + sok.width).toBeCloseTo(main.hoger, 0)
  expect(main.vanster).toBeCloseTo(16, 0)
  expect(await innehallskanter(page, '.huvudrad')).toEqual(main)
  expect(await innehallskanter(page, '[data-testid="sidfot"]')).toEqual(main)
  // Statusikonen öppnar samma panel.
  await page.getByTestId('statusknapp').click()
  await expect(page.getByTestId('statusindikator-panel')).toBeInViewport({ ratio: 1 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})

// Pekskärm (#261): under 900 px är sidhuvudets knappar 44 × 44 px och sökfältet har 16 px text, så att iOS Safari
// inte zoomar in. Sidhuvudet på dator är oförändrat.
test('smal skärm: sidhuvudets knappar är 44 × 44 px och sökfältet har 16 px text', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  // Inloggad, så att notisikonen syns.
  expect((await page.request.post('/api/auth/test/redaktor')).ok()).toBeTruthy()
  await oppna(page, '/ekonomi')
  await expect(page.getByTestId('notisknapp')).toBeVisible()
  for (const id of ['menyknapp', 'statusknapp', 'notisknapp', 'temavaljare']) {
    const ruta = (await page.getByTestId(id).boundingBox())!
    expect(Math.round(ruta.height), `${id} höjd`).toBe(44)
    expect(Math.round(ruta.width), `${id} bredd`).toBeGreaterThanOrEqual(44)
  }
  for (const id of ['statusknapp', 'notisknapp', 'temavaljare']) {
    expect(Math.round((await page.getByTestId(id).boundingBox())!.width), `${id} bredd`).toBe(44)
  }
  const falt = page.getByTestId('sokruta')
  expect(Math.round((await falt.boundingBox())!.height)).toBe(44)
  expect(Math.round((await page.getByTestId('sokruta-knapp').boundingBox())!.height)).toBe(40)
  await expect(falt).toHaveCSS('font-size', '16px')
  // Menyns stängknapp.
  await page.getByTestId('menyknapp').click()
  const stang = page.getByRole('button', { name: 'Stäng menyn' })
  await expect(stang).toBeVisible()
  const ruta = (await stang.boundingBox())!
  expect([Math.round(ruta.width), Math.round(ruta.height)]).toEqual([44, 44])
})

test('bred skärm: sidhuvudets knappar och sökfältet är oförändrade', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await oppna(page, '/ekonomi')
  const tema = (await page.getByTestId('temavaljare').boundingBox())!
  expect([Math.round(tema.width), Math.round(tema.height)]).toEqual([36, 36])
  const falt = page.getByTestId('sokruta')
  expect(Math.round((await falt.boundingBox())!.height)).toBe(36)
  await expect(falt).toHaveCSS('font-size', '14px')
})

// Översiktens bild (#261): under 900 px har den sidmarginalen 16 px, så att sidan ryms och bilden inte täcker sökrutan.
test('smal skärm: Översikt ryms i 390 px och bilden täcker inte sökrutan', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await oppna(page, '/')
  await expect(page.locator('.platsbild img')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  const tacks = await page.getByTestId('sokruta').evaluate((falt) => {
    const r = falt.getBoundingClientRect()
    const y = r.bottom - 1
    const fel: string[] = []
    for (let x = r.left + 4; x < r.right - 4; x += 20) {
      const el = document.elementFromPoint(x, y)
      if (!el || !falt.closest('form')!.contains(el)) fel.push(`${Math.round(x)}: ${el?.outerHTML.slice(0, 60)}`)
    }
    return fel
  })
  expect(tacks).toEqual([])
  const bild = (await page.locator('.platsbild').boundingBox())!
  expect(Math.round(bild.height)).toBe(120)
  expect(Math.round(bild.x)).toBe(0)
  expect(Math.round(bild.width)).toBe(390)
})

test('statuspanelen öppnas med knappen och stängs med Esc och vid klick utanför', async ({ page }) => {
  await oppna(page, '/ekonomi')
  const knapp = page.getByTestId('statusknapp')
  const panel = page.getByTestId('statusindikator-panel')
  await expect(knapp).toHaveAttribute('aria-expanded', 'false')
  await expect(knapp).toHaveAttribute('aria-controls', 'statusindikator-panel')
  await expect(panel).toBeHidden()

  await knapp.click()
  await expect(knapp).toHaveAttribute('aria-expanded', 'true')
  await expect(panel).toBeVisible()
  await expect(panel.getByRole('link', { name: 'Visa datakällor' })).toBeVisible()

  // Esc stänger panelen och fokus går tillbaka till knappen.
  await panel.getByRole('link', { name: 'Visa datakällor' }).focus()
  await page.keyboard.press('Escape')
  await expect(panel).toBeHidden()
  await expect(knapp).toHaveAttribute('aria-expanded', 'false')
  await expect(knapp).toBeFocused()

  // Klick utanför stänger.
  await knapp.click()
  await expect(panel).toBeVisible()
  await page.getByRole('heading', { level: 1 }).click()
  await expect(panel).toBeHidden()

  // Länken leder till Datakällor och panelen stängs.
  await knapp.click()
  await panel.getByRole('link', { name: 'Visa datakällor' }).click()
  await expect(page).toHaveURL(/\/datakallor$/)
  await expect(panel).toBeHidden()
})

test('snabbtangenten / sätter fokus i sökrutan när man inte skriver i ett fält', async ({ page }) => {
  await oppna(page, '/ekonomi')
  const falt = page.getByTestId('sokruta')
  await expect(falt).toHaveAttribute('aria-keyshortcuts', '/')
  await expect(page.locator('form[role="search"] kbd')).toHaveText('/')
  await page.keyboard.press('/')
  await expect(falt).toBeFocused()
  await expect(falt).toHaveValue('')
  // I sökrutan är / ett vanligt tecken.
  await page.keyboard.type('a/b')
  await expect(falt).toHaveValue('a/b')

  // Inte heller i andra textfält tar / fokus.
  await page.goto('/sok')
  const sidansFalt = page.getByTestId('sokfalt')
  await sidansFalt.fill('x')
  await sidansFalt.press('/')
  await expect(sidansFalt).toHaveValue('x/')
  await expect(sidansFalt).toBeFocused()
})

test('sökknappen är en ikon med etiketten Sök, och Enter söker', async ({ page }) => {
  await oppna(page, '/ekonomi')
  const knapp = page.getByTestId('sokruta-knapp')
  await expect(knapp).toHaveAccessibleName('Sök')
  await expect(knapp).toHaveText('')
  await page.getByTestId('sokruta').fill('budget')
  await knapp.click()
  await expect(page).toHaveURL(/\/sok\?q=budget$/)
})

test('temaknappen är en ikon med etikett och tooltip', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' })
  await oppna(page, '/ekonomi')
  const knapp = page.getByTestId('temavaljare')
  await expect(knapp).toHaveText('')
  await expect(knapp).toHaveAccessibleName('Byt till mörkt läge')
  await expect(knapp).toHaveAttribute('title', 'Byt till mörkt läge')
  await knapp.click()
  await expect(knapp).toHaveAccessibleName('Byt till ljust läge')
  await expect(knapp).toHaveAttribute('title', 'Byt till ljust läge')
})

test('på sidan Sök visas inte sidhuvudets sökruta', async ({ page }) => {
  await oppna(page, '/sok')
  await expect(page.getByTestId('sokruta')).toHaveCount(0)
  await expect(page.getByRole('search', { name: 'Sök på plattformen' })).toHaveCount(0)
  await expect(page.getByTestId('sokfalt')).toBeVisible()
  // Statusen och temaknappen står kvar till höger.
  const main = await innehallskanter(page, 'main')
  expect((await kanter(page, '[data-testid="temavaljare"]')).hoger).toBeCloseTo(main.hoger, 0)
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Ekonomi' }).first().click()
  await expect(page.getByTestId('sokruta')).toBeVisible()
})

test('högtidsraden står på en egen rad under sidhuvudets rad, linjerad med innehållet', async ({ page }) => {
  await oppna(page, '/ekonomi', '2026-03-01T09:00:00+01:00')
  const rad = page.getByTestId('hogtidsrad')
  await expect(rad).toContainText('dagar kvar till Härnösands dag')
  const r = (await rad.boundingBox())!
  const huvudrad = (await page.locator('.huvudrad').boundingBox())!
  const sidhuvud = (await page.getByTestId('sidhuvud').boundingBox())!
  expect(r.y).toBeGreaterThanOrEqual(huvudrad.y + huvudrad.height)
  expect(r.y + r.height).toBeLessThanOrEqual(sidhuvud.y + sidhuvud.height)
  expect(r.x).toBeCloseTo((await innehallskanter(page, 'main')).vanster, 0)
  // Vit på blått.
  const farg = await rad.evaluate((el) => getComputedStyle(el).color)
  expect(farg).toBe('rgb(255, 255, 255)')
})

for (const tema of ['light', 'dark'] as const) {
  for (const bredd of [1440, 375]) {
    test(`axe utan fel i sidhuvudet med statuspanelen öppen, ${tema === 'light' ? 'ljust' : 'mörkt'} läge, ${bredd} px`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: bredd, height: 900 })
      await page.emulateMedia({ colorScheme: tema })
      await oppna(page, '/ekonomi', '2026-03-01T09:00:00+01:00')
      await page.getByTestId('statusknapp').click()
      await expect(page.getByTestId('statusindikator-panel')).toBeVisible()
      const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include('header').analyze()
      expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
      await page.screenshot({ path: `test-results/sidhuvud-${tema}-${bredd}.png` })
    })
  }
}
