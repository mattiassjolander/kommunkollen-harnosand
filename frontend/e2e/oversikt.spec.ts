import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000) // insamlingen tolkar ett femtiotal protokoll
  const api = `http://127.0.0.1:${API_PORT}`
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()
})

test('översikten renderar stat-kort med värde, förändring och källa', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Översikt', level: 1 })).toBeVisible()
  const kort = page.getByTestId('statkort')
  await expect(kort).toHaveCount(8)

  const resultat = page.locator('[data-testid="statkort"][data-matt="scb:ResultKnN:120"]')
  await expect(resultat.getByRole('heading')).toContainText('Årets resultat')
  await expect(resultat.getByTestId('statvarde')).toContainText(/^−?[\d ]+,\d mnkr$/)
  await expect(resultat).toContainText('2025')
  await expect(resultat.getByTestId('statforandring')).toContainText(/[+−][\d ]+,\d mnkr\s*\([+−][\d ]+,\d %\)\s*mot 2024/)
  await expect(resultat.getByTestId('kallrad')).toContainText('Källa: SCB (ResultKnN, post 120)')

  // Nyckeltal i procent: förändringen i procentenheter.
  const soliditet = page.locator('[data-testid="statkort"][data-matt="kolada:N03106"]')
  await expect(soliditet.getByTestId('statforandring')).toContainText('procentenheter')
  await expect(soliditet.getByTestId('kallrad')).toContainText('Kolada (N03106)')
})

// Kommande sammanträden (#307), nyheterna för sig (#276), sedan katalogen (#263): ordningen på översikten, och ett fel i nyheterna
// döljer inte nyckeltalen.
test('översikten visar nyheterna, katalogen, nyckeltalen och datainsamlingen i den ordningen', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('statkort')).toHaveCount(8)
  await expect(page.getByTestId('oversikt-nyheter').getByTestId('nyhet')).toHaveCount(5)
  const rubriker = await page.locator('main h1, main h2').allTextContents()
  expect(rubriker).toEqual([
    'Översikt',
    'Kommande sammanträden', // #307
    'Nyheter från kommunen',
    'Hitta i Kommunkollen',
    'Nyckeltal',
    'Datainsamling',
  ])
})

test('översikten visar nyckeltalen när nyheterna inte går att hämta', async ({ page }) => {
  await page.route('**/api/nyheter?*', (route) => route.fulfill({ status: 500, body: 'Internt fel' }))
  await page.goto('/')
  await expect(page.getByTestId('oversikt-nyheter')).toContainText('Kunde inte hämta nyheterna.')
  await expect(page.getByTestId('statkort')).toHaveCount(8)
  await expect(page.getByTestId('statuspanel')).toBeVisible()
})

test('översikten visar datainsamlingens status: senaste och nästa uppdatering och källstatus', async ({ page }) => {
  await page.goto('/')
  const status = page.getByTestId('statuspanel')
  await expect(status).toContainText('Fullständigt uppdaterad')
  await expect(status.getByTestId('senaste-insamling')).toContainText(/\d{1,2} [a-zä]+ \d{4}, \d{2}:\d{2}/)
  await expect(status.getByTestId('nasta-insamling')).toContainText(/\d{1,2} [a-zä]+ \d{4}, 03:00/)
  await expect(status.getByTestId('kallstatus')).toContainText('15 av 15 kontrollerade utan fel')
})

// Katalogen över huvudområdena (#263): åtta kort i den beslutade ordningen, och genvägsraden är borta.
const KATALOG: [string, string][] = [
  ['Sammanträden', '/politik'],
  ['Kommande ärenden', '/politik/kommande'],
  ['Kalender', '/politik/kalender'],
  ['Ledamöter', '/politik/ledamoter'],
  ['Budgetförslag', '/politik/budget'],
  ['Styrande dokument', '/politik/styrande-dokument'],
  ['Ekonomi', '/ekonomi'],
  ['Kommunen i jämförelse', '/rankningar'],
]

test('katalogen har åtta områden i ordning och genvägsraden är borta', async ({ page }) => {
  await page.goto('/')
  const katalog = page.getByRole('navigation', { name: 'Hitta i Kommunkollen' })
  const lankar = katalog.getByRole('link')
  await expect(lankar).toHaveCount(KATALOG.length)
  expect((await lankar.locator('.omradesnamn').allTextContents()).map((t) => t.trim())).toEqual(
    KATALOG.map(([namn]) => `${namn} ›`),
  )
  // Klickytan är minst 24 × 24 px (WCAG 2.2, 2.5.8).
  for (const box of await lankar.evaluateAll((l) => l.map((e) => e.getBoundingClientRect()))) {
    expect(box.width).toBeGreaterThanOrEqual(24)
    expect(box.height).toBeGreaterThanOrEqual(24)
  }
  await expect(page.getByTestId('genvagar')).toHaveCount(0)
  await expect(page.getByRole('navigation', { name: 'Genvägar' })).toHaveCount(0)
  // Ekonomiska flöden nås från nyckeltalen och Datakällor från panelen Datainsamling.
  await expect(page.getByRole('link', { name: 'Se hur pengarna fördelas i Ekonomiska flöden' })).toHaveAttribute(
    'href',
    '/ekonomi/floden',
  )
  await expect(page.getByTestId('statuspanel').getByRole('link', { name: 'Status per datakälla' })).toHaveAttribute(
    'href',
    '/datakallor',
  )
})

test('katalogens länkar leder till rätt vyer', async ({ page }) => {
  for (const [namn, url] of KATALOG) {
    await page.goto('/')
    await page
      .getByRole('navigation', { name: 'Hitta i Kommunkollen' })
      .getByRole('link', { name: new RegExp(`^${namn} ›`) })
      .click()
    await expect(page).toHaveURL(new RegExp(`${url}$`))
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  }

  await page.goto('/')
  await page.getByRole('link', { name: 'Se hur pengarna fördelas i Ekonomiska flöden' }).click()
  await expect(page).toHaveURL(/\/ekonomi\/floden$/)
  await expect(page.getByRole('heading', { name: 'Ekonomiska flöden', level: 1 })).toBeVisible()

  // Ett stat-kort leder till nyckeltalets grupp i ekonomivyn.
  await page.goto('/')
  await page.locator('[data-testid="statkort"][data-matt="kolada:N03106"]').getByRole('link').first().click()
  await expect(page).toHaveURL(/\/ekonomi#stallning$/)
  await expect(page.locator('#stallning')).toBeInViewport()
})
