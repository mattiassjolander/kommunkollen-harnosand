import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Söm 2 (#239): Nytt sedan senast. Den inloggade ser en notisruta med det som är nytt sedan förra gången, och
// "Rensa alla" sätter en läsmarkering så att rutan försvinner. Kontot är ett eget testkonto, så att andra tester
// inte påverkar vad som är nytt.

const api = `http://127.0.0.1:${API_PORT}`
const KONTO = 'utgivare+lasare'
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test('den inloggade ser vad som är nytt och rensar rutan', async ({ page, request }) => {
  test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()

  // Utan inloggning finns ingen ruta.
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByTestId('nytt-sedan-senast')).toHaveCount(0)

  // Kontot loggar in och rensar, så att bara det som kommer efter är nytt.
  expect((await page.request.post(`/api/auth/test/${KONTO}`)).ok()).toBeTruthy()
  expect((await page.request.post('/api/nytt/rensning')).ok()).toBeTruthy()

  // En redaktör registrerar en rättelse, som väntar i redaktionen.
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-02-23',
  )
  const { behandlingar } = await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()
  const svar = await request.post(`${api}/api/rattelser`, {
    data: {
      sammantrade_id: sammantrade.id,
      objekt: 'behandling',
      paragraf: behandlingar[behandlingar.length - 1].paragraf,
      falt: 'rubrik',
      nytt: 'Rubrik för Nytt sedan senast',
      motivering: 'Prov.',
      felet_i: 'inlasningen',
    },
  })
  expect(svar.ok()).toBeTruthy()
  const rattelse = await svar.json()

  try {
    // Kontot loggar in igen och ser rutan överst i innehållet.
    expect((await page.request.post(`/api/auth/test/${KONTO}`)).ok()).toBeTruthy()
    await page.goto('/')
    const ruta = page.getByRole('region', { name: 'Nytt sedan senast' })
    await expect(ruta).toBeVisible()
    await expect(page.locator('main').getByTestId('nytt-sedan-senast')).toBeVisible()
    const forslag = ruta.locator('[data-testid="nytt-grupp"][data-typ="forslag"]')
    await expect(forslag.getByRole('heading', { name: /Nya förslag som väntar i redaktionen/ })).toBeVisible()
    await expect(forslag.getByTestId('nytt-antal')).toHaveText('1')
    await expect(forslag.getByRole('link', { name: 'Rättelse i §' + ` ${rattelse.paragraf}` })).toHaveAttribute(
      'href',
      '/redaktion/rattelser',
    )
    await expect(ruta).not.toContainText('@')

    // Rutan klarar axe, i ljust och mörkt läge.
    for (const lage of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme: lage })
      const { violations } = await new AxeBuilder({ page })
        .withTags(WCAG)
        .include('[data-testid="nytt-sedan-senast"]')
        .analyze()
      expect(violations.map((v) => v.id), `axe i ${lage} läge`).toEqual([])
    }

    // Rensa alla: rutan försvinner, en bekräftelse står kvar och fokus går till innehållet.
    await ruta.getByRole('button', { name: 'Rensa alla' }).click()
    await expect(page.getByTestId('nytt-sedan-senast')).toHaveCount(0)
    await expect(page.getByRole('status').filter({ hasText: 'Rensat' })).toBeVisible()
    await expect(page.locator('main')).toBeFocused()

    // Markeringen sparas i databasen: rutan kommer inte tillbaka när sidan laddas om.
    await page.reload()
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByTestId('nytt-sedan-senast')).toHaveCount(0)
    expect((await (await page.request.get('/api/nytt')).json()).grupper).toEqual([])
  } finally {
    expect((await request.delete(`${api}/api/rattelser/${rattelse.id}`)).ok()).toBeTruthy()
  }
})
