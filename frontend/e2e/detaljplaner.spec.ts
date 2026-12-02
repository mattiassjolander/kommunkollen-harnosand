import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Detaljplaner och planprogram (#237): listan, plansidan och redaktionens kopplingsförslag. Listan och två plansidor
// är inspelade (backend/tests/fixtures/detaljplaner): planprogrammet Skeppsbron och detaljplanen Förskola Fastlandet
// 2:64. Planhandlingarna är inte inspelade och hämtas inte (DETALJPLAN_UTAN_DOKUMENT). Samhällsnämndens protokoll
// 2024-02-29 har § 19 om en detaljplan som omfattar del av Fastlandet 2:64.

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar samhällsnämndens protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-sam', 'harnosand-detaljplaner']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
})

async function granska(page: Page) {
  await page.waitForLoadState('networkidle')
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

test('listan visar planerna med typ, skede och datum enligt sidan', async ({ page }) => {
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Detaljplaner' }).click()
  await expect(page).toHaveURL(/\/politik\/detaljplaner$/)
  await expect(page.getByRole('heading', { name: 'Detaljplaner', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Detaljplaner · Politik och beslut · Kommunkollen Härnösand')

  const rader = page.getByTestId('detaljplan')
  await expect(rader).toHaveCount(2)
  const fastlandet = rader.filter({ hasText: 'Förskola Fastlandet 2:64' })
  await expect(fastlandet).toContainText('Detaljplan')
  await expect(fastlandet.getByTestId('planskede')).toHaveAttribute('data-skede', 'laga_kraft')
  await expect(fastlandet.getByTestId('planskede')).toHaveText('Laga kraft')
  await expect(fastlandet).toContainText('2026-11-04')
  const skeppsbron = rader.filter({ hasText: 'Planprogram Skeppsbron' })
  await expect(skeppsbron).toContainText('Planprogram')
  await expect(skeppsbron.getByTestId('planskede')).toHaveText('Antagande')
  await expect(skeppsbron).toContainText('2026-06-15')
  await expect(page.getByTestId('kallrad')).toContainText('harnosand.se, Detaljplaner under framtagande')

  // Skedet förklaras med begreppet.
  await fastlandet.getByTestId('planskede').getByRole('button').hover()
  await expect(page.getByRole('tooltip')).toContainText('laga kraft')

  // Inga planer har försvunnit ur kommunens lista.
  await page.getByTestId('visa').selectOption('avslutade')
  await expect(page).toHaveURL(/visa=avslutade/)
  await expect(rader).toHaveCount(0)
  await expect(page.getByText('Ingen plan matchar urvalet.')).toBeVisible()
})

test('plansidan visar skedena, historiken och planhandlingarna', async ({ page }) => {
  await page.goto('/politik/detaljplaner')
  await page.getByRole('link', { name: 'Förskola Fastlandet 2:64' }).click()
  await expect(page).toHaveURL(/\/politik\/detaljplaner\/\d+$/)
  await expect(page.getByRole('heading', { name: 'Förskola Fastlandet 2:64', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Förskola Fastlandet 2:64 · Detaljplaner · Politik och beslut · Kommunkollen Härnösand')
  await expect(page.getByTestId('meta')).toContainText('Detaljplan · Under framtagande')
  await expect(page.getByTestId('kommunens-sida')).toHaveAttribute('href', /detaljplaner-under-framtagande\/forskola-fastlandet-264\.html$/)

  const skede = page.getByTestId('skede')
  await expect(skede).toContainText('Laga kraft · 4 nov 2026 enligt sidan')
  await expect(skede.getByTestId('avvikelser')).toHaveCount(0)
  const skeden = page.getByTestId('skeden')
  await expect(skeden.locator('dt')).toHaveText(['Samråd 12 dec 2025', 'Granskning 25 mars 2026', 'Antagande 15 juni 2026', 'Laga kraft 4 nov 2026'])
  await expect(skeden).toContainText('Detaljplanen vann laga kraft 2026-11-04.')

  await expect(page.getByTestId('historikrad')).toHaveCount(1)
  await expect(page.getByTestId('historikrad')).toContainText('Laga kraft')

  const handlingar = page.getByTestId('planhandling')
  await expect(handlingar).toHaveCount(26)
  await expect(page.getByTestId('planhandlingar').getByRole('heading', { level: 3 })).toHaveText([
    'Planhandlingar',
    'Samråd',
    'Granskning',
    'Antagande',
  ])
  await expect(handlingar.first().getByRole('link')).toHaveAttribute('href', /^https:\/\/harnosand\.se\/download\//)
  // Planhandlingarna är inte hämtade i inspelningarna, så ingen kopia finns.
  await expect(page.getByTestId('kopia')).toHaveCount(0)
})

test('redaktören bekräftar ett förslag och behandlingen visas på plansidan', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/kopplingar')
  const sektion = page.getByTestId('plankopplingar')
  await expect(sektion.getByRole('heading', { name: 'Detaljplaner', level: 2 })).toBeVisible()

  await expect(sektion.getByTestId('antal-plankopplingar')).toBeVisible()
  // Förslaget är redan bekräftat om databasen återanvänds lokalt från en tidigare körning.
  const forslag = sektion.getByTestId('plankoppling').filter({ hasText: 'Förskola Fastlandet 2:64' })
  if (await forslag.count()) {
    await expect(forslag).toContainText('§ 19 Beslut om antagande, detaljplan för Fastlandet 2:44')
    await expect(forslag).toContainText('Fastighetsbeteckningen i rubriken: ”Fastlandet 2:64”')
    await forslag.getByTestId('bekrafta-plan').click()
    await expect(forslag.getByTestId('plan-beslutsfattare')).toContainText('Bekräftad av')
  }
  // Skeppsbron nämns i samhällsnämndens rubriker men inte i en rubrik om en plan, så inget förslag.
  await expect(sektion.getByTestId('plankoppling').filter({ hasText: 'Planprogram Skeppsbron' })).toHaveCount(0)

  await page.goto('/politik/detaljplaner')
  await page.getByRole('link', { name: 'Förskola Fastlandet 2:64' }).click()
  const behandling = page.getByTestId('kopplad-behandling')
  await expect(behandling).toHaveCount(1)
  await expect(behandling).toContainText('Samhällsnämnden 29 feb 2024 § 19')
  await behandling.getByRole('link').click()
  await expect(page).toHaveURL(/\/paragraf\/19$/)
  await expect(page.getByTestId('kopplade-planer').getByRole('link', { name: 'Förskola Fastlandet 2:64' })).toBeVisible()
})

for (const lage of ['light', 'dark'] as const) {
  test(`axe: listan och plansidan i ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: lage })
    await page.goto('/politik/detaljplaner')
    await expect(page.getByTestId('detaljplan')).toHaveCount(2)
    await granska(page)
    await page.getByRole('link', { name: 'Planprogram Skeppsbron' }).click()
    await expect(page.getByRole('heading', { name: 'Planprogram Skeppsbron', level: 1 })).toBeVisible()
    await granska(page)
  })
}
