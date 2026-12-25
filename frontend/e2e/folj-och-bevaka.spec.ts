import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Söm 2 (#307): följ nämnder och bevaka ärenden. Läsaren väljer en nämnd på Mitt konto, och Översikten visar raden
// "Visar: …" och bara den nämnden. Läsaren bevakar ett ärende och ser det på Mitt konto. Att Nytt och kalendern
// filtreras och att Bevakade ärenden kommer med i Nytt visar backend/tests/test_lasarval.py. Testläsarens val
// nollställs före och efter varje test, så att andra tester inte påverkas.

const api = `http://127.0.0.1:${API_PORT}`

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar protokollen från KS och KF
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-sammantradesplaner', 'harnosand-protokoll-ks', 'harnosand-protokoll-kf']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
})

async function nollstall(page: Page) {
  await page.request.post('/api/auth/logga-ut')
  expect((await page.request.post('/api/auth/test/lasare')).ok()).toBeTruthy()
  expect((await page.request.put('/api/konto/organ', { data: { organ: [] } })).ok()).toBeTruthy()
  const val = await (await page.request.get('/api/konto/val')).json()
  for (const b of val.bevakningar) {
    await page.request.post('/api/konto/bevakningar/borttagning', { data: { nycklar: b.nycklar } })
  }
}

test.beforeEach(async ({ page }) => {
  await nollstall(page)
})

test.afterEach(async ({ page }) => {
  await nollstall(page)
})

async function granska(page: Page, del: Locator) {
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include('#innehall').analyze()
    expect(violations, `${lage}: ${violations.map((v) => v.id).join(', ')}`).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })
  // Klickytorna är minst 24 px höga och breda (WCAG 2.5.8). För kryssrutorna är etiketten runt dem klickytan.
  for (const yta of [...(await del.getByRole('button').all()), ...(await del.locator('label:has(input)').all())]) {
    const ruta = (await yta.boundingBox())!
    expect(ruta.height).toBeGreaterThanOrEqual(24)
    expect(ruta.width).toBeGreaterThanOrEqual(24)
  }
}

test('läsaren väljer en nämnd, och Översikten visar raden Visar och bara den nämnden', async ({ page }) => {
  // Utan val visar Översikten alla organ och ingen rad.
  await page.goto('/')
  const kommande = page.getByTestId('oversikt-kommande').getByTestId('oversikt-sammantrade')
  await expect(kommande.first()).toBeVisible()
  expect(new Set(await kommande.evaluateAll((l) => l.map((e) => e.getAttribute('data-organ')))).size).toBeGreaterThan(1)
  await expect(page.locator('#innehall').getByTestId('urvalsrad')).toHaveCount(0)

  await page.goto('/konto')
  const folj = page.getByTestId('folj-namnder')
  await expect(folj.getByRole('heading', { name: 'Följ nämnder', level: 2 })).toBeVisible()
  // Organen i appens vanliga ordning.
  await expect(folj.getByRole('checkbox')).toHaveCount(7)
  expect(await folj.locator('label').allInnerTexts()).toEqual([
    'Kommunfullmäktige',
    'Kommunstyrelsen',
    'Samhällsnämnden',
    'Socialnämnden',
    'Skolnämnden',
    'Valnämnden',
    'Överförmyndarnämnden',
  ])
  await granska(page, folj)
  await folj.getByRole('checkbox', { name: 'Skolnämnden' }).check()
  await folj.getByRole('button', { name: 'Spara' }).click()
  await expect(folj.getByTestId('organ-sparat')).toHaveText('Sparat. Du följer nu de valda organen.')

  await page.getByRole('link', { name: 'Översikt' }).first().click()
  await expect(page).toHaveURL(/\/$/)
  const rad = page.locator('#innehall').getByTestId('urvalsrad')
  await expect(rad.getByTestId('urval')).toHaveText('Visar: Skolnämnden')
  await expect(kommande.first()).toBeVisible()
  expect(new Set(await kommande.evaluateAll((l) => l.map((e) => e.getAttribute('data-organ'))))).toEqual(
    new Set(['SKOL']),
  )
  await granska(page, rad)

  // Visa allt gäller bara för stunden och ändrar inte valet.
  await rad.getByRole('button', { name: 'Visa allt' }).click()
  await expect(rad.getByTestId('urval')).toHaveText('Visar: alla organ')
  await expect
    .poll(async () => new Set(await kommande.evaluateAll((l) => l.map((e) => e.getAttribute('data-organ')))).size)
    .toBeGreaterThan(1)
  await page.reload()
  await expect(rad.getByTestId('urval')).toHaveText('Visar: Skolnämnden')
  expect((await (await page.request.get('/api/konto/val')).json()).organ).toEqual(['SKOL'])
})

test('läsaren bevakar ett ärende och ser det på Mitt konto', async ({ page }) => {
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-03-23"]').getByRole('rowheader').getByRole('link').click()
  await page.locator('[data-testid="behandling"][data-paragraf="38"]').getByRole('link').first().click()
  await page.getByTestId('arende').getByTestId('arendelank').click()
  await expect(page).toHaveURL(/\/politik\/arenden\/\d+$/)
  const adress = new URL(page.url()).pathname

  const bevakning = page.getByTestId('arende-bevakning')
  const knapp = bevakning.getByTestId('bevaka-arendet')
  await expect(knapp).toHaveText('Bevaka ärendet')
  await granska(page, bevakning)
  await knapp.click()
  await expect(knapp).toHaveText('Sluta bevaka')
  await expect(bevakning.getByTestId('bevakningsbesked')).toContainText('Du bevakar ärendet.')
  await granska(page, bevakning)

  await bevakning.getByRole('link', { name: 'Mitt konto' }).click()
  await expect(page).toHaveURL(/\/konto$/)
  const lista = page.getByTestId('bevakade-arenden')
  const rad = lista.getByTestId('bevakning')
  await expect(rad).toHaveCount(1)
  await expect(rad.getByRole('link', { name: 'Borgenstak från 2026' })).toHaveAttribute('href', adress)
  await expect(rad).toContainText('KS/2026-113')
  await granska(page, lista)

  await rad.getByRole('button', { name: 'Sluta bevaka Borgenstak från 2026' }).click()
  await expect(lista.getByTestId('inga-bevakningar')).toBeVisible()
  await expect(lista.getByRole('heading', { name: 'Bevakade ärenden' })).toBeFocused()

  await page.goto(adress)
  await expect(page.getByTestId('bevaka-arendet')).toHaveText('Bevaka ärendet')

  // Utan inloggning finns ingen knapp.
  await page.request.post('/api/auth/logga-ut')
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Borgenstak från 2026', level: 1 })).toBeVisible()
  await expect(page.getByTestId('arende-bevakning')).toHaveCount(0)
})

test('läsaren bevakar ärendet direkt från paragrafens sida', async ({ page }) => {
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-03-23"]').getByRole('rowheader').getByRole('link').click()
  await page.locator('[data-testid="behandling"][data-paragraf="38"]').getByRole('link').first().click()
  await expect(page).toHaveURL(/\/paragraf\/38$/)

  // Knappen står i rutan Ärende, under länken Ärendets väg.
  const ruta = page.getByTestId('arende')
  const bevakning = ruta.getByTestId('arende-bevakning')
  const knapp = bevakning.getByTestId('bevaka-arendet')
  await expect(knapp).toHaveText('Bevaka ärendet')
  await granska(page, bevakning)
  await knapp.click()
  await expect(knapp).toHaveText('Sluta bevaka')
  await expect(bevakning.getByTestId('bevakningsbesked')).toContainText('Du bevakar ärendet.')
  await granska(page, bevakning)

  // Ärendets sida visar samma bevakning.
  await ruta.getByTestId('arendelank').click()
  await expect(page).toHaveURL(/\/politik\/arenden\/\d+$/)
  await expect(page.getByTestId('bevaka-arendet')).toHaveText('Sluta bevaka')

  await page.goto('/konto')
  const rad = page.getByTestId('bevakade-arenden').getByTestId('bevakning')
  await expect(rad).toHaveCount(1)
  await expect(rad).toContainText('KS/2026-113')

  // Utan inloggning finns ingen knapp i rutan.
  await page.goBack()
  await page.goBack()
  await page.request.post('/api/auth/logga-ut')
  await page.reload()
  await expect(page.getByTestId('arende')).toBeVisible()
  await expect(page.getByTestId('arende').getByTestId('arende-bevakning')).toHaveCount(0)
})
