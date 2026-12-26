import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import type { Behandling, Behandlingsstatistik, Sammantrade, Sammantradesrad } from '../src/api'
import { WCAG } from './wcag'

// Paragrafer på bildsidor (#358). Tolkningen prövas i backend/tests/test_bildsidor.py. Här byts svaret för
// KF 2025-03-24 ut, så att en paragraf inte kunde läsas, en saknar sin sida i PDF:en och en är läst med OCR.
const api = `http://127.0.0.1:${API_PORT}`
const PROTOKOLL = 'https://harnosand.se/download/18.1/1/Protokoll.pdf'

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar fullmäktiges protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/auth/logga-ut`)).ok()).toBeTruthy()
})

async function axe(page: Page) {
  await page.waitForLoadState('networkidle')
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

/** Sammanträdet med den andra paragrafen oläst, en paragraf efter den sista utan sida och den första läst med OCR. */
async function medBildsidor(page: Page) {
  const rader = (await (await page.request.get('/api/sammantraden?organ=KF')).json()) as Sammantradesrad[]
  const id = rader.find((s) => s.datum === '2025-03-24')!.id
  const ett = (await (await page.request.get(`/api/sammantraden/${id}`)).json()) as Sammantrade
  const nummer = ett.behandlingar.map((b) => b.paragraf)
  const [forsta, olast, sista] = [nummer[0], nummer[1], nummer[nummer.length - 1] + 1]
  await page.route(new RegExp(`/api/sammantraden/${id}$`), (route) =>
    route.fulfill({
      json: {
        ...ett,
        behandlingar: ett.behandlingar
          .filter((b) => b.paragraf !== olast)
          .map((b) => (b.paragraf === forsta ? { ...b, ocr: true } : b)),
        olasta_paragrafer: [
          { paragraf: olast, sida: 7, saknad_sida: null, url: `${PROTOKOLL}#page=7` },
          { paragraf: sista, sida: null, saknad_sida: 26, url: PROTOKOLL },
        ],
      } satisfies Sammantrade,
    }),
  )
  return { id, forsta, olast, sista, nummer }
}

for (const lage of ['light', 'dark'] as const) {
  for (const bredd of [1280, 390]) {
    test(`olästa paragrafer på sin plats i listan, ${lage}, ${bredd} px`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: lage })
      await page.setViewportSize({ width: bredd, height: 900 })
      const { id, forsta, olast, sista, nummer } = await medBildsidor(page)
      await page.goto(`/politik/sammantraden/${id}`)
      const lista = page.getByTestId('behandlingar')
      await expect(lista.locator('[data-paragraf]')).toHaveCount(nummer.length + 1)
      const ordning = await lista.locator('[data-paragraf]').evaluateAll((e) => e.map((x) => Number(x.getAttribute('data-paragraf'))))
      expect(ordning).toEqual([...nummer, sista])

      const olasta = page.getByTestId('olast-paragraf')
      await expect(olasta).toHaveText([
        `§ ${olast} Paragrafen kan inte läsas. Se sidan 7 i protokollet (PDF, harnosand.se)`,
        `§ ${sista} Paragrafen kan inte läsas. Sidan 26 saknas i kommunens PDF. Se protokollet (PDF, harnosand.se)`,
      ])
      await expect(olasta.first().getByRole('link')).toHaveAttribute('href', `${PROTOKOLL}#page=7`)
      await expect(lista.locator(`[data-paragraf="${forsta}"]`).getByTestId('paragraf-ocr')).toHaveText('Läst med OCR')
      await expect(page.getByTestId('paragraf-ocr')).toHaveCount(1)
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
      await axe(page)

      // En filtrerad lista visar bara behandlingar som passar filtret.
      await page.goto(`/politik/sammantraden/${id}?visa=beslut`)
      await expect(page.getByTestId('antal-visade')).toBeVisible()
      await expect(olasta).toHaveCount(0)
    })
  }
}

test('en paragraf läst med OCR märks på sin sida', async ({ page }) => {
  const { id, forsta } = await medBildsidor(page)
  await page.route(new RegExp(`/api/sammantraden/${id}/behandlingar/${forsta}$`), async (route) => {
    const svar = await route.fetch()
    await route.fulfill({ response: svar, json: { ...((await svar.json()) as Behandling), ocr: true } })
  })
  await page.goto(`/politik/sammantraden/${id}/paragraf/${forsta}`)
  await expect(page.getByTestId('last-med-ocr')).toBeVisible()
})

test('statistiken anger hur många paragrafer som inte kunde läsas', async ({ page }) => {
  let antal = 2
  await page.route(/\/api\/statistik\/behandlingar\?/, async (route) => {
    const svar = await route.fetch()
    const data = (await svar.json()) as Behandlingsstatistik
    data.underlag.olasta_paragrafer = antal
    await route.fulfill({ response: svar, json: data })
  })
  await page.goto('/politik/statistik')
  const rad = page.getByTestId('olasta-paragrafer')
  await expect(rad).toHaveText('2 paragrafer i protokollen kunde inte läsas och ingår inte i siffrorna.')
  antal = 0
  await page.reload()
  await expect(page.getByTestId('underlag')).toBeVisible()
  await expect(rad).toHaveCount(0)
})
