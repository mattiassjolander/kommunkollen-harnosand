import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Valnämnden och överförmyndarnämnden (#355).
const api = `http://127.0.0.1:${API_PORT}`

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-ofn', 'harnosand-protokoll-val', 'harnosand-sammantradesplaner']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
})

for (const tema of ['light', 'dark'] as const) {
  test(`sidorna klarar axe i ${tema === 'light' ? 'ljust' : 'mörkt'} läge`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: tema })
    for (const [sida, vantar] of [
      ['/politik?organ=OFN', 'gemensam-namnd'],
      ['/politik/statistik', 'utanfor-summor'],
      ['/politik/topplistor', 'utanfor-summor'],
      ['/politik/voteringar?organ=alla', 'utanfor-summor'],
      ['/politik/kalender?vy=manad&datum=2026-12-18', 'teckenforklaring'],
    ]) {
      await page.goto(sida)
      await expect(page.getByTestId(vantar)).toBeVisible()
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
      expect(violations, sida).toEqual([])
    }
  })
}

test('överförmyndarnämndens sammanträde förklarar nämnden och visar sekretess utan beslut', async ({ page }) => {
  await page.goto('/politik?organ=OFN')
  await expect(page.getByTestId('gemensam-namnd')).toContainText('Härnösands och Kramfors kommuner')
  await page.locator('[data-testid=sammantrade][data-datum="2023-01-27"]').getByRole('link').first().click()
  await expect(page.getByTestId('gemensam-namnd')).toBeVisible()
  const par = page.locator('[data-testid=behandling][data-paragraf="14"]')
  await expect(par.getByTestId('sekretess')).toHaveText('Ärendet omfattas av sekretess')
  await expect(par.getByTestId('beslutstext')).toHaveCount(0)
  await expect(page.getByTestId('avvikelser')).toHaveCount(0)
})

test('nämnden räknas inte in i alla organ men går att välja', async ({ page }) => {
  await page.goto('/politik/statistik')
  await expect(page.getByTestId('utanfor-summor')).toContainText('Överförmyndarnämnden räknas inte in')
  await expect(page.locator('[data-testid=statistikrad][data-organ=OFN]')).toHaveCount(0)
  await page.getByTestId('filter-organ').selectOption('OFN')
  await expect(page.locator('[data-testid=statistikrad][data-organ=OFN]').first()).toBeVisible()
  await expect(page.getByTestId('utanfor-summor')).toHaveCount(0)
})

test('kalendern har eget flöde för överförmyndarnämnden men inte för valnämnden', async ({ page }) => {
  await page.goto('/politik/kalender?vy=lista&organ=OFN')
  await page.getByTestId('prenumerera-knapp').click()
  await expect(page.getByTestId('prenumerera')).toHaveAttribute('data-flode', 'overformyndarnamnden')
  await expect(page.getByTestId('kommande').locator('[data-datum^="2027"]')).toHaveCount(11)
  await page.getByTestId('organfilter').selectOption('VAL')
  await expect(page.getByTestId('inget-flode')).toBeVisible()
  await expect(page.getByTestId('webcal')).toHaveCount(0)
})

for (const tema of ['light', 'dark'] as const) {
  test(`en paragraf utan text länkar till kommunens protokoll, ${tema === 'light' ? 'ljust' : 'mörkt'} läge`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: tema })
    // Ingen inspelad paragraf är utelämnad, så svaren från API:t ändras här.
    await page.route(/\/api\/sammantraden\/\d+(\/behandlingar\/11)?$/, async (route) => {
      const svar = await route.fetch()
      const d = await svar.json()
      const b = d.behandlingar?.find((x: { paragraf: number }) => x.paragraf === 11) ?? d
      Object.assign(b, { text_utelamnad: true, beslut: null, inledning: null, att_satser: [] })
      ;(d.protokoll ?? d.sammantrade.protokoll).kopia = null
      await route.fulfill({ response: svar, json: d })
    })
    await page.goto('/politik?organ=OFN')
    await page.locator('[data-testid=sammantrade][data-datum="2023-01-27"]').getByRole('link').first().click()
    const par = page.locator('[data-testid=behandling][data-paragraf="11"]')
    const kontrollera = async (rad: ReturnType<typeof page.getByTestId>) => {
      await expect(rad).toHaveText('Paragrafens text visas inte här. Den finns i kommunens protokoll.')
      await expect(rad.getByRole('link')).toHaveAttribute('href', /^https:\/\/harnosand\.se\/.+\.pdf/)
      await expect(page.getByTestId('kopia')).toHaveCount(0)
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
      expect(violations).toEqual([])
    }
    await kontrollera(par.getByTestId('text-utelamnad'))
    await par.getByRole('link').first().click()
    await expect(page).toHaveURL(/paragraf\/11$/)
    await kontrollera(page.getByTestId('text-utelamnad'))
  })
}
