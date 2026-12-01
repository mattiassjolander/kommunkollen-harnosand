import { expect, test } from '@playwright/test'
import { REDAKTIONSUPPGIFTER as u } from '../src/redaktionsuppgifter'
import { forstaPlatshallare, visarEpost, visarUppgift } from './redaktionsuppgifter'

// Integritetspolicyn (#198): avsnitten, platshållarna och att listan över kakor och lokal lagring stämmer med vad
// webbplatsen faktiskt sparar i webbläsaren. axe kontrollerar sidan i ljust och mörkt läge i tillganglighet.spec.ts.

const AVSNITT = [
  'Personuppgiftsansvarig',
  'Vilka uppgifter vi behandlar',
  'Varför vi behandlar uppgifterna',
  'Rättslig grund',
  'Inloggning med Google',
  'Inloggningsloggen',
  'Hur länge vi sparar uppgifterna',
  'Kakor och lagring',
  'Vilka som får del av uppgifterna',
  'Dina rättigheter',
  'Ändringar',
]

test('Integritetspolicyn har avsnitten i ordning och visar platshållarna tydligt', async ({ page }) => {
  await page.goto('/integritet')
  await expect(page.getByRole('heading', { name: 'Integritetspolicy', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Integritet · Om Kommunkollen · Kommunkollen Härnösand')
  await expect(page.getByTestId('brodsmula')).toHaveText('Om Kommunkollen ›')
  await expect(page.getByTestId('integritet-avsnitt').getByRole('heading', { level: 2 })).toHaveText(AVSNITT)

  // Personuppgiftsansvarig är den som driver plattformen. Uppgiften och e-posten kommer ur redaktionsuppgifter.ts.
  const ansvarig = page.getByRole('region', { name: 'Personuppgiftsansvarig' })
  await visarUppgift(ansvarig, u.organisation)
  await visarEpost(ansvarig, u.epost)

  // Rättslig grund, lagringstider och rätten att klaga hos IMY.
  await expect(page.getByTestId('journalistiska-andamal')).toContainText('dataskyddslagen 1 kap. 7 §')
  await expect(page.getByTestId('serverlogg-lagringstid')).toContainText('14 dagar')
  const inloggningslogg = page.getByTestId('inloggningslogg')
  await expect(inloggningslogg).toContainText('3 månader')
  await expect(inloggningslogg).toContainText('E-postadress, IP-adress och webbläsare sparas aldrig')
  await expect(inloggningslogg).toContainText('Bara utgivarna')
  await expect(page.getByTestId('imy').getByRole('link', { name: 'IMY' })).toHaveAttribute('href', 'https://www.imy.se/')
  await expect(page.getByTestId('ingen-sparning')).toContainText('ingen besöksstatistik')
  await expect(page.getByTestId('senast-andrad')).toHaveText(/^\d{1,2} [a-zä]+ \d{4}$/)
})

test('listan över kakor och lokal lagring stämmer med vad webbplatsen sparar', async ({ page, context }) => {
  await page.goto('/integritet')
  const listade = await page.getByTestId('lagringspost').evaluateAll((rader) => rader.map((r) => r.getAttribute('data-namn')))
  expect(listade).toEqual(['kommunkollen_session', 'kommunkollen-tema', 'kommunkollen-hogtidsteman'])

  // En läsare får ingen kaka och ingenting i den lokala lagringen.
  for (const adress of ['/', '/politik', '/ekonomi', '/sok?q=budget', '/integritet']) {
    await page.goto(adress)
    await page.waitForLoadState('networkidle')
  }
  expect(await context.cookies()).toEqual([])
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([])

  // Valen som besökaren själv gör sparas under de listade nycklarna.
  await page.getByTestId('temavaljare').click()
  await page.getByTestId('visa-teman').click()
  expect((await page.evaluate(() => Object.keys(localStorage))).sort()).toEqual(
    ['kommunkollen-hogtidsteman', 'kommunkollen-tema'].sort(),
  )

  // Inloggning ger exakt en kaka, som gäller i 14 dagar.
  expect((await page.request.post('/api/auth/test/redaktor')).ok()).toBeTruthy()
  await page.goto('/integritet')
  await page.waitForLoadState('networkidle')
  const kakor = await context.cookies()
  expect(kakor.map((k) => k.name)).toEqual(['kommunkollen_session'])
  const dagar = (kakor[0].expires * 1000 - Date.now()) / 86_400_000
  expect(dagar).toBeGreaterThan(13.9)
  expect(dagar).toBeLessThanOrEqual(14)
  expect(kakor[0].httpOnly).toBe(true)

  // Utloggning tar bort kakan.
  expect((await page.request.post('/api/auth/logga-ut')).ok()).toBeTruthy()
  expect(await context.cookies()).toEqual([])
})

test('Integritet nås från länkraden och fungerar i mörkt läge på mobil', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/om')
  await page.getByTestId('menyknapp').click()
  await page.getByRole('navigation', { name: 'Om webbplatsen' }).getByRole('link', { name: 'Integritet' }).click()
  await expect(page).toHaveURL(/\/integritet$/)
  await expect(page.getByRole('heading', { name: 'Integritetspolicy', level: 1 })).toBeVisible()

  // Sidan skrollar inte i sidled. Tabellen över kakor rullar i sin egen ram.
  const bredd = await page.evaluate(() => document.documentElement.scrollWidth)
  expect(bredd).toBeLessThanOrEqual(375)
  const platshallare = await forstaPlatshallare(page.locator('main'))
  if (platshallare) expect(await platshallare.evaluate((e) => getComputedStyle(e).borderTopStyle)).toBe('dashed')
})
