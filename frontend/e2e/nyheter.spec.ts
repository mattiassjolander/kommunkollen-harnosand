import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Nyheter från kommunen och länkar till tidningsartiklar (#238). Kommunens RSS-flöde Kommun & styrning är inspelat
// med de åtta senaste nyheterna (backend/tests/fixtures/nyheter). Länken till en tidningsartikel läggs på den första
// behandlingen vid kommunfullmäktige 2026-03-23 (inspelat).

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar kommunfullmäktiges protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-kf', 'harnosand-nyheter']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
})

async function granska(page: Page) {
  await page.waitForLoadState('networkidle')
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

test('översikten visar de fem senaste nyheterna och nyhetssidan alla, nyast först', async ({ page }) => {
  await page.goto('/')
  const oversikt = page.getByTestId('oversikt-nyheter')
  await expect(oversikt.getByRole('heading', { name: 'Nyheter från kommunen', level: 2 })).toBeVisible()
  await expect(oversikt.getByTestId('nyhet')).toHaveCount(5)
  const forsta = oversikt.getByTestId('nyhet').first()
  await expect(forsta).toContainText('Test av Sveriges nya varningssystem SE-Alert')
  await expect(forsta).toContainText('1 dec 2026')
  await expect(forsta.getByRole('link')).toHaveAttribute(
    'href',
    /^https:\/\/harnosand\.se\/kommun--styrning\/nyheter-fran-kommun--styrning\/.*se-alert\.html$/,
  )
  await granska(page)

  await oversikt.getByRole('link', { name: 'Alla nyheter från kommunen' }).click()
  await expect(page).toHaveURL(/\/politik\/nyheter$/)
  await expect(page.getByRole('heading', { name: 'Nyheter från kommunen', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Nyheter från kommunen · Politik och beslut · Kommunkollen Härnösand')
  const nyheter = page.getByTestId('nyhet')
  await expect(nyheter).toHaveCount(8)
  await expect(nyheter.first()).toContainText('Den 7 december klockan 15.00 skickas ett testmeddelande ut')
  await expect(nyheter.last()).toContainText('Granskning av näringslivsverksamheten')
  const datum = await nyheter.locator('time').evaluateAll((t) => t.map((e) => e.getAttribute('datetime') ?? ''))
  expect(datum).toEqual([...datum].sort().reverse())
  await expect(page.getByTestId('kallrad')).toContainText('harnosand.se, Nyheter från Kommun & styrning')
  await expect(page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Nyheter från kommunen' }))
    .toHaveAttribute('aria-current', 'page')
  await granska(page)
})

// Nyheterna först på översikten och oberoende av nyckeltalen (#276), i ljust och mörkt läge.
for (const lage of ['light', 'dark'] as const) {
  test.describe(lage === 'light' ? 'ljust läge' : 'mörkt läge', () => {
    test.use({ colorScheme: lage })

    test('översikten: nyheterna ligger före Nyckeltal, direkt under ingressen', async ({ page }) => {
      await page.goto('/')
      const nyheter = page.getByRole('heading', { name: 'Nyheter från kommunen', level: 2 })
      const nyckeltal = page.getByRole('heading', { name: 'Nyckeltal', level: 2 })
      await expect(nyheter).toBeVisible()
      await expect(nyckeltal).toBeVisible()
      const rubriker = await page.locator('main h1, main h2').allTextContents()
      expect(rubriker.slice(0, 3)).toEqual(['Översikt', 'Nyheter från kommunen', 'Nyckeltal'])
      // Full bredd: rutan är lika bred som nyckeltalens sektion.
      const rutan = (await page.getByTestId('oversikt-nyheter').boundingBox())!
      const sektion = (await page.locator('section', { has: nyckeltal }).boundingBox())!
      expect(Math.round(rutan.width)).toBe(Math.round(sektion.width))
      await expect(page.locator('.ingress').first()).toContainText('Det senaste från kommunen')
      await granska(page)
    })

    test('översikten visar nyheterna när nyckeltalen inte går att hämta', async ({ page }) => {
      await page.route('**/api/ekonomi', (route) => route.fulfill({ status: 500, body: 'Internt fel' }))
      await page.goto('/')
      await expect(page.getByText(/^Kunde inte hämta nyckeltalen/)).toBeVisible()
      await expect(page.getByRole('heading', { name: 'Nyckeltal', level: 2 })).toHaveCount(0)
      const nyheter = page.getByTestId('oversikt-nyheter')
      await expect(nyheter.getByTestId('nyhet')).toHaveCount(5)
      await expect(nyheter.getByRole('link', { name: 'Alla nyheter från kommunen' })).toBeVisible()
      await granska(page)
    })
  })
}

test('en länk till en tidningsartikel från utkast till publicerad, sedd som läsare', async ({ page, request }) => {
  const sammantraden = await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()
  const kf = sammantraden.find((s: { datum: string }) => s.datum === '2026-03-23')
  const paragraf: number = kf.paragrafer[0]
  const { rubrik } = await (await request.get(`${api}/api/sammantraden/${kf.id}/behandlingar/${paragraf}`)).json()
  const adress = `/politik/sammantraden/${kf.id}/paragraf/${paragraf}`
  // Databasen finns kvar mellan körningar, så artikeln är unik för körningen.
  const kod = Date.now().toString(36)
  const titel = `Fullmäktige sammanträdde i mars ${kod}`
  const url = `https://www.allehanda.se/artikel/fullmaktige-mars-${kod}`

  // Redaktören lägger till länken på behandlingen.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto(adress)
  const sektion = page.getByTestId('artikellankar')
  await sektion.getByTestId('lagg-till-artikellank').click()
  const formular = sektion.getByTestId('artikellank-formular')
  await formular.getByTestId('artikel-url').fill(url)
  await formular.getByTestId('artikel-titel').fill(titel)
  await expect(formular.getByTestId('artikel-kalla')).toHaveValue('Tidningen Ångermanland')
  await formular.getByTestId('artikel-datum').fill('2026-03-24')
  await granska(page)
  await formular.getByTestId('spara-artikellank').click()
  await expect(sektion.getByTestId('artikellank-sparad')).toBeVisible()

  // Utkastet syns inte för läsaren.
  await page.request.post('/api/auth/logga-ut')
  await page.goto(adress)
  await expect(page.getByRole('heading', { name: 'Beslut', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: titel })).toHaveCount(0)

  // Redaktören kan inte godkänna sin egen länk. Utgivaren granskar och publicerar.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/tidningsartiklar')
  const eget = page.getByTestId('artikellankar-utkast').getByTestId('artikellank-rad').filter({ hasText: titel })
  await expect(eget).toHaveCount(1)
  await expect(eget.getByTestId('granska')).toHaveCount(0)
  await expect(eget.getByTestId('egen')).toBeVisible()

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/politik')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await nav.getByRole('link', { name: 'Redaktion' }).click()
  await nav.getByRole('link', { name: 'Tidningsartiklar' }).click()
  await expect(page).toHaveURL(/\/redaktion\/tidningsartiklar$/)
  const rad = (status: string) =>
    page.getByTestId(`artikellankar-${status}`).getByTestId('artikellank-rad').filter({ hasText: titel })
  const utkast = rad('utkast')
  await expect(utkast).toContainText(titel)
  await expect(utkast).toContainText(`§ ${paragraf} ${rubrik}`)
  await expect(utkast).toContainText('Tidningen Ångermanland')
  await granska(page)
  await utkast.getByTestId('granska').click()
  await rad('granskad').getByTestId('publicera').click()
  await expect(rad('publicerad')).toHaveCount(1)

  // Läsaren ser länken på behandlingen och på ärendet.
  await page.request.post('/api/auth/logga-ut')
  await page.goto(adress)
  const lank = page.getByTestId('artikellankar').getByTestId('artikellank').filter({ hasText: titel })
  await expect(lank).toHaveCount(1)
  await expect(lank.getByRole('link', { name: titel })).toHaveAttribute('href', url)
  await expect(lank).toContainText('Tidningen Ångermanland · 24 mars 2026')
  await expect(page.getByTestId('lagg-till-artikellank')).toHaveCount(0)
  await granska(page)

  await page.getByTestId('arendelank').click()
  await expect(page).toHaveURL(/\/politik\/arenden\/\d+$/)
  const pa = page.getByTestId('artikellankar').getByTestId('artikellank').filter({ hasText: titel })
  await expect(pa.getByRole('link', { name: titel })).toBeVisible()
  await expect(pa.getByRole('link', { name: `Kommunfullmäktige 2026-03-23 § ${paragraf}` })).toBeVisible()
  await granska(page)
})
