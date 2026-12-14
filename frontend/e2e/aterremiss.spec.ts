import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { WCAG } from './wcag'

// Skälen för en återremiss under beslutet och redaktörens koppling för hand (#347), i de inspelade protokollen:
// socialnämnden 2022-03-31 § 18 återremitterades, med ett skäl utan angiven person.
const api = `http://127.0.0.1:${API_PORT}`

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-ks', 'harnosand-protokoll-kf', 'harnosand-protokoll-soc']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
})

// Testfilerna delar databas, så en koppling för hand ligger inte kvar när ett test avbryts.
test.afterAll(async ({ request }) => {
  await request.post(`${api}/api/auth/test/redaktor`)
  for (const k of await (await request.get(`${api}/api/kopplingar?status=bekraftad`)).json()) {
    if (k.grund !== 'manuell') continue
    await request.post(`${api}/api/kopplingar/${k.id}/beslut`, { data: { status: 'avvisad', motivering: 'Bara ett test.' } })
  }
})

async function granska(page: Page) {
  // Notisikonen i sidhuvudet undantas: med fler än 99 nya saker står "99+" på den, som inte finns i knappens namn.
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).exclude('.notisknapp').analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

async function oppna(page: Page, organ: string, datum: string, paragraf: number) {
  const alla = await (await page.request.get(`/api/sammantraden?organ=${organ}`)).json()
  const { id } = alla.find((s: { datum: string }) => s.datum === datum)
  await page.goto(`/politik/sammantraden/${id}/paragraf/${paragraf}`)
  await expect(page.getByTestId('beslut')).toBeVisible()
}

test('skälen står direkt under beslutet men skilda från det', async ({ page }) => {
  await oppna(page, 'SOC', '2022-03-31', 18)
  await expect(page.getByTestId('beslut')).toContainText('att återremittera ärendet till förvaltningen')
  await expect(page.getByTestId('beslut')).not.toContainText('Återremissen ska resultera i')

  // I samma kort som beslutet, med egen underrubrik. Protokollet anger ingen person, så raden "Lämnat av" saknas.
  const kort = page.locator('section', { has: page.getByRole('heading', { name: 'Beslut', exact: true, level: 2 }) })
  const skal = kort.getByTestId('aterremisskal')
  await expect(skal.getByRole('heading', { name: 'Skäl för återremiss', level: 3 })).toBeVisible()
  await expect(skal.getByTestId('skal')).toHaveCount(1)
  await expect(skal.getByTestId('skaltext')).toContainText('En fullständig rapport avseende fjärde kvartalet 2021')
  await expect(skal.getByTestId('skal-personer')).toHaveCount(0)
  await expect(page.locator('.vyhuvud').getByText('Återremitterad')).toBeVisible()
  await granska(page)

  // En paragraf utan återremiss har inga skäl.
  await oppna(page, 'KF', '2026-03-23', 38)
  await expect(page.getByTestId('aterremisskal')).toHaveCount(0)
})

test('vem som lämnade skälet står under texten, med länk och parti', async ({ page }) => {
  // Två skäl med personer, som i kommunfullmäktige 2025-12-15 § 161. Protokollet finns inte bland inspelningarna.
  await page.route(/\/behandlingar\/18$/, async (route) => {
    const svar = await route.fetch()
    const b = await svar.json()
    b.aterremisskal = [
      { text: 'Det första skälet.\n1. En punkt.', personer: [
        { namn: 'Glenn Sehlin', parti: 'SD', ledamot_id: 1 }, { namn: 'Eva-Clara Viklund', parti: 'M', ledamot_id: null }] },
      { text: 'Det andra skälet.', personer: [{ namn: 'Carl-Fredrik Edgren', parti: 'V', ledamot_id: null }] },
    ]
    await route.fulfill({ response: svar, json: b })
  })
  await oppna(page, 'SOC', '2022-03-31', 18)
  const personer = page.getByTestId('skal-personer')
  await expect(personer).toHaveText([/^\s*Lämnat av Glenn Sehlin\s+SD,\s+Eva-Clara Viklund\s+M\s*$/, /^\s*Lämnat av Carl-Fredrik Edgren\s+V\s*$/])
  await expect(personer.first().getByRole('link')).toHaveText('Glenn Sehlin')
  await expect(personer.first().getByRole('link')).toHaveAttribute('href', '/politik/ledamoter/1')
  await granska(page)
})

test('läsaren ser ingen ruta för att koppla', async ({ page }) => {
  await oppna(page, 'SOC', '2022-03-31', 18)
  await expect(page.getByTestId('koppla')).toHaveCount(0)
})

test('redaktören kopplar för hand med bara tangentbordet och ändrar sedan kopplingen', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  await oppna(page, 'SOC', '2022-03-31', 18)
  const ruta = page.getByTestId('koppla')
  await expect(ruta.getByRole('heading', { name: 'Koppla till ett annat ärende' })).toBeVisible()

  // Utan sökvillkor står felet i klartext.
  await ruta.getByTestId('koppla-sokknapp').focus()
  await page.keyboard.press('Enter')
  await expect(ruta.getByRole('alert')).toContainText('Skriv minst två tecken')

  await ruta.getByTestId('koppla-sok').focus()
  await page.keyboard.type('Borgenstak från 2026')
  await page.keyboard.press('Tab')
  await expect(ruta.getByTestId('koppla-organ')).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await page.keyboard.press('Enter')
  const traffar = ruta.getByTestId('koppla-traff')
  await expect(traffar).toHaveCount(2)
  await expect(ruta.getByTestId('koppla-antal')).toHaveText('2 behandlingar')
  await expect(traffar.first()).toContainText('§ 38 Borgenstak från 2026')
  await expect(traffar.first()).toContainText('Kommunfullmäktige')

  // Välj den andra träffen med piltangenten, skriv motiveringen och skicka.
  await ruta.getByRole('radio').first().focus()
  await page.keyboard.press('Space')
  await page.keyboard.press('ArrowDown')
  await expect(ruta.getByRole('radio').nth(1)).toBeChecked()
  await page.keyboard.press('Tab')
  await expect(ruta.getByTestId('koppla-motivering')).toBeFocused()
  await page.keyboard.type('Testets motivering.')
  await page.keyboard.press('Tab')
  await expect(ruta.getByTestId('koppla-spara')).toBeFocused()
  await page.keyboard.press('Enter')

  // Beskedet får fokus, och ärendets väg uppdateras utan omladdning.
  const klar = ruta.getByTestId('koppla-klar')
  await expect(klar).toBeFocused()
  await expect(page.getByTestId('tidslinje-steg').filter({ hasText: 'Kommunstyrelsen, 24 feb 2026 § 31' })).toHaveCount(1)
  await granska(page)

  // Kopplingen går att ändra under Redaktion › Kopplingar.
  await klar.getByRole('link').click()
  await expect(page).toHaveURL(/\/redaktion\/kopplingar\?status=bekraftad&koppling=\d+$/)
  const kort = page.locator('.kort.vald')
  await expect(kort.getByTestId('kopplingsstatus')).toHaveText(/Bekräftad av redaktör, kopplad för hand/)
  await expect(kort.getByTestId('historik').locator('li').last()).toContainText('”Testets motivering.”')
  const formular = kort.getByTestId('andra-formular')
  await formular.getByLabel('Avvisa').check()
  await formular.getByTestId('motivering').fill('Bara ett test.')
  await formular.getByTestId('spara-beslut').click()
  await expect(kort.getByTestId('kopplingsstatus')).toHaveAttribute('data-status', 'avvisad')
  await page.request.post('/api/auth/logga-ut')
})

test('ett fel från servern visas, och valet står kvar', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  // KF § 38 och KS § 31 "Borgenstak från 2026" hör redan till samma ärende.
  await oppna(page, 'KF', '2026-03-23', 38)
  const ruta = page.getByTestId('koppla')
  await ruta.getByTestId('koppla-sok').fill('Borgenstak från 2026')
  await ruta.getByTestId('koppla-organ').selectOption('KS')
  await ruta.getByTestId('koppla-datum').fill('2026-02-24')
  await ruta.getByTestId('koppla-sokknapp').click()
  await expect(ruta.getByTestId('koppla-traff')).toHaveCount(1)
  await ruta.getByTestId('koppla-motivering').fill('Samma ärende.')
  await ruta.getByTestId('koppla-spara').click()
  await expect(ruta.getByRole('alert')).toHaveText('Välj behandlingen som hör till samma ärende.')
  await expect(ruta.getByRole('radio')).toBeFocused()
  await ruta.getByRole('radio').check()
  await ruta.getByTestId('koppla-spara').click()
  await expect(ruta.getByRole('alert')).toHaveText('Behandlingarna hör redan till samma ärende')
  await expect(ruta.getByTestId('koppla-motivering')).toHaveValue('Samma ärende.')
  await page.request.post('/api/auth/logga-ut')
})

for (const lage of ['light', 'dark'] as const) {
  test.describe(`mobil 390 px, ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, () => {
    test.use({ colorScheme: lage, viewport: { width: 390, height: 844 } })
    test('axe och ingen sidledsrullning: skälen och kopplingsformuläret med träffar', async ({ page }) => {
      await page.request.post('/api/auth/test/redaktor')
      await oppna(page, 'SOC', '2022-03-31', 18)
      await expect(page.getByTestId('aterremisskal')).toBeVisible()
      const ruta = page.getByTestId('koppla')
      await ruta.getByTestId('koppla-sok').fill('förslag')
      await ruta.getByTestId('koppla-sokknapp').click()
      await expect(ruta.getByTestId('koppla-traff').first()).toBeVisible()
      await granska(page)
      for (const del of [page.getByTestId('aterremisskal'), ruta]) {
        const { x, width } = (await del.boundingBox())!
        expect(x).toBeGreaterThanOrEqual(0)
        expect(x + width).toBeLessThanOrEqual(390)
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
      await page.request.post('/api/auth/logga-ut')
    })
  })
}
