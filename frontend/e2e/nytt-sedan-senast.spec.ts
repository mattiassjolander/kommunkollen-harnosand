import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Söm 2 (#239, #258): Nytt sedan senast. Den inloggade ser en notisikon i sidhuvudet med antalet nya saker. Ikonen
// fäller ut en panel med grupperna och de senaste posterna, och vyn /nytt visar allt. "Rensa alla" sätter en
// läsmarkering så att siffran försvinner. Kontot är ett eget testkonto, så att andra tester inte påverkar vad som
// är nytt.

const api = `http://127.0.0.1:${API_PORT}`
const KONTO = 'utgivare+lasare'
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
const ANTAL = 11 // fler än de 10 som vyn visar per grupp

async function axe(page: Page, del: string) {
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include(del).analyze()
    expect(violations.map((v) => v.id), `axe på ${del} i ${lage} läge`).toEqual([])
  }
}

test('den inloggade ser det nya via notisikonen och rensar', async ({ page, request }) => {
  test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()

  // Utan inloggning finns ingen notisikon.
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByTestId('notisknapp')).toHaveCount(0)

  // Kontot loggar in och rensar, så att bara det som kommer efter är nytt.
  expect((await page.request.post(`/api/auth/test/${KONTO}`)).ok()).toBeTruthy()
  expect((await page.request.post('/api/nytt/rensning')).ok()).toBeTruthy()

  // En redaktör registrerar rättelser, som väntar i redaktionen.
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-02-23',
  )
  const { behandlingar } = await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()
  const rattelser: { id: number; paragraf: string }[] = []
  try {
    for (let i = 0; i < ANTAL; i++) {
      const svar = await request.post(`${api}/api/rattelser`, {
        data: {
          sammantrade_id: sammantrade.id,
          objekt: 'behandling',
          paragraf: behandlingar[i % behandlingar.length].paragraf,
          falt: 'rubrik',
          nytt: `Rubrik för Nytt sedan senast ${i}`,
          motivering: 'Prov.',
          felet_i: 'inlasningen',
        },
      })
      expect(svar.ok()).toBeTruthy()
      rattelser.push(await svar.json())
    }

    // Kontot loggar in igen. Ikonen visar antalet och berättar det för skärmläsare.
    expect((await page.request.post(`/api/auth/test/${KONTO}`)).ok()).toBeTruthy()
    await page.goto('/')
    const ikon = page.getByTestId('notisknapp')
    await expect(ikon).toHaveAttribute('aria-label', `Nytt sedan senast: ${ANTAL} nya`)
    await expect(page.getByTestId('notisantal')).toHaveText(String(ANTAL))
    // Inget nytt ligger i innehållet.
    await expect(page.locator('main')).not.toContainText('Nytt sedan senast')

    // Panelen: gruppen med antal och de tre senaste posterna, som länkar direkt.
    await ikon.click()
    await expect(ikon).toHaveAttribute('aria-expanded', 'true')
    const panel = page.getByTestId('notis-panel')
    await expect(page.getByRole('region', { name: 'Nytt sedan senast' })).toBeVisible()
    await expect(panel).toBeVisible()
    const forslag = panel.locator('[data-testid="notis-grupp"][data-typ="forslag"]')
    await expect(forslag.getByRole('heading', { name: /Nya förslag som väntar i redaktionen/ })).toBeVisible()
    await expect(forslag.getByTestId('notis-gruppantal')).toHaveText(String(ANTAL))
    await expect(forslag.getByRole('link')).toHaveCount(3)
    await expect(forslag.getByRole('link').first()).toHaveAttribute('href', '/redaktion/rattelser')
    await expect(panel).not.toContainText('@')
    await axe(page, '#notis-panel')
    await page.emulateMedia({ colorScheme: 'light' })

    // Bara en panel i sidhuvudet är öppen åt gången.
    await page.getByTestId('statusknapp').click()
    await expect(panel).toBeHidden()
    await expect(page.getByTestId('statusindikator-panel')).toBeVisible()
    await page.getByTestId('statusknapp').click()

    // Esc stänger panelen och fokus går tillbaka till ikonen.
    await ikon.click()
    await expect(panel).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(panel).toBeHidden()
    await expect(ikon).toBeFocused()

    // Visa allt nytt: vyn visar 10 per grupp och fäller ut resten.
    await ikon.click()
    await panel.getByRole('link', { name: 'Visa allt nytt' }).click()
    await expect(page).toHaveURL(/\/nytt$/)
    await expect(panel).toBeHidden()
    await expect(page.getByRole('heading', { level: 1, name: 'Nytt sedan senast' })).toBeVisible()
    const grupp = page.locator('[data-testid="nytt-vy-grupp"][data-typ="forslag"]')
    await expect(grupp.getByRole('listitem')).toHaveCount(10)
    const visaAlla = grupp.getByRole('button', { name: `Visa alla ${ANTAL}` })
    await expect(visaAlla).toHaveAttribute('aria-expanded', 'false')
    await visaAlla.click()
    await expect(grupp.getByRole('listitem')).toHaveCount(ANTAL)
    await axe(page, '[data-testid="nytt-vy"]')
    await page.emulateMedia({ colorScheme: 'light' })

    // Rensa alla: grupperna och siffran försvinner, och fokus går till ikonen.
    await page.getByTestId('nytt-vy-rensa').click()
    await expect(page.getByRole('status').filter({ hasText: 'Rensat' })).toBeVisible()
    await expect(page.getByTestId('nytt-vy-grupp')).toHaveCount(0)
    await expect(page.getByTestId('notisantal')).toHaveCount(0)
    await expect(ikon).toHaveAttribute('aria-label', 'Nytt sedan senast: inget nytt')
    await expect(ikon).toBeFocused()

    // Markeringen sparas i databasen: siffran kommer inte tillbaka när sidan laddas om, och panelen säger det.
    await page.reload()
    await expect(page.getByRole('heading', { level: 1, name: 'Nytt sedan senast' })).toBeVisible()
    await expect(page.getByTestId('nytt-vy-inget')).toContainText('Inget nytt sedan')
    await expect(page.getByTestId('notisantal')).toHaveCount(0)
    await ikon.click()
    await expect(page.getByTestId('notis-inget')).toContainText('Inget nytt sedan')
    expect((await (await page.request.get('/api/nytt')).json()).grupper).toEqual([])
  } finally {
    for (const r of rattelser) expect((await request.delete(`${api}/api/rattelser/${r.id}`)).ok()).toBeTruthy()
  }
})
