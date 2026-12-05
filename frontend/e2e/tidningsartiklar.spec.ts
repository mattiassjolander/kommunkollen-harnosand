import AxeBuilder from '@axe-core/playwright'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Tidningsartiklar i sammanträdeslistan och per behandling (#273). Artiklarna läggs på kommunfullmäktige 2026-02-23
// (inspelat): en artikel på hela sammanträdet och den första paragrafen, och en på bara den paragrafen. Databasen finns
// kvar mellan körningar, så adresserna är unika för körningen och antalen jämförs med API:t.

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar kommunfullmäktiges protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

async function granska(page: Page) {
  await page.waitForLoadState('networkidle')
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

// Redaktören skriver länken, och en utgivare granskar och publicerar den.
async function publicera(request: APIRequestContext, lank: Record<string, unknown>) {
  expect((await request.post('/api/auth/test/redaktor')).ok()).toBeTruthy()
  const svar = await request.post('/api/artikellankar', { data: lank })
  expect(svar.status(), await svar.text()).toBe(201)
  const { id } = await svar.json()
  expect((await request.post('/api/auth/test/utgivare')).ok()).toBeTruthy()
  expect((await request.post(`/api/artikellankar/${id}/granskning`)).ok()).toBeTruthy()
  expect((await request.post(`/api/artikellankar/${id}/publicering`)).ok()).toBeTruthy()
}

const text = (n: number) => (n === 1 ? '1 tidningsartikel' : `${n} tidningsartiklar`)

test('chippet i listan och per behandling, alla artiklar på sammanträdet och filtret', async ({ page, request }) => {
  test.setTimeout(120_000)
  const kf = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-02-23',
  )
  const paragraf: number = kf.paragrafer[0]
  const fore = await (await request.get(`${api}/api/sammantraden/${kf.id}`)).json()
  const rubrik: string = fore.behandlingar.find((b: { paragraf: number }) => b.paragraf === paragraf).rubrik

  const kod = Date.now().toString(36)
  const bas = { sammantrade_id: kf.id, kalla: 'Tidningen Ångermanland', datum: '2026-02-24' }
  const budget = { ...bas, url: `https://example.se/budget-${kod}`, titel: `Fullmäktige i februari ${kod}` }
  // Samma artikel på hela sammanträdet och paragrafen räknas en gång.
  await publicera(page.request, { ...budget, paragraf: null })
  await publicera(page.request, { ...budget, paragraf })
  await publicera(page.request, { ...bas, paragraf, url: `https://example.se/paragraf-${kod}`, titel: `Paragrafen ${kod}` })
  await page.request.post('/api/auth/logga-ut')

  const s = await (await request.get(`${api}/api/sammantraden/${kf.id}`)).json()
  const perParagraf = (x: typeof s) => x.behandlingar.find((b: { paragraf: number }) => b.paragraf === paragraf).tidningsartiklar
  expect(s.tidningsartiklar).toBe(fore.tidningsartiklar + 2)
  expect(perParagraf(s)).toBe(perParagraf(fore) + 2)
  expect(s.artikellankar).toHaveLength(s.tidningsartiklar)

  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })

    // Chippet i kolumnen Sammanställning: kantlinje i accentfärg, ingen fyllnad, tidningsikon och antalet.
    await page.goto('/politik?organ=KF')
    const rad = page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]')
    const chip = rad.getByTestId('sammanstallning').getByTestId('tidningsartikelchip')
    await expect(chip).toHaveText(text(s.tidningsartiklar))
    await expect(chip.locator('svg')).toHaveAttribute('aria-hidden', 'true')
    const stil = await chip.evaluate((e) => {
      const p = document.createElement('p')
      p.style.color = 'var(--accent)'
      document.body.append(p)
      const accent = getComputedStyle(p).color
      p.remove()
      const c = getComputedStyle(e)
      return { accent, kant: c.borderTopColor, bakgrund: c.backgroundColor, farg: c.color }
    })
    expect(stil.kant, lage).toBe(stil.accent)
    expect(stil.farg, lage).toBe(stil.accent)
    expect(stil.bakgrund, lage).toBe('rgba(0, 0, 0, 0)')
    // Chippet är inte en märkning.
    await expect(rad.locator('[data-testid="chip"]', { hasText: 'tidningsartik' })).toHaveCount(0)
    await granska(page)

    // Klicket leder till avsnittet Tidningsartiklar på sammanträdet, som visar alla artiklar.
    await chip.click()
    await expect(page).toHaveURL(new RegExp(`/politik/sammantraden/${kf.id}#tidningsartiklar$`))
    const avsnitt = page.locator('#tidningsartiklar')
    await expect(avsnitt.getByRole('heading', { name: 'Tidningsartiklar' })).toBeVisible()
    await expect(avsnitt).toBeInViewport()
    await expect(avsnitt.getByTestId('artikellank')).toHaveCount(s.tidningsartiklar)
    const pa = avsnitt.getByTestId('artikellank').filter({ hasText: `Paragrafen ${kod}` })
    const om = pa.getByRole('link', { name: `§ ${paragraf} ${rubrik}` })
    await expect(pa.getByTestId('artikelns-behandlingar')).toHaveText(`Om § ${paragraf} ${rubrik}`)
    await expect(om).toHaveAttribute('href', `/politik/sammantraden/${kf.id}/paragraf/${paragraf}`)
    // Artikeln på både sammanträdet och paragrafen står en gång.
    await expect(avsnitt.getByTestId('artikellank').filter({ hasText: budget.titel })).toHaveCount(1)

    // Varje behandling har sitt eget chip, som leder till behandlingens sida.
    const behandling = page.locator(`[data-testid="behandling"][data-paragraf="${paragraf}"]`)
    const bchip = behandling.getByTestId('tidningsartikelchip')
    await expect(bchip).toHaveText(text(perParagraf(s)))
    await expect(bchip).toHaveAttribute('href', `/politik/sammantraden/${kf.id}/paragraf/${paragraf}#tidningsartiklar`)
    await granska(page)
  }

  // Filtret Har tidningsartiklar på sammanträdet: bara behandlingarna med artiklar, och valet står i URL:en.
  const medArtiklar = s.behandlingar.filter((b: { tidningsartiklar: number }) => b.tidningsartiklar > 0).length
  const filter = page.getByTestId('markningsfilter')
  await expect(filter.locator('optgroup[label="Tillagt av redaktionen"] option')).toHaveText(
    `Har tidningsartiklar (${medArtiklar})`,
  )
  await filter.selectOption('tidningsartiklar')
  await expect(page).toHaveURL(/markning=tidningsartiklar/)
  await expect(page.getByTestId('behandling')).toHaveCount(medArtiklar)
  await expect(page.getByTestId('behandling').getByTestId('tidningsartikelchip')).toHaveCount(medArtiklar)
  await expect(page.getByTestId('antal-visade')).toContainText(`${medArtiklar} av ${s.behandlingar.length} behandlingar`)
  await granska(page)

  // Chippet vid behandlingen leder till behandlingens artiklar.
  await page.locator(`[data-testid="behandling"][data-paragraf="${paragraf}"]`).getByTestId('tidningsartikelchip').click()
  await expect(page).toHaveURL(new RegExp(`/paragraf/${paragraf}#tidningsartiklar$`))
  await expect(page.locator('#tidningsartiklar').getByRole('link', { name: `Paragrafen ${kod}` })).toBeVisible()

  // Filtret på /politik: bara sammanträden med artiklar.
  const lista = await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()
  const antal = lista.filter((x: { tidningsartiklar: number }) => x.tidningsartiklar > 0).length
  await page.goto('/politik?organ=KF')
  await page.getByTestId('markningsfilter').selectOption('tidningsartiklar')
  await expect(page).toHaveURL(/markning=tidningsartiklar/)
  await expect(page.getByTestId('sammantrade')).toHaveCount(antal)
  await expect(page.getByTestId('sammantrade').getByTestId('tidningsartikelchip')).toHaveCount(antal)
  await expect(page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]')).toHaveCount(1)
  await granska(page)
  // Valet finns kvar när sidan laddas om från adressen.
  await page.reload()
  await expect(page.getByTestId('markningsfilter')).toHaveValue('tidningsartiklar')
  await expect(page.getByTestId('sammantrade')).toHaveCount(antal)
})
