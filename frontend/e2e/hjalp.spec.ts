import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import { API_PORT } from '../playwright.config'

// Användarmanualen för redaktionen (#241). Bara redaktörer och utgivare når den, läsare får 403. Länkarna till
// redaktionens sidor ska fungera, och axe ska inte hitta några brister.
//
// Skärmbilderna i manualen tas här mot testdata, aldrig mot produktionsdata: SKARMBILDER=1 npx playwright test hjalp

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
const BILDER = fileURLToPath(new URL('../../backend/app/manual/bilder/', import.meta.url))

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()
})

async function loggaIn(page: Page, roll: string | null) {
  await page.request.post('/api/auth/logga-ut')
  if (roll) expect((await page.request.post(`/api/auth/test/${roll}`)).ok()).toBeTruthy()
}

async function manualen(page: Page) {
  const manual = page.getByTestId('manual')
  await expect(manual.getByRole('heading', { name: 'Roller och granskningsflödet', level: 2 })).toBeVisible()
  return manual
}

for (const roll of ['redaktor', 'utgivare']) {
  test(`${roll === 'redaktor' ? 'redaktören' : 'utgivaren'} når manualen från redaktionsmenyn`, async ({ page }) => {
    await loggaIn(page, roll)
    await page.goto('/')
    const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
    await nav.getByRole('link', { name: 'Redaktion' }).click()
    await nav.getByRole('link', { name: 'Användarmanual' }).click()
    await expect(page).toHaveURL(/\/redaktion\/hjalp$/)
    await expect(page.getByRole('heading', { name: 'Användarmanual', level: 1 })).toBeVisible()
    await expect(page).toHaveTitle(/^Användarmanual · Redaktion · Kommunkollen Härnösand$/)
    const manual = await manualen(page)
    await expect(manual.getByRole('heading', { name: 'Datainsamlingen', level: 2 })).toBeVisible()

    // Innehållsförteckningen leder till avsnittet.
    await page.getByRole('navigation', { name: 'Innehåll' }).getByRole('link', { name: 'Kopplingar' }).click()
    await expect(page).toHaveURL(/#kopplingar$/)
    await expect(manual.getByRole('heading', { name: 'Kopplingar', level: 2 })).toBeInViewport()
  })
}

test('läsaren och den som inte är inloggad ser inte manualen, och API:t svarar 403 respektive 401', async ({ page }) => {
  for (const roll of [null, 'lasare']) {
    await loggaIn(page, roll)
    await page.goto('/redaktion/hjalp')
    await expect(page.getByTestId('ej-behorig')).toBeVisible()
    await expect(page.getByTestId('manual')).toHaveCount(0)
    await expect(page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Användarmanual' }))
      .toHaveCount(0)
    expect((await page.request.get('/api/redaktion/hjalp')).status()).toBe(roll ? 403 : 401)
    expect((await page.request.get('/api/redaktion/hjalp/bilder/kopplingar.png')).status()).toBe(roll ? 403 : 401)
  }
})

test('alla länkar till redaktionens sidor fungerar, och skärmbilderna visas', async ({ page }) => {
  await loggaIn(page, 'redaktor+utgivare')
  await page.goto('/redaktion/hjalp')
  const manual = await manualen(page)

  const lankar = await manual.locator('a[href^="/redaktion/"]').evaluateAll((a) => a.map((x) => x.getAttribute('href')!))
  const sidor = [...new Set(lankar)]
  expect(sidor.length).toBeGreaterThanOrEqual(10)
  for (const sida of sidor) {
    await page.goto(sida)
    await expect(page, sida).toHaveURL(new RegExp(`${sida}$`))
    await expect(page.getByRole('heading', { level: 1 }), sida).toBeVisible()
    await expect(page.getByText(/visas bara för/), sida).toHaveCount(0)
  }

  // En länk i texten öppnas i appen, utan att sidan laddas om.
  await page.goto('/redaktion/hjalp')
  await manualen(page)
  await page.evaluate(() => ((window as unknown as { kvar: boolean }).kvar = true))
  await page.getByTestId('manual').getByRole('link', { name: 'Kopplingar' }).first().click()
  await expect(page).toHaveURL(/\/redaktion\/kopplingar$/)
  expect(await page.evaluate(() => (window as unknown as { kvar?: boolean }).kvar)).toBe(true)

  await page.goto('/redaktion/hjalp')
  const bilder = (await manualen(page)).locator('img')
  expect(await bilder.count()).toBeGreaterThan(0)
  for (const bild of await bilder.all()) {
    await bild.scrollIntoViewIfNeeded()
    await expect(bild).toHaveAttribute('alt', /\S/)
    await expect.poll(() => bild.evaluate((b: HTMLImageElement) => b.complete && b.naturalWidth)).toBeGreaterThan(0)
  }
})

for (const lage of ['light', 'dark'] as const) {
  test(`axe: Användarmanual i ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: lage })
    await page.clock.setFixedTime(new Date('2026-11-20T12:00:00+01:00'))
    await loggaIn(page, 'redaktor+utgivare')
    await page.goto('/redaktion/hjalp')
    await manualen(page)
    await page.waitForLoadState('networkidle')
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
    const fel = violations.map((v) => ({ regel: v.id, hjalp: v.help, element: v.nodes.map((n) => n.target.join(' ')) }))
    expect(fel).toEqual([])
  })
}

// Skärmbilderna i manualen. Körs bara med SKARMBILDER=1 och skriver till backend/app/manual/bilder/.
test.describe('skärmbilder till manualen', () => {
  test.skip(!process.env.SKARMBILDER, 'sätt SKARMBILDER=1 för att ta skärmbilderna')
  test.use({ viewport: { width: 1280, height: 900 }, colorScheme: 'light' })

  /** Manualen visar inga e-postadresser, inte heller testkontons. De byts mot rollen innan bilden tas. */
  async function utanEpost(page: Page) {
    await page.locator('main').evaluate((main) => {
      const gang = document.createTreeWalker(main, NodeFilter.SHOW_TEXT)
      for (let n = gang.nextNode(); n; n = gang.nextNode()) {
        n.textContent = n.textContent!.replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, 'redaktören')
      }
    })
    await expect(page.locator('main')).not.toContainText('@')
  }

  async function bild(page: Page, namn: string, omrade = page.locator('main')) {
    await page.waitForLoadState('networkidle')
    await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
    await utanEpost(page)
    await omrade.screenshot({ path: `${BILDER}${namn}.png`, animations: 'disabled' })
  }

  /** Bara toppen av sidan, så att bilden inte blir för lång. */
  async function topp(page: Page, namn: string, hojd = 640) {
    await page.waitForLoadState('networkidle')
    await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
    await utanEpost(page)
    const ruta = await page.locator('main').boundingBox()
    await page.screenshot({
      path: `${BILDER}${namn}.png`,
      animations: 'disabled',
      clip: { x: ruta!.x, y: ruta!.y, width: ruta!.width, height: Math.min(hojd, ruta!.height) },
    })
  }

  test('ta skärmbilderna', async ({ page }) => {
    await page.clock.setFixedTime(new Date('2026-11-20T12:00:00+01:00'))
    await loggaIn(page, 'redaktor+utgivare')

    await page.goto('/politik?organ=KF')
    await page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByRole('rowheader').getByRole('link').click()
    await expect(page).toHaveURL(/\/politik\/sammantraden\/\d+$/)
    const granskning = page.getByRole('region', { name: 'Granskning för redaktionen' })
    await bild(page, 'protokollgranskning', granskning)

    await page.locator('[data-testid="behandling"][data-paragraf="3"]').getByRole('link').first().click()
    await expect(page).toHaveURL(/\/paragraf\/3$/)
    await bild(page, 'rattelseformular', page.getByRole('region', { name: 'Rätta en uppgift' }))

    for (const [sida, namn] of [
      ['/redaktion/kopplingar', 'kopplingar'],
      ['/redaktion/partitillhorighet', 'partitillhorighet'],
      ['/redaktion/att-anmala', 'att-anmala'],
      ['/redaktion/budgetutkast', 'budgetutkast'],
      ['/datakallor', 'datakallor'],
    ]) {
      await page.goto(sida)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await topp(page, namn)
    }
  })
})
