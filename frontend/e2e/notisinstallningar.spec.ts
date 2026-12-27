import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { expect, test, type Locator, type Page, type Route } from '@playwright/test'

// Söm 2 (#308): notisinställningar. Läsaren stänger av Kallelser på Mitt konto och ser att notisikonens antal ändras,
// och vyn /nytt visar kallelserna under raden "Dolt enligt dina inställningar". Inställningarna sparas i backend på
// riktigt. Det nya är däremot fast: e2e-databasen delas av alla tester och har inga kallelser som är nya för ett
// testkonto. Svaret från /api/nytt byggs därför här, med kallelserna bland de dolda när de är avstängda i backend.
// Att backend räknar och delar upp grupperna så visar backend/tests/test_notisinstallningar.py. Testläsarens
// inställningar nollställs före och efter varje test.

const SEDAN = '2026-11-18T08:00:00+00:00'

function post(text: string, organ: string, datum: string, till: string | null, url: string | null) {
  const namn: Record<string, string> = { KF: 'Kommunfullmäktige', KS: 'Kommunstyrelsen' }
  return { text, tid: SEDAN, organ: { id: organ, namn: namn[organ] }, datum, till, url }
}

const PROTOKOLL = {
  typ: 'protokoll',
  antal: 2,
  poster: [
    post('Protokoll', 'KF', '2026-11-16', '/politik/sammantraden/1', null),
    post('Protokoll', 'KS', '2026-11-10', '/politik/sammantraden/2', null),
  ],
}
const KALLELSER = {
  typ: 'kallelser',
  antal: 3,
  poster: [
    post('Kallelse', 'KF', '2026-12-14', null, 'https://www.harnosand.se/kf-kallelse.pdf'),
    post('Kallelse', 'KS', '2026-12-08', null, 'https://www.harnosand.se/ks-kallelse.pdf'),
    post('Kungörelse', 'KF', '2026-12-14', null, 'https://www.harnosand.se/kf-kungorelse.pdf'),
  ],
}

/** /api/nytt med kallelserna bland grupperna, eller bland de dolda när de är avstängda i backend. */
async function fastNytt(page: Page) {
  await page.route('**/api/nytt?*', nytt)
  await page.route('**/api/nytt', nytt)
  async function nytt(route: Route) {
    const val = await (await page.request.get('/api/konto/val')).json()
    const dolda = val.avstangda.includes('kallelser')
    await route.fulfill({
      json: {
        sedan: SEDAN,
        grupper: dolda ? [PROTOKOLL] : [PROTOKOLL, KALLELSER],
        dolda: dolda ? [KALLELSER] : [],
        organ: null,
      },
    })
  }
}

async function nollstall(page: Page) {
  await page.request.post('/api/auth/logga-ut')
  expect((await page.request.post('/api/auth/test/lasare')).ok()).toBeTruthy()
  expect((await page.request.put('/api/konto/notiser', { data: { avstangda: [] } })).ok()).toBeTruthy()
}

test.beforeEach(async ({ page }) => {
  await nollstall(page)
})

test.afterEach(async ({ page }) => {
  await nollstall(page)
})

async function granska(page: Page, del: Locator) {
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include('#innehall').analyze()
    expect(violations, `${lage}: ${violations.map((v) => v.id).join(', ')}`).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })
  // Klickytorna är minst 24 px höga och breda (WCAG 2.5.8). För kryssrutorna är etiketten runt dem klickytan.
  for (const yta of [...(await del.getByRole('button').all()), ...(await del.locator('label:has(input)').all())]) {
    const ruta = (await yta.boundingBox())!
    expect(ruta.height).toBeGreaterThanOrEqual(24)
    expect(ruta.width).toBeGreaterThanOrEqual(24)
  }
}

test('läsaren stänger av Kallelser och ser att klockans antal ändras', async ({ page }) => {
  await fastNytt(page)
  await page.goto('/konto')
  const ikon = page.getByTestId('notisknapp')
  await expect(page.getByTestId('notisantal')).toHaveText('5')
  await expect(ikon).toHaveAttribute('aria-label', 'Nytt sedan senast: 5 nya')

  // Allt är påslaget som standard. En läsare ser inte redaktionens grupper.
  const notiser = page.getByTestId('notisinstallningar')
  await expect(notiser.getByRole('heading', { name: 'Notisikonen', level: 2 })).toBeVisible()
  expect(await notiser.locator('label').allInnerTexts()).toEqual([
    'Protokoll och beslut i nämnderna du följer',
    'Voteringar',
    'Kallelser',
    'Bevakade ärenden',
    'Nyheter från kommunen',
    'Redaktionens publicerade uppgifter',
  ])
  for (const ruta of await notiser.getByRole('checkbox').all()) await expect(ruta).toBeChecked()
  await granska(page, notiser)

  await notiser.getByRole('checkbox', { name: 'Kallelser' }).uncheck()
  await notiser.getByRole('button', { name: 'Spara' }).click()
  await expect(notiser.getByTestId('notiser-sparade')).toHaveText(
    'Sparat. Det du har stängt av räknas inte i notisikonen.',
  )
  expect((await (await page.request.get('/api/konto/val')).json()).avstangda).toEqual(['kallelser'])

  // Klockan räknar inte kallelserna, och panelen visar dem inte.
  await expect(page.getByTestId('notisantal')).toHaveText('2')
  await expect(ikon).toHaveAttribute('aria-label', 'Nytt sedan senast: 2 nya')
  await ikon.click()
  const panel = page.getByTestId('notis-panel')
  await expect(panel.getByTestId('notis-grupp')).toHaveCount(1)
  await expect(panel.locator('[data-testid="notis-grupp"][data-typ="kallelser"]')).toHaveCount(0)
  await expect(panel).not.toContainText('Dolt')
  await page.keyboard.press('Escape')

  // Valet står kvar när sidan laddas om.
  await page.reload()
  await expect(notiser.getByRole('checkbox', { name: 'Kallelser' })).not.toBeChecked()
  await expect(page.getByTestId('notisantal')).toHaveText('2')

  // Påslaget igen räknas kallelserna.
  await notiser.getByRole('checkbox', { name: 'Kallelser' }).check()
  await notiser.getByRole('button', { name: 'Spara' }).click()
  await expect(notiser.getByTestId('notiser-sparade')).toHaveText('Sparat. Allt räknas som nytt.')
  await expect(page.getByTestId('notisantal')).toHaveText('5')
})

test('vyn Nytt sedan senast visar det avstängda under en hopfälld rad', async ({ page }) => {
  await fastNytt(page)
  expect((await page.request.put('/api/konto/notiser', { data: { avstangda: ['kallelser'] } })).ok()).toBeTruthy()
  await page.goto('/nytt')
  const vy = page.getByTestId('nytt-vy')
  await expect(vy.getByTestId('nytt-vy-grupp').first()).toBeVisible()
  await expect(vy.locator('[data-testid="nytt-vy-grupp"]:visible')).toHaveCount(1)

  const dolt = vy.getByTestId('nytt-vy-dolt')
  const rad = dolt.getByRole('button', { name: 'Dolt enligt dina inställningar (3)' })
  await expect(rad).toHaveAttribute('aria-expanded', 'false')
  await expect(dolt.locator('[data-typ="kallelser"]')).toBeHidden()
  await granska(page, vy)

  await rad.click()
  await expect(rad).toHaveAttribute('aria-expanded', 'true')
  const kallelser = dolt.locator('[data-testid="nytt-vy-grupp"][data-typ="kallelser"]')
  await expect(kallelser.getByRole('heading', { name: /Nya kallelser/, level: 3 })).toBeVisible()
  await expect(kallelser.getByRole('link')).toHaveCount(3)
  await expect(dolt.getByRole('link', { name: 'Mitt konto' })).toHaveAttribute('href', '/konto#notiser')
  await granska(page, vy)

  await rad.click()
  await expect(kallelser).toBeHidden()
})
