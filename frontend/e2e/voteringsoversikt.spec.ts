import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { WCAG } from './wcag'
import { API_PORT } from '../playwright.config'

// Voteringar: hur partierna röstade, sida vid sida (#295). Antalen jämförs med API:t, som backendtesterna
// kontrollerar. Dagens datum är låst till 2026-11-20 (playwright.config.ts), så den pågående mandatperioden är
// 2026–2030, som ännu inte har några voteringar i inspelningarna.
const api = `http://127.0.0.1:${API_PORT}`
const PARTIER = ['C', 'KD', 'L', 'M', 'MP', 'S', 'SD', 'V']
const PERIOD_2022 = '/politik/voteringar?ar=mandatperiod&period=2022'

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000) // insamlingen tolkar protokollen
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

interface Oversikt {
  voteringar: unknown[]
  roster_lika: { parti: string; mot: { parti: string; lika: number; jamforbara: number; andel: number | null }[] }[]
  underlag: { voteringar: number; med_roster: number; roster_partilosa: number; delat: unknown[] }
}

async function oversikt(page: Page, q: string): Promise<Oversikt> {
  return (await page.request.get(`/api/voteringar?${q}`)).json()
}

async function granska(page: Page) {
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => ({ regel: v.id, element: v.nodes.map((n) => n.target.join(' ')) }))).toEqual([])
}

test('voteringar i menyn, med en kolumn per parti, röstade lika och underlag', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  const o = await oversikt(page, 'ar=mandatperiod&period=2022')
  const n = o.voteringar.length
  expect(n).toBeGreaterThan(6)
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Voteringar' }).click()
  await expect(page).toHaveURL(/\/politik\/voteringar$/)
  await expect(page.getByRole('heading', { name: 'Voteringar', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Voteringar · Politik och beslut · Kommunkollen Härnösand')
  await expect(page.getByRole('link', { name: 'Topplistor' }).first()).toBeVisible()

  // Standard: kommunfullmäktige och den pågående mandatperioden.
  await expect(page.getByTestId('voteringsurval')).toHaveValue('mandatperiod-2026')
  await expect(page.getByTestId('voteringsorgan')).toHaveValue('KF')
  await expect(page.getByTestId('inga-voteringar')).toBeVisible()

  // Valet speglas i URL:en.
  await page.getByTestId('voteringsurval').selectOption('mandatperiod-2022')
  await expect(page).toHaveURL(/ar=mandatperiod&period=2022/)
  const rader = page.getByTestId('voteringsrad')
  await expect(rader).toHaveCount(n)

  // Kolumnerna är partierna i bokstavsordning, som rubrikceller med scope.
  const tabell = page.getByTestId('partiernas-roster').getByRole('table')
  await expect(tabell.locator('thead th[scope="col"]')).toHaveText(['Votering', ...PARTIER])
  await expect(tabell.locator('tbody th[scope="row"]')).toHaveCount(n)

  // Nyast först. Raden har datum, organ, § och rubrik som länk, förslagen och vilket som vann.
  const datumen = await rader.evaluateAll((r) => r.map((x) => x.getAttribute('data-datum') ?? ''))
  expect(datumen).toEqual([...datumen].sort().reverse())
  const rad = page.locator('[data-testid="voteringsrad"][data-datum="2026-02-23"][data-paragraf="5"]')
  await expect(rad.getByRole('rowheader')).toContainText('2026-02-23 · Kommunfullmäktige')
  await expect(rad.getByTestId('forslag')).toHaveText('Ja: kommunstyrelsens förslag · Nej: Göran Sjögrens (SD) förslag')
  await expect(rad.getByTestId('vinnare')).toHaveText('Ja-förslaget vann')
  await expect(rad.locator('[data-testid="partirost"][data-parti="SD"]')).toHaveText('Nej')
  await expect(rad.locator('[data-testid="partirost"][data-parti="S"]')).toHaveText('Ja')
  const avstar = page.locator('[data-testid="voteringsrad"][data-datum="2026-03-23"] [data-testid="partirost"][data-parti="M"]')
  await expect(avstar).toHaveText('Avstår')

  // Röstade lika: matrisen med andel och antal, och – på diagonalen.
  const matris = page.getByTestId('rostade-lika')
  await expect(matris.locator('thead th[scope="col"]')).toHaveText(['Parti', ...PARTIER])
  await expect(matris.locator('tbody th[scope="row"]')).toHaveText(PARTIER)
  for (const a of ['S', 'L']) {
    const m = o.roster_lika.find((r) => r.parti === a)!.mot.find((x) => x.parti === (a === 'S' ? 'V' : 'M'))!
    await expect(
      matris.locator(`[data-testid="likarad"][data-parti="${a}"] [data-testid="lika"][data-parti="${m.parti}"]`),
    ).toHaveText(`${m.andel} % (${m.lika} av ${m.jamforbara})`)
  }
  const s = matris.locator('[data-testid="likarad"][data-parti="S"]')
  await expect(s.locator('[data-testid="lika"][data-parti="S"]')).toHaveText('–')

  // Underlag nederst.
  const underlag = page.getByTestId('underlag')
  const u = o.underlag
  await expect(underlag.getByTestId('underlag-antal')).toContainText(`${u.voteringar} voteringar i kommunfullmäktige`)
  await expect(underlag.getByTestId('underlag-antal')).toContainText(`varav ${u.med_roster} med röstlista`)
  if (u.roster_partilosa) {
    await expect(underlag.getByTestId('utan-parti')).toContainText(`${u.roster_partilosa} röster från partilösa`)
  }
  if (u.delat.length) await expect(underlag.getByTestId('delat').locator('li')).toHaveCount(u.delat.length)
  else await expect(underlag).toContainText('Inget parti röstade delat.')

  // Paragrafen öppnas från raden.
  await rad.getByRole('link').click()
  await expect(page).toHaveURL(/\/politik\/sammantraden\/\d+\/paragraf\/5$/)
})

test('organet, eller alla organ, väljs och speglas i URL:en', async ({ page }) => {
  await page.goto(PERIOD_2022)
  await expect(page.getByTestId('voteringsrad').first()).toBeVisible()
  await page.getByTestId('voteringsorgan').selectOption('KS')
  await expect(page).toHaveURL(/organ=KS/)
  await expect(page).toHaveURL(/period=2022/)
  // Andra tester kan ha samlat in kommunstyrelsens protokoll, så antalet jämförs med API:t.
  const ks = await oversikt(page, 'ar=mandatperiod&period=2022&organ=KS')
  await expect(page.getByTestId('voteringsrad')).toHaveCount(Math.min(ks.voteringar.length, 25))
  if (!ks.voteringar.length) await expect(page.getByTestId('inga-voteringar')).toContainText('kommunstyrelsen')
  await expect(page.getByTestId('underlag-antal')).toContainText(`${ks.underlag.voteringar} voteringar i kommunstyrelsen`)

  // Alla organ: voteringarna i alla organ tillsammans, och organet står på varje rad.
  const alla = await oversikt(page, 'ar=mandatperiod&period=2022&organ=alla')
  await page.getByTestId('voteringsorgan').selectOption({ label: 'Alla organ' })
  await expect(page).toHaveURL(/organ=alla/)
  await expect(page.getByTestId('voteringsrad')).toHaveCount(Math.min(alla.voteringar.length, 25))
  await expect(page.getByTestId('underlag-antal')).toContainText(`${alla.underlag.voteringar} voteringar i alla organ`)
  const forsta = alla.voteringar[0] as { sammantrade: { organ: { namn: string } } }
  await expect(page.getByTestId('voteringsrad').first().getByRole('rowheader')).toContainText(forsta.sammantrade.organ.namn)
})

for (const tema of ['light', 'dark'] as const) {
  test(`axe wcag22aa, ${tema === 'light' ? 'ljust' : 'mörkt'} läge`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: tema })
    await page.goto(PERIOD_2022)
    await expect(page.getByTestId('voteringsrad').first()).toBeVisible()
    await granska(page)
  })
}

test('på mobil rullar tabellerna i sina kort och sidan blir inte bredare än skärmen', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto(PERIOD_2022)
  await expect(page.getByTestId('voteringsrad').first()).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  // Voteringskolumnen står kvar när tabellen rullas i sidled.
  const forsta = page.getByTestId('voteringsrad').first().getByRole('rowheader')
  await expect(forsta).toHaveCSS('position', 'sticky')
  // Rullytorna nås med tangentbordet.
  for (const yta of await page.locator('.rulla').all()) await expect(yta).toHaveAttribute('tabindex', '0')
  await granska(page)
})

test('en rad utan känd vinnare visar ordförandens konstaterande (#359)', async ({ page }) => {
  const langt = `nämnden beslutat ${'mycket '.repeat(40)}`
  await page.route(/\/api\/voteringar\?/, async (route) => {
    const svar = await route.fetch()
    const o = await svar.json()
    ;[
      { vinnare: null, resultat: 'kommunstyrelsen har beslutat enligt liggande förslag' },
      { vinnare: null, resultat: null },
      { vinnare: null, resultat: langt },
      { vinnare: 'nej', resultat: 'ärendet återremitteras' },
    ].forEach((v, i) => Object.assign(o.voteringar[i], v))
    await route.fulfill({ response: svar, json: o })
  })
  await page.goto(PERIOD_2022)
  const vinnare = page.getByTestId('voteringsrad').getByTestId('vinnare')
  await expect(vinnare.nth(0)).toHaveText('Ordföranden konstaterar att kommunstyrelsen har beslutat enligt liggande förslag')
  await expect(vinnare.nth(1)).toHaveText('Utfallet anges inte')
  await expect(vinnare.nth(2)).toHaveText(/^Ordföranden konstaterar att nämnden beslutat mycket .*…$/)
  await expect(vinnare.nth(3)).toHaveText('Nej-förslaget vann')
  await granska(page)
})
