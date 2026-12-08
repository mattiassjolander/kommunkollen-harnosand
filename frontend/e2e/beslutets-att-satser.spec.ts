import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { WCAG } from './wcag'
import { API_PORT } from '../playwright.config'

// Beslutets att-satser (#296): ett beslut med två eller fler att-satser visas som en punktlista under inledningen,
// ett beslut med en att-sats som löptext. Det gäller sammanträdets Behandlingar, paragrafsidans Beslut och
// ärendesidans Slutligt beslut, med samma komponent som yrkandenas att-satser (#284).

const api = `http://127.0.0.1:${API_PORT}`

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000) // insamlingen tolkar ett femtiotal protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

async function granska(page: Page) {
  await page.waitForLoadState('networkidle')
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

// KF 2025-03-24 § 25 har tre att-satser, KF 2026-02-23 § 3 en. Båda är ärenden med ett slutligt beslut.
const LISTA = { datum: '2025-03-24', paragraf: 25 }
const LOPTEXT = { datum: '2026-02-23', paragraf: 3 }
const ENSAM = 'Kommunfullmäktige beslutar att anse frågan besvarad.'

async function forvantaLista(beslut: Locator) {
  await expect(beslut.getByTestId('inledning')).toHaveText('Kommunfullmäktige beslutar')
  const satser = beslut.getByTestId('att-satser').getByRole('listitem')
  await expect(satser).toHaveCount(3)
  // Satserna står som i protokollet, med skiljetecknen och ett avslutande "samt".
  await expect(satser).toHaveText([
    'att interpellationen får ställas,',
    'att interpellationen besvaras på sittande möte, samt',
    'att anse interpellationen besvarad.',
  ])
  await expect(beslut.getByTestId('lopande')).toHaveCount(0)
}

async function forvantaLoptext(beslut: Locator) {
  await expect(beslut.getByTestId('lopande')).toHaveText(ENSAM)
  await expect(beslut.getByTestId('att-satser')).toHaveCount(0)
}

async function sammantrade(page: Page, datum: string) {
  const lista: { id: number; datum: string }[] = await (await page.request.get(`${api}/api/sammantraden?organ=KF`)).json()
  const s = lista.find((x) => x.datum === datum)!
  await page.goto(`/politik/sammantraden/${s.id}`)
  await expect(page.getByTestId('behandling').first()).toBeVisible()
}

for (const lage of ['light', 'dark'] as const) {
  for (const bredd of [1280, 390]) {
    const namn = `${lage === 'light' ? 'ljust' : 'mörkt'} läge, ${bredd} px`

    test(`beslut med flera att-satser som punktlista på tre ställen, ${namn}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: lage })
      await page.setViewportSize({ width: bredd, height: 900 })

      // Sammanträdets lista Behandlingar.
      await sammantrade(page, LISTA.datum)
      const rad = page.locator(`[data-testid="behandling"][data-paragraf="${LISTA.paragraf}"]`)
      await forvantaLista(rad.getByTestId('beslutstext'))
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
      await granska(page)

      // Paragrafsidans Beslut.
      await rad.getByRole('link').first().click()
      await expect(page).toHaveURL(new RegExp(`/paragraf/${LISTA.paragraf}$`))
      await forvantaLista(page.getByTestId('beslut'))
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
      await granska(page)

      // Ärendesidans Slutligt beslut.
      await page.getByTestId('arende').getByTestId('arendelank').click()
      await expect(page).toHaveURL(/\/politik\/arenden\/\d+$/)
      await forvantaLista(page.getByTestId('slutligt-beslut').getByTestId('beslutstext'))
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
      await granska(page)
    })
  }
}

test('beslut med en att-sats som löptext på tre ställen', async ({ page }) => {
  await sammantrade(page, LOPTEXT.datum)
  const rad = page.locator(`[data-testid="behandling"][data-paragraf="${LOPTEXT.paragraf}"]`)
  await forvantaLoptext(rad.getByTestId('beslutstext'))
  await granska(page)

  await rad.getByRole('link').first().click()
  await expect(page).toHaveURL(new RegExp(`/paragraf/${LOPTEXT.paragraf}$`))
  await forvantaLoptext(page.getByTestId('beslut'))
  await granska(page)

  await page.getByTestId('arende').getByTestId('arendelank').click()
  await expect(page).toHaveURL(/\/politik\/arenden\/\d+$/)
  await forvantaLoptext(page.getByTestId('slutligt-beslut').getByTestId('beslutstext'))
  await granska(page)
})
