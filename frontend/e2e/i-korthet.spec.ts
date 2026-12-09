import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page, type Route } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { WCAG } from './wcag'

// "I korthet" (#293): paragraferna med oenighet, återremiss eller bordläggning överst på sammanträdets sida.
// Urvalet räknas i backend. Kommunfullmäktige 2026-02-23 är inspelat: § 5 har votering 37–6 och reservation från SD.
const api = `http://127.0.0.1:${API_PORT}`

type Rad = { paragraf: number; rubrik: string | null }
type Data = {
  id: number
  tolkning: string
  behandlingar: Rad[]
  sammanstallning: {
    oenighet: { enigt: boolean; paragrafer: number; voteringar: number; reservationer: number; partier: string[] }
    i_korthet: { antal: number; rader: Record<string, unknown>[] }
    filter: Record<string, number[]>
  } | null
}

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar protokollen
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/auth/logga-ut`)).ok()).toBeTruthy()
})

async function kf20260223(page: Page) {
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByRole('rowheader').getByRole('link').click()
  await expect(page.getByTestId('sammanstallning')).toBeVisible()
}

async function axe(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

// Ändrar svaret för sammanträdet innan sidan får det.
async function andra(page: Page, f: (data: Data) => void) {
  await page.route(/\/api\/sammantraden\/\d+$/, async (route: Route) => {
    const svar = await route.fetch()
    const data = (await svar.json()) as Data
    f(data)
    await route.fulfill({ response: svar, json: data })
  })
}

test('rutan står mellan sammanställningen och Behandlingar, med backendens rader och detaljer', async ({ page }) => {
  const svar = page.waitForResponse(/\/api\/sammantraden\/\d+$/)
  await kf20260223(page)
  const data = (await (await svar).json()) as Data
  const ruta = page.getByTestId('i-korthet')
  await expect(ruta.getByRole('heading', { level: 2 })).toHaveText('I korthet')
  await expect(ruta).toContainText('Ärenden med oenighet, återremiss eller bordläggning.')
  await expect(ruta).not.toContainText(/viktigast/i)

  // Placeringen: efter sammanställningen och före Behandlingar.
  const ordning = await page.evaluate(() => {
    const y = (sel: string) => document.querySelector(sel)!.getBoundingClientRect().top
    return [y('[data-testid="sammanstallning"]'), y('[data-testid="i-korthet"]'), y('#beh-rubrik')]
  })
  expect(ordning).toEqual([...ordning].sort((a, b) => a - b))

  // Raderna är backendens, i protokollets ordning, och länkar till paragrafen.
  const rader = ruta.getByTestId('i-korthet-rad')
  const paragrafer = data.sammanstallning!.i_korthet.rader.map((r) => String(r.paragraf))
  expect(paragrafer.length).toBeGreaterThan(0)
  expect(paragrafer.length).toBeLessThanOrEqual(8)
  await expect(rader).toHaveCount(paragrafer.length)
  for (const [i, p] of paragrafer.entries()) await expect(rader.nth(i)).toHaveAttribute('data-paragraf', p)
  const p5 = ruta.locator('[data-testid="i-korthet-rad"][data-paragraf="5"]')
  await expect(p5.getByRole('link')).toHaveAttribute('href', `/politik/sammantraden/${data.id}/paragraf/5`)
  await expect(p5.getByTestId('i-korthet-votering').first()).toContainText('Votering 37–6')
  await expect(p5.getByTestId('i-korthet-reservation')).toContainText(/Reservation: ([A-Z]+, )*SD(, [A-Z]+)*/)
  // Votering och Reservation har samma fyllning som märkningarna (#319).
  await expect(p5.getByTestId('i-korthet-votering').first().locator('.chip')).toHaveClass(/fylld votering/)
  await expect(p5.getByTestId('i-korthet-reservation').locator('.chip')).toHaveClass(/fylld reservation/)
  const fyllning = await p5.getByTestId('i-korthet-votering').first().locator('.chip')
    .evaluate((e) => getComputedStyle(e).backgroundColor)
  expect(fyllning).not.toBe('rgba(0, 0, 0, 0)')
  // Ingen beslutstext.
  await expect(ruta.locator('.beslut')).toHaveCount(0)
  // Få rader: ingen länk "Visa alla".
  if (data.sammanstallning!.i_korthet.antal <= 8) await expect(ruta.getByTestId('i-korthet-visa-alla')).toHaveCount(0)

  // Klickbara ytor är minst 24 px höga.
  for (const l of await ruta.getByRole('link').all()) expect((await l.boundingBox())!.height).toBeGreaterThanOrEqual(24)
  await axe(page)
})

test('fler än 8: "Visa alla N" filtrerar Behandlingar till samma urval, med filtret i URL:en', async ({ page }) => {
  let urval: number[] = []
  await andra(page, (data) => {
    // Tio paragrafer i urvalet, och backend ger de 8 första raderna.
    urval = data.behandlingar.slice(0, 10).map((b) => b.paragraf)
    data.sammanstallning!.filter.i_korthet = urval
    data.sammanstallning!.i_korthet = {
      antal: urval.length,
      rader: data.behandlingar.slice(0, 8).map((b) => ({
        paragraf: b.paragraf, rubrik: b.rubrik, oenighet: false, voteringar: [], reservation: null,
        yrkanden_fran: ['SD', 'S'], aterremitterad: true, bordlagd: false,
      })),
    }
  })
  await kf20260223(page)
  const ruta = page.getByTestId('i-korthet')
  await expect(ruta.getByTestId('i-korthet-rad')).toHaveCount(8)
  await expect(ruta.getByTestId('i-korthet-yrkanden').first()).toHaveText('Yrkanden från: SD, S')
  await expect(ruta.getByTestId('i-korthet-rad').first()).toContainText('Återremitterad')
  const visaAlla = ruta.getByTestId('i-korthet-visa-alla')
  await expect(visaAlla).toHaveText('Visa alla 10')
  expect((await visaAlla.boundingBox())!.height).toBeGreaterThanOrEqual(24)
  await axe(page)

  await visaAlla.click()
  await expect(page).toHaveURL(/visa=i_korthet/)
  await expect(page.getByTestId('behandling')).toHaveCount(10)
  expect(await page.getByTestId('behandling').evaluateAll((el) => el.map((e) => Number(e.dataset.paragraf)))).toEqual(urval)
  await expect(page.getByTestId('antal-visade')).toContainText('med oenighet, återremiss eller bordläggning')
  await expect(visaAlla).toHaveAttribute('aria-pressed', 'true')

  // Länken går att dela: filtret finns kvar när sidan laddas om.
  await page.reload()
  await expect(page.getByTestId('behandling')).toHaveCount(10)
})

test('inget i urvalet: rutan och sammanställningen påstår aldrig enighet', async ({ page }) => {
  await andra(page, (data) => {
    data.sammanstallning!.i_korthet = { antal: 0, rader: [] }
    data.sammanstallning!.oenighet = { enigt: true, paragrafer: 0, voteringar: 0, reservationer: 0, partier: [] }
  })
  await kf20260223(page)
  const ruta = page.getByTestId('i-korthet')
  await expect(ruta.getByTestId('i-korthet-ingen')).toHaveText(
    'Protokollet visar ingen oenighet, återremiss eller bordläggning.',
  )
  await expect(ruta).not.toContainText(/(^|[^o])enig/i)
  await expect(ruta.getByTestId('i-korthet-visa-alla')).toHaveCount(0)
  const sammanstallning = page.getByTestId('sammanstallning')
  await expect(sammanstallning.getByTestId('ingen-oenighet')).toHaveText('Protokollet visar ingen oenighet')
  await expect(sammanstallning).not.toContainText(/(^|[^o])enig/i)
  await axe(page)
})

test('ett protokoll som inte kunde tolkas har ingen ruta', async ({ page }) => {
  await andra(page, (data) => {
    data.tolkning = 'ej_tolkad'
    data.sammanstallning = null
  })
  await kf20260223(page)
  await expect(page.getByTestId('ingen-sammanstallning')).toBeVisible()
  await expect(page.getByTestId('i-korthet')).toHaveCount(0)
})

for (const lage of ['light', 'dark'] as const) {
  test(`rutan i ${lage === 'light' ? 'ljust' : 'mörkt'} läge klarar axe`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: lage })
    await kf20260223(page)
    await expect(page.getByTestId('i-korthet-rad').first()).toBeVisible()
    await page.getByTestId('i-korthet').screenshot({ path: `test-results/i-korthet-${lage}.png` })
    await axe(page)
  })
}
