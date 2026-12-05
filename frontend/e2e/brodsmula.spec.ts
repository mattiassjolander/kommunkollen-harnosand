import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// En brödsmula per sida (#262): bara Brodsmula i App.vue ritar en, och detaljvyerna lägger till led med
// useBrodsmula. Sidans eget namn står i h1 och inte i brödsmulan. Kommunfullmäktige 2026-03-23 är inspelat.

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar kommunfullmäktiges protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

/** Högst en brödsmula och ett nav-landmärke för den, och sidan klarar axe. */
async function enBrodsmula(page: Page, text: string) {
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
  await expect(page.getByRole('navigation', { name: /Brödsmulor|Du är här/ })).toHaveCount(1)
  await expect(page.getByTestId('brodsmula')).toHaveText(text)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

test('detaljsidorna har en brödsmula, och paragrafen leder tillbaka till sammanträdet', async ({ page, request }) => {
  await page.request.post('/api/auth/logga-ut')
  const kf = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const sammantrade = await (await request.get(`${api}/api/sammantraden/${kf.id}`)).json()
  const namn = `${sammantrade.organ.namn} 2026-03-23`

  // Sammanträdet: dess namn står i h1, så brödsmulan är bara huvudvyn.
  await page.goto(`/politik/sammantraden/${kf.id}`)
  await enBrodsmula(page, 'Politik och beslut ›')

  // Paragrafen: Politik och beslut › sammanträdet ›, med länk tillbaka.
  let arende: number | null = null
  for (const p of kf.paragrafer as number[]) {
    const b = await (await request.get(`${api}/api/sammantraden/${kf.id}/behandlingar/${p}`)).json()
    if (b.arende) {
      arende = b.arende.id
      break
    }
  }
  await page.goto(`/politik/sammantraden/${kf.id}/paragraf/${kf.paragrafer[0]}`)
  await enBrodsmula(page, `Politik och beslut › ${namn} ›`)
  await page.getByTestId('brodsmula').getByRole('link', { name: namn }).click()
  await expect(page).toHaveURL(new RegExp(`/politik/sammantraden/${kf.id}$`))
  // Paragrafens led rensas vid sidbyte.
  await enBrodsmula(page, 'Politik och beslut ›')

  // Ledamoten: undervyn Ledamöter står med, namnet står i h1.
  const ledamot = (sammantrade.narvaro as { ledamot_id: number | null }[]).find((p) => p.ledamot_id)!.ledamot_id
  await page.goto(`/politik/ledamoter/${ledamot}`)
  await enBrodsmula(page, 'Politik och beslut › Ledamöter ›')

  // Ärendet: alltid Politik och beslut ›, oavsett status.
  expect(arende).not.toBeNull()
  await page.goto(`/politik/arenden/${arende}`)
  await enBrodsmula(page, 'Politik och beslut ›')
})
