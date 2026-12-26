import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { REDAKTIONSUPPGIFTER } from '../src/redaktionsuppgifter'
import { WCAG } from './wcag'

// Den öppna startsidan och sidorna som går att läsa före inloggningen (#367). Backend i e2e har öppen läsning, så
// svaret från /api/auth/metod byts ut. Att API:t är stängt visar backend/tests/test_oppna_routes.py, och därför stoppas
// här alla anrop utom de routes som är öppna där. Målet efter Google-inloggningen testas i test_inloggning.py.

const OPPNA_ANROP = ['/api/auth/metod', '/api/auth/jag', '/api/redaktionen']

/** Stänger läsningen. Returnerar anropen till stängda routes, som ska vara tomma. */
async function stang(page: Page, lasarkonton = true): Promise<string[]> {
  const stangda: string[] = []
  await page.route('**/api/**', async (route) => {
    const { pathname } = new URL(route.request().url())
    if (OPPNA_ANROP.includes(pathname)) return route.fallback()
    stangda.push(pathname)
    return route.fulfill({ status: 401, json: { detail: 'Inloggning krävs' } })
  })
  await page.route('**/api/auth/metod', (route) =>
    route.fulfill({ json: { google: true, test: false, anonym_lasning: false, lasarkonton } }),
  )
  return stangda
}

const google = (page: Page) => page.getByRole('link', { name: 'Logga in med Google' })

async function granska(page: Page) {
  await page.waitForLoadState('networkidle')
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
    expect(violations.map((v) => `${lage} ${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
  }
}

test('startsidan beskriver Kommunkollen och länkar till policyn, utan uppgifter ur protokollen', async ({ page, context }) => {
  const externa: string[] = []
  page.on('request', (r) => {
    if (new URL(r.url()).hostname !== '127.0.0.1') externa.push(r.url())
  })
  const stangda = await stang(page)
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Följ kommunpolitiken i Härnösand')
  await expect(page).toHaveTitle('Kommunkollen Härnösand')
  for (const rubrik of ['Logga in för att läsa', 'Det här kan du göra', 'Vem står bakom?', 'Varför behöver jag logga in?', 'Vad sparas om mig?']) {
    await expect(page.getByRole('heading', { name: rubrik, level: 2 })).toBeVisible()
  }
  // Vem som driver sidan, med det politiska uppdraget, står redan före inloggningen.
  const vem = page.getByRole('region', { name: 'Vem står bakom?' })
  await expect(vem).toContainText(`${REDAKTIONSUPPGIFTER.organisation} och ${REDAKTIONSUPPGIFTER.uppdrag}`)
  await expect(vem.getByRole('link', { name: 'mattiastech.se' })).toHaveAttribute('href', 'https://mattiastech.se/')
  await expect(page.getByTestId('inloggningstext')).toContainText('Första gången får du ett läsarkonto')
  await expect(page.getByTestId('djuplank')).toHaveCount(0)
  await expect(page.locator('body')).not.toContainText(/testversion|inbjud/i)
  await expect(google(page)).toHaveAttribute('href', '/api/auth/google/start')
  await expect(page.getByTestId('lankrad').getByRole('link')).toHaveText(['Om', 'Integritet', 'Tillgänglighet'])
  await expect(page.getByRole('link', { name: 'Läs integritetspolicyn' })).toHaveAttribute('href', '/integritet')

  // Inga stängda anrop, ingen kaka, ingen lagring och inget från andra webbplatser.
  await page.waitForLoadState('networkidle')
  expect(stangda).toEqual([])
  expect(externa).toEqual([])
  expect(await context.cookies()).toEqual([])
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([])
})

test('Om, Integritet och Tillgänglighet går att läsa med direktlänk och från startsidan', async ({ page }) => {
  const stangda = await stang(page)
  for (const [adress, rubrik, titel] of [
    ['/om', 'Om Kommunkollen', /^Om Kommunkollen ·/],
    ['/integritet', 'Integritetspolicy', /^Integritet ·/],
    ['/tillganglighet', 'Tillgänglighetsredogörelse', /^Tillgänglighet ·/],
  ] as const) {
    await page.goto(adress)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(rubrik)
    await expect(page).toHaveTitle(titel)
    await page.waitForLoadState('networkidle')
    await expect(page.getByRole('alert')).toHaveCount(0)

    await page.goto('/')
    await page.getByTestId('lankrad').locator(`a[href="${adress}"]`).click()
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(rubrik)
    await expect(page).toHaveTitle(titel)
    await page.getByTestId('till-inloggningen').click()
    await expect(google(page)).toBeVisible()
    await expect(page).toHaveTitle('Kommunkollen Härnösand')
  }
  expect(stangda).toEqual([])
})

test('en djuplänk till en stängd sida visar startsidan och följer med till inloggningen', async ({ page }) => {
  const stangda = await stang(page)
  const mal = '/politik/statistik?organ=KF&ar=2026#motioner'
  await page.goto(mal)
  await expect(page.getByTestId('oppen-startsida')).toBeVisible()
  await expect(page.getByTestId('djuplank')).toContainText('Du kommer dit när du har loggat in')
  // Titeln avslöjar inte sidan, och inget hämtas till den.
  await expect(page).toHaveTitle('Kommunkollen Härnösand')
  await expect(google(page)).toHaveAttribute('href', `/api/auth/google/start?mal=${encodeURIComponent(mal)}`)
  // En länk från en öppen sida till en stängd fungerar likadant.
  await page.goto('/om')
  await page.getByRole('link', { name: 'Datakällor' }).click()
  await expect(google(page)).toHaveAttribute('href', '/api/auth/google/start?mal=%2Fdatakallor')
  expect(stangda).toEqual([])
})

test('efter inloggningen visas sidan i djuplänken, och efter utloggningen startsidan', async ({ page }) => {
  await page.route('**/api/auth/metod', (route) =>
    route.fulfill({ json: { google: true, test: true, anonym_lasning: false, lasarkonton: true } }),
  )
  await page.goto('/begrepp?fel=inloggning-misslyckades')
  await expect(page.getByTestId('inloggningsfel')).toHaveText('Inloggningen misslyckades. Försök igen.')
  await page.getByRole('button', { name: 'Logga in som läsare (test)' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Begrepp')
  await expect(page).toHaveURL(/\/begrepp$/)
  await expect(page).toHaveTitle(/^Begrepp ·/)

  await page.getByTestId('anvandare').getByRole('button', { name: 'Logga ut' }).click()
  await expect(page.getByTestId('oppen-startsida')).toBeVisible()
  await expect(page).toHaveURL(/:\d+\/$/)
  await expect(page.getByTestId('djuplank')).toHaveCount(0)
})

test('den som tar bort sitt konto får beskedet på startsidan', async ({ page }) => {
  await page.route('**/api/auth/metod', (route) =>
    route.fulfill({ json: { google: true, test: true, anonym_lasning: false, lasarkonton: true } }),
  )
  expect((await page.request.post('/api/auth/test/lasare')).ok()).toBeTruthy()
  await page.goto('/konto')
  await page.getByTestId('ta-bort-mitt-konto').click()
  await page.getByTestId('ja-ta-bort-konto').click()
  await expect(page.getByTestId('oppen-startsida')).toBeVisible()
  await expect(page.getByTestId('konto-borttaget')).toBeVisible()
  await expect(page.getByTestId('djuplank')).toHaveCount(0)
  await expect(google(page)).toHaveAttribute('href', '/api/auth/google/start')
})

test('felmeddelandet beror på om alla får läsarkonto, och felkoden följer inte med till sidan', async ({ page }) => {
  await stang(page, false)
  await page.goto('/politik?organ=KF&fel=ej-behorig')
  await expect(page.getByTestId('inloggningsfel')).toContainText('har inte åtkomst')
  await expect(page.getByTestId('inloggningstext')).toContainText('bara den som redan har ett konto')
  await expect(page.locator('body')).not.toContainText(/testversion|inbjud/i)
  await expect(google(page)).toHaveAttribute('href', '/api/auth/google/start?mal=%2Fpolitik%3Forgan%3DKF')
  await page.unrouteAll()
  await stang(page, true)
  await page.reload()
  await expect(page.getByTestId('inloggningsfel')).toContainText('inte har bekräftat kontots e-postadress')
})

for (const [enhet, viewport] of [
  ['dator', { width: 1280, height: 800 }],
  ['mobil', { width: 375, height: 812 }],
] as const) {
  test(`axe: de öppna sidorna på ${enhet}`, async ({ page }) => {
    await stang(page)
    await page.setViewportSize(viewport)
    for (const adress of ['/', '/politik?fel=ej-behorig', '/om', '/integritet', '/tillganglighet']) {
      await page.goto(adress)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await granska(page)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width)
    }
    if (enhet === 'mobil') {
      // Inloggningen går att nå med tangentbordet, efter länken Hoppa till innehållet.
      await page.goto('/')
      await page.keyboard.press('Tab')
      await expect(page.getByRole('link', { name: 'Hoppa till innehållet' })).toBeFocused()
      await page.keyboard.press('Enter')
      await expect(page.locator('main')).toBeFocused()
      await page.keyboard.press('Tab')
      await expect(google(page)).toBeFocused()
    }
  })
}
