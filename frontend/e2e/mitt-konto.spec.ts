import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { expect, test, type Locator, type Page } from '@playwright/test'

// Mitt konto (#306): det som sparas om kontot, och läsaren tar bort sitt läsarkonto. Testläsaren finns inte i tabellen
// med konton, så backend raderar bara det som sparas under den pseudonyma koden. Att kontot och allt som hör till det
// raderas visar backend/tests/test_lasarkonton.py. axe kontrollerar sidan i ljust och mörkt läge.

async function loggaIn(page: Page, roll: string) {
  await page.request.post('/api/auth/logga-ut')
  expect((await page.request.post(`/api/auth/test/${roll}`)).ok()).toBeTruthy()
}

async function granska(page: Page, del: Locator) {
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include('#innehall').analyze()
    expect(violations, `${lage}: ${violations.map((v) => v.id).join(', ')}`).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })
  // Klickytorna är minst 24 px höga och breda (WCAG 2.5.8). Länkar i löptext är undantagna.
  for (const knapp of await del.getByRole('button').all()) {
    const ruta = (await knapp.boundingBox())!
    expect(ruta.height).toBeGreaterThanOrEqual(24)
    expect(ruta.width).toBeGreaterThanOrEqual(24)
  }
}

test('läsaren ser vad som sparas och tar bort sitt konto', async ({ page }) => {
  await loggaIn(page, 'lasare')
  await page.goto('/')
  const anvandare = page.getByTestId('anvandare')
  const lank = anvandare.getByTestId('mitt-konto-lank')
  expect((await lank.boundingBox())!.height).toBeGreaterThanOrEqual(24)
  await lank.click()
  await expect(page).toHaveURL(/\/konto$/)
  await expect(page).toHaveTitle(/^Mitt konto/)
  const vy = page.getByTestId('mitt-konto')
  await expect(vy.getByRole('heading', { name: 'Mitt konto', level: 1 })).toBeVisible()

  const uppgifter = vy.getByTestId('kontouppgifter')
  await expect(uppgifter).toContainText('test-lasare@kommunkollen.test')
  await expect(uppgifter).toContainText('läsare')
  await expect(vy.getByRole('link', { name: 'integritetspolicyn' })).toHaveAttribute('href', '/integritet#ip-lasarkonton')
  const taBort = vy.getByRole('region', { name: 'Ta bort mitt konto' })
  await expect(taBort).toContainText('12 månader')
  await expect(taBort).toContainText('läsmarkeringen')
  await granska(page, vy)

  // Borttagningen bekräftas med en knapp till, som får fokus. Avbryt lämnar tillbaka fokus.
  await vy.getByTestId('ta-bort-mitt-konto').click()
  await expect(vy.getByTestId('ja-ta-bort-konto')).toBeFocused()
  await granska(page, vy)
  await vy.getByRole('button', { name: 'Avbryt' }).click()
  await expect(vy.getByTestId('ta-bort-mitt-konto')).toBeFocused()

  // Läsmarkeringen sparas under kontots pseudonyma kod och raderas med kontot.
  expect((await page.request.post('/api/nytt/rensning')).ok()).toBeTruthy()
  await vy.getByTestId('ta-bort-mitt-konto').click()
  await vy.getByTestId('ja-ta-bort-konto').click()
  await expect(vy.getByTestId('konto-borttaget')).toHaveText('Ditt konto är borttaget, och allt som hörde till det.')
  await expect(anvandare.getByRole('button', { name: 'Logga in' })).toBeVisible()
  expect((await page.request.get('/api/auth/jag')).status()).toBe(401)
})

test('redaktionens konton tas inte bort på Mitt konto', async ({ page }) => {
  await loggaIn(page, 'redaktor')
  await page.goto('/konto')
  const vy = page.getByTestId('mitt-konto')
  await expect(vy.getByTestId('kontouppgifter')).toContainText('redaktör')
  await expect(vy.getByTestId('konto-redaktionen')).toContainText('tas bort av en utgivare')
  await expect(vy.getByTestId('ta-bort-mitt-konto')).toHaveCount(0)
  await granska(page, vy)
})

test('utan inloggning säger sidan att den kräver inloggning', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/konto')
  await expect(page.getByTestId('konto-kraver-inloggning')).toBeVisible()
})
