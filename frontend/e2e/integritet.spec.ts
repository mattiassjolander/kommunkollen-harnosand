import { expect, test, type Page } from '@playwright/test'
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
  'Nytt sedan senast',
  'Följ nämnder, bevaka ärenden och notiser', // #307, #308
  'Notiser till enheten', // #376
  'Hur länge vi sparar uppgifterna',
  'Kakor och lagring',
  'Besöksstatistik',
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
  // Kontona och Senast aktiv (#270): bara tidpunkten, högst var femte minut, och historiken utan e-postadress.
  await expect(page.getByTestId('senast-aktiv')).toContainText('högst en gång per 5 minuter')
  await expect(page.getByTestId('senast-aktiv')).toContainText('3 månader')
  await expect(page.getByTestId('konton')).toContainText('med namn och utan e-postadress')
  // Den som har arbetat med en uppgift sparas med e-postadress, som redaktionen ser men inte läsarna.
  await expect(page.getByTestId('redaktionen')).toContainText('Bara redaktörer och utgivare ser den, inte läsarna')
  await expect(page.getByTestId('konton')).toContainText('e-postadressen vid de uppgifter som personen har arbetat med')
  // Läsarkontona (#306): vad som sparas, att läsaren tar bort kontot själv, lagringstiden och den rättsliga grunden.
  const lasarkonton = page.getByTestId('lasarkonton')
  await expect(lasarkonton).toContainText('när kontot skapades och när du senast loggade in')
  await expect(lasarkonton).toContainText('Redaktionen ser inte läsarnas e-postadresser eller val')
  await expect(lasarkonton.getByRole('link', { name: 'Mitt konto' })).toHaveAttribute('href', '/konto')
  await expect(page.getByTestId('lasarkonto-lagringstid')).toContainText('12 månader efter din senaste inloggning')
  await expect(page.getByTestId('lasarkonton-grund')).toContainText('avtal')
  await expect(page.getByTestId('imy').getByRole('link', { name: 'IMY' })).toHaveAttribute('href', 'https://www.imy.se/')
  await expect(page.getByTestId('ingen-sparning')).toContainText('ingen besöksstatistik')
  await expect(page.getByTestId('senast-andrad')).toHaveText(/^\d{1,2} [a-zä]+ \d{4}$/)
})

test('listan över kakor och lokal lagring stämmer med vad webbplatsen sparar', async ({ page, context }) => {
  await page.goto('/integritet')
  const listade = await page.getByTestId('lagringspost').evaluateAll((rader) => rader.map((r) => r.getAttribute('data-namn')))
  expect(listade).toEqual([
    'kommunkollen_session',
    'kommunkollen-tema',
    'kommunkollen-hogtidsteman',
    'kommunkollen-appruta', // #375: testas i app.spec.ts, liksom det som den installerade appen sparar
    'kommunkollen-utan-internet',
    'sw.js', // #375, #376: testas i app.spec.ts och enhetsnotiser.spec.ts
  ])
  await expect(page.getByTestId('appen-sparar')).toContainText('inga sidor, inga uppgifter och inga dokument')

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

// Besöksstatistiken (#242) läggs in av nginx när WEBBANALYS_TOKEN är satt. Med token testas den mot nginx-containern i
// e2e-nginx/webbanalys.spec.ts. Här, mot Vite, finns ingen token.
test('utan token finns inget statistikskript och policyn säger att statistiken är avstängd', async ({ page }) => {
  const cloudflare: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('cloudflareinsights')) cloudflare.push(r.url())
  })
  for (const adress of ['/', '/integritet']) {
    await page.goto(adress)
    await page.waitForLoadState('networkidle')
    await expect(page.locator('script[src*="cloudflareinsights"]')).toHaveCount(0)
    await expect(page.locator('meta[name="webbanalys"]')).toHaveCount(0)
  }
  expect(cloudflare).toEqual([])
  await expect(page.getByTestId('statistik-status')).toContainText('avstängd')
  await expect(page.getByTestId('statistik-villkor')).toContainText('inga kakor')
  await expect(page.getByTestId('statistik-villkor')).toContainText('inga personuppgifter')
  await expect(page.getByTestId('statistik-villkor')).toContainText('/redaktion')
})

/** Lägger in nginx markering för påslagen statistik i sidan, som nginx gör när WEBBANALYS_TOKEN är satt. */
async function medStatistikMarkering(page: Page) {
  await page.route(
    (url) => !url.pathname.startsWith('/api') && !url.pathname.includes('.'),
    async (route) => {
      if (route.request().resourceType() !== 'document') return route.fallback()
      const svar = await route.fetch()
      const html = (await svar.text()).replace('<!--webbanalys-->', '<meta name="webbanalys" content="cloudflare">')
      expect(html).toContain('<meta name="webbanalys"')
      return route.fulfill({ response: svar, body: html })
    },
  )
}

test('med statistiken på laddas sidan om vid byte till och från redaktionen', async ({ page }) => {
  await medStatistikMarkering(page)
  expect((await page.request.post('/api/auth/test/redaktor')).ok()).toBeTruthy()
  await page.goto('/integritet')
  await expect(page.getByTestId('statistik-status')).toContainText('Vi räknar besöken')

  // Ett byte inom de publika sidorna laddar inte om sidan.
  await page.evaluate(() => ((window as unknown as { kvar: boolean }).kvar = true))
  await page.getByRole('link', { name: 'Tillgänglighet' }).first().click()
  await expect(page).toHaveURL(/\/tillganglighet$/)
  expect(await page.evaluate(() => (window as unknown as { kvar?: boolean }).kvar)).toBe(true)

  // Till redaktionen: sidan laddas om, så att den inte får statistikskriptet.
  await page.getByRole('link', { name: 'Redaktion', exact: true }).first().click()
  await expect(page).toHaveURL(/\/redaktion\//)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  expect(await page.evaluate(() => (window as unknown as { kvar?: boolean }).kvar)).toBeUndefined()

  // Tillbaka till en publik sida: sidan laddas om igen.
  await page.evaluate(() => ((window as unknown as { kvar: boolean }).kvar = true))
  await page.getByRole('link', { name: 'Integritet' }).first().click()
  await expect(page).toHaveURL(/\/integritet$/)
  await expect(page.getByTestId('statistik-status')).toBeVisible()
  expect(await page.evaluate(() => (window as unknown as { kvar?: boolean }).kvar)).toBeUndefined()
})

test('utan statistik laddas sidan inte om vid byte till redaktionen', async ({ page }) => {
  expect((await page.request.post('/api/auth/test/redaktor')).ok()).toBeTruthy()
  await page.goto('/integritet')
  await page.evaluate(() => ((window as unknown as { kvar: boolean }).kvar = true))
  await page.getByRole('link', { name: 'Redaktion', exact: true }).first().click()
  await expect(page).toHaveURL(/\/redaktion\//)
  expect(await page.evaluate(() => (window as unknown as { kvar?: boolean }).kvar)).toBe(true)
})

test('Integritetspolicyn beskriver följda organ och bevakade ärenden (#307)', async ({ page }) => {
  await page.goto('/integritet')
  const val = page.getByTestId('folj-och-bevaka')
  await expect(val).toContainText('pseudonyma kod')
  await expect(val).toContainText('Redaktionen ser inte dina val')
  await expect(val).toContainText('partier eller enskilda politiker')
  await expect(val).toContainText('raderas direkt när kontot tas bort')
  await expect(page.getByTestId('val-lagringstid')).toHaveText('Tills du ändrar dem eller kontot tas bort.')
})

test('Integritetspolicyn beskriver notiserna till enheten (#376)', async ({ page }) => {
  await page.goto('/integritet')
  const del = page.getByTestId('enhetsnotiser-policy')
  await expect(del).toContainText('pseudonyma kod')
  await expect(del).toContainText('utanför EU')
  await expect(del).toContainText('inte texten, som är krypterad')
  await expect(del).toContainText('Logga ut')
  // #377
  await expect(del).toContainText('vilka sorters notiser du har valt')
  await expect(del).toContainText('varken ärendets rubrik eller diarienummer')
  await expect(page.getByTestId('enhetsnotiser-grund')).toContainText('samtycke')
  await expect(page.getByTestId('enhetsnotiser-grund')).toContainText('stänga av dem')
  await expect(page.getByTestId('enhetsnotiser-lagringstid')).toContainText('7 dagar')
})
