import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Söm 2 (#243): lagvarningar. Redaktören ser vilka uppgifter som kan avvika från kommunallagen, med lagrum,
// förklaring och underlag, och sätter status. Utgivaren ser statusen. Läsare ser varken sidan, markeringen eller
// API:t.

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
// KF 2025-02-24: närvarolistan anger "Tom stol § 12" för de flesta ledamöterna, så att 13 av 43 är beslutande.
const TEXT = 'Närvarolistan anger 13 beslutande vid § 12.'

test.beforeAll(async ({ request }) => {
  test.setTimeout(240_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  // Antalet ledamöter kommer från Valmyndigheten (#65). Lagvarningarna räknas om efter varje insamling.
  expect((await request.post(`${api}/api/insamlingar?kalla=valmyndigheten`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

async function sammantradeId(page: Page): Promise<number> {
  const lista = await (await page.request.get('/api/sammantraden?organ=KF')).json()
  return lista.find((s: { datum: string }) => s.datum === '2025-02-24').id
}

test('redaktören bedömer en lagvarning och utgivaren ser statusen', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/lagvarningar')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await expect(nav.getByRole('link', { name: 'Lagvarningar' })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('heading', { name: 'Lagvarningar', level: 1 })).toBeVisible()

  await page.getByTestId('filter-lagrum').selectOption('5:45')
  await expect(page).toHaveURL(/lagrum=5(:|%3A)45/)
  const varning = page.getByTestId('lagvarning').filter({ hasText: TEXT })
  await expect(varning).toHaveCount(1)
  await expect(varning.getByTestId('lagrum')).toHaveText('KL 5 kap. 45 §')
  await expect(varning.getByTestId('forklaring')).toContainText('mer än hälften av ledamöterna är närvarande')
  // Underlaget: närvarolistan på sidan 2 i protokollet och Valmyndighetens antal mandat.
  await expect(varning.getByTestId('underlag')).toHaveCount(2)
  await expect(varning.getByTestId('protokollsida')).toHaveAttribute('href', /#page=2$/)
  await expect(varning.getByTestId('underlag').nth(1)).toContainText('43 mandat i kommunfullmäktige efter valet 2022')

  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`), lage).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })

  await varning.getByTestId('andra-status').click()
  await varning.getByTestId('ny-status').selectOption('avvikelse')
  await varning.getByTestId('statusdatum').fill('2026-11-20')
  await varning.getByTestId('ny-anteckning').fill('Kontrollerat mot protokollet.')
  await varning.getByTestId('spara-status').click()
  await expect(varning.getByTestId('status')).toHaveText('Bedömd som avvikelse 20 nov 2026')

  // Utgivaren ser statusen men kan inte ändra den.
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/lagvarningar?status=avvikelse')
  const sedd = page.getByTestId('lagvarning').filter({ hasText: TEXT })
  await expect(sedd.getByTestId('status')).toContainText('Bedömd som avvikelse')
  await expect(sedd.getByTestId('anteckning')).toHaveText('Kontrollerat mot protokollet.')
  await expect(page.getByTestId('andra-status')).toHaveCount(0)
})

test('markeringen på sammanträdet och paragrafen syns bara för redaktionen', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  const id = await sammantradeId(page)
  await page.goto(`/politik/sammantraden/${id}`)
  const markering = page.getByTestId('lagvarningsmarkering')
  await expect(markering).toContainText('Visas bara för redaktionen')
  await expect(markering.getByTestId('lagvarningsmarkering-rad').filter({ hasText: TEXT })).toHaveCount(1)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include('[data-testid="lagvarningsmarkering"]').analyze()
  expect(violations).toEqual([])

  await page.goto(`/politik/sammantraden/${id}/paragraf/12`)
  await expect(page.getByTestId('lagvarningsmarkering')).toContainText('KL 5 kap. 45 §')
  await page.getByTestId('lagvarningsmarkering').getByRole('link', { name: /KL 5 kap\. 45 §/ }).click()
  await expect(page).toHaveURL(/\/redaktion\/lagvarningar#lagvarning-\d+$/)

  // § 11 har inga lagvarningar.
  await page.goto(`/politik/sammantraden/${id}/paragraf/11`)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByTestId('lagvarningsmarkering')).toHaveCount(0)
})

test('lagvarningarna är dolda för läsare, i navigeringen, på sidorna och i API:t', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  const id = await sammantradeId(page)
  for (const roll of [null, 'lasare']) {
    await page.request.post('/api/auth/logga-ut')
    if (roll) await page.request.post(`/api/auth/test/${roll}`)
    await page.goto(`/politik/sammantraden/${id}`)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByTestId('lagvarningsmarkering')).toHaveCount(0)
    await expect(page.getByRole('link', { name: 'Lagvarningar' })).toHaveCount(0)
    await page.goto('/redaktion/lagvarningar')
    await expect(page.getByTestId('ej-behorig')).toBeVisible()
    await expect(page.getByTestId('lagvarning')).toHaveCount(0)
    expect((await page.request.get('/api/lagvarningar')).status()).toBe(roll ? 403 : 401)
    expect((await page.request.get(`/api/lagvarningar?sammantrade=${id}`)).status()).toBe(roll ? 403 : 401)
  }
})
