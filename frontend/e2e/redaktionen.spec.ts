import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// Redaktionen (#270): utgivaren lägger till, ändrar och tar bort konton. Ändringarna gäller direkt, syns i historiken
// utan e-postadress och går direkt till jävsdeklarationen på Om-sidan. Senast aktiv visas på Redaktionen och
// Inloggningar. axe kontrollerar de tre sidorna i ljust och mörkt läge.

const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
const TESTUTGIVARE = 'test-utgivare@kommunkollen.test'
// Databasen för e2e kan finnas kvar mellan körningar. Unika adresser och namn gör testerna oberoende av det.
const n = Date.now().toString(36)

async function loggaIn(page: Page, roll: string | null) {
  await page.request.post('/api/auth/logga-ut')
  if (roll) expect((await page.request.post(`/api/auth/test/${roll}`)).ok()).toBeTruthy()
}

interface Konto {
  id: number
  epost: string
  namn: string | null
}

async function konton(page: Page): Promise<Konto[]> {
  return (await (await page.request.get('/api/redaktion/konton')).json()).konton
}

/** Tar bort konton som testerna har lagt till, med en annan utgivare än testutgivaren. */
async function stada(page: Page, ...epost: string[]) {
  await loggaIn(page, 'redaktor+utgivare')
  for (const k of await konton(page)) {
    if (epost.includes(k.epost)) await page.request.delete(`/api/redaktion/konton/${k.id}`)
  }
}

async function nyttKonto(page: Page, data: Record<string, unknown>) {
  const svar = await page.request.post('/api/redaktion/konton', { data })
  expect(svar.ok(), await svar.text()).toBeTruthy()
}

test('utgivaren lägger till, ändrar och tar bort ett konto, och Om-sidan följer med', async ({ page }) => {
  const epost = `rut-${n}@example.test`
  const namn = `Rut Redaktör ${n}`
  await loggaIn(page, 'utgivare')
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await nav.getByRole('link', { name: 'Redaktion' }).click()
  await expect(nav.getByText('Konfiguration')).toBeVisible()
  await nav.getByRole('link', { name: 'Redaktionen' }).click()
  await expect(page).toHaveURL(/\/redaktion\/redaktionen$/)
  await expect(page.getByRole('heading', { name: 'Redaktionen', level: 1 })).toBeVisible()

  // Lägg till en redaktör. Partimedlemskapet väljs ur listan, och Inga är ett giltigt svar.
  await page.getByTestId('lagg-till-konto').click()
  const form = page.getByTestId('kontoformular')
  await form.getByTestId('falt-namn').fill(namn)
  await form.getByTestId('falt-epost').fill(epost)
  await expect(form.getByTestId('falt-parti')).toHaveCount(0) // en läsare har inga jävsuppgifter
  await form.getByTestId('roll-redaktor').check()
  await expect(form.getByTestId('falt-parti').locator('option')).toContainText(['Centerpartiet', 'Inget parti'])
  await form.getByTestId('falt-parti').selectOption('Inget parti')
  await form.getByTestId('falt-uppdrag').fill('Inga')
  await form.getByTestId('falt-anstallning').fill('Inga')
  await form.getByTestId('spara-konto').click()
  await expect(form).toHaveCount(0)

  const rad = page.getByTestId('konto').filter({ hasText: namn })
  await expect(rad.getByTestId('roll')).toHaveText('Redaktör')
  await expect(rad).toContainText(epost)
  await expect(rad.getByTestId('senast-aktiv')).toHaveText('–')
  const historik = page.getByTestId('historikpost')
  await expect(historik.first()).toContainText(`Tillagd: ${namn}, av Test (utgivare)`)
  await expect(page.getByTestId('historik')).not.toContainText('@')

  // Samma e-postadress en gång till går inte, och felet visas i formuläret.
  await page.getByTestId('lagg-till-konto').click()
  await form.getByTestId('falt-namn').fill('Någon annan')
  await form.getByTestId('falt-epost').fill(epost.toUpperCase())
  await form.getByTestId('spara-konto').click()
  await expect(page.getByTestId('formfel')).toHaveText('Det finns redan ett konto med den e-postadressen')
  await form.getByRole('button', { name: 'Avbryt' }).click()

  // Ändra: ett politiskt uppdrag och markeringen Ansvarig utgivare. (Rollen utgivare ges inte här: den sista
  // utgivaren kan inte tas bort, och i en tom databas skulle Rut bli den.)
  await rad.getByTestId('andra-konto').click()
  await form.getByTestId('falt-uppdrag').fill('Ersättare i kommunfullmäktige')
  await form.getByTestId('falt-ansvarig').check()
  await form.getByTestId('spara-konto').click()
  await expect(rad.getByTestId('roll')).toHaveText('Ansvarig utgivare')
  await expect(historik.first()).toContainText('Politiska uppdrag: Inga → Ersättare i kommunfullmäktige')
  await expect(historik.first()).toContainText('Ansvarig utgivare: nej → ja')

  // Om-sidan visar personen direkt, utan e-postadress. Skrivningen om förtroendevalda politiker visas inte när
  // någon saknar parti.
  await page.goto('/om')
  const medlem = page.getByTestId('redaktionsmedlem').filter({ hasText: namn })
  await expect(medlem.getByTestId('roll')).toHaveText('Ansvarig utgivare')
  await expect(medlem).toContainText('Inget parti')
  await expect(page.getByTestId('redaktionsmedlem').first()).toContainText(namn) // ansvarig utgivare står först
  await expect(page.getByTestId('redovisad-partitillhorighet')).not.toContainText('förtroendevalda politiker')
  await expect(page.locator('main')).not.toContainText('@example.test')

  // Ta bort, med en bekräftelse i raden.
  await page.goto('/redaktion/redaktionen')
  await rad.getByTestId('ta-bort-konto').click()
  await rad.getByTestId('bekrafta-ta-bort').click()
  await expect(rad).toHaveCount(0)
  await expect(historik.first()).toContainText(`Borttagen: ${namn}`)
  await page.goto('/om')
  await expect(page.getByRole('heading', { name: 'Jävsdeklaration' })).toBeVisible()
  await expect(page.getByTestId('redaktionsmedlem').filter({ hasText: namn })).toHaveCount(0)
})

test('utgivaren kan inte ändra sina egna roller eller ta bort sig själv, och ser när kontot var aktivt', async ({
  page,
}) => {
  await loggaIn(page, 'utgivare')
  await nyttKonto(page, {
    epost: TESTUTGIVARE,
    namn: `Test Utgivare ${n}`,
    // Som redaktör i tabellen, så att raden kan tas bort efteråt även om den annars vore den sista utgivaren.
    // Testkonton behåller rollerna från testinloggningen.
    roller: ['redaktor'],
    partimedlemskap: 'Inget parti',
    politiska_uppdrag: 'Inga',
    anstallning_i_kommunen: 'Inga',
  })
  try {
    await page.goto('/redaktion/redaktionen')
    const egen = page.locator(`[data-testid="konto"][data-epost="${TESTUTGIVARE}"]`)
    await expect(egen).toContainText('Du')
    await expect(egen.getByTestId('ta-bort-konto')).toHaveCount(0)
    // Kontot har loggat in och anropat API:t, så Senaste inloggning och Senast aktiv har en tid.
    await expect(egen.getByTestId('senaste-inloggning')).toHaveText(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)
    await expect(egen.getByTestId('senast-aktiv')).toHaveText(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)

    await egen.getByTestId('andra-konto').click()
    const form = page.getByTestId('kontoformular')
    await expect(form.getByTestId('roll-redaktor')).toBeDisabled()
    await expect(form.getByTestId('roll-utgivare')).toBeDisabled()
    await expect(form.getByTestId('falt-epost')).toBeDisabled()
    await expect(page.getByTestId('egna-roller')).toBeVisible()

    // API:t nekar också.
    const id = (await konton(page)).find((k) => k.epost === TESTUTGIVARE)!.id
    expect((await page.request.delete(`/api/redaktion/konton/${id}`)).status()).toBe(409)

    // Inloggningar visar Senast aktiv per konto.
    await page.goto('/redaktion/inloggningar')
    await expect(
      page
        .getByTestId('konto')
        .filter({
          has: page.getByRole('rowheader', {
            name: 'Test (utgivare)',
            exact: true,
          }),
        })
        .first()
        .getByTestId('senast-aktiv'),
    ).toHaveText(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)
  } finally {
    await stada(page, TESTUTGIVARE)
  }
})

test('Redaktionen är dold för alla utom utgivare, i navigeringen, på sidan och i API:t', async ({ page }) => {
  for (const roll of [null, 'lasare', 'redaktor']) {
    await loggaIn(page, roll)
    await page.goto('/redaktion/redaktionen')
    await expect(page.getByTestId('ej-behorig')).toBeVisible()
    await expect(
      page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Redaktionen' }),
    ).toHaveCount(0)
    expect((await page.request.get('/api/redaktion/konton')).status()).toBe(roll ? 403 : 401)
  }
})

for (const lage of ['light', 'dark'] as const) {
  test(`axe: Redaktionen, Om-sidan och Inloggningar i ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, async ({
    page,
  }) => {
    const epost = `axe-${lage}-${n}@example.test`
    await page.emulateMedia({ colorScheme: lage })
    await page.clock.setFixedTime(new Date('2026-11-20T12:00:00+01:00'))
    await loggaIn(page, 'utgivare')
    await nyttKonto(page, {
      epost,
      namn: `Axel Axe ${lage} ${n}`,
      roller: ['redaktor'],
      partimedlemskap: 'Liberalerna',
      politiska_uppdrag: 'Ersättare i kommunfullmäktige',
      anstallning_i_kommunen: 'Inga',
    })
    try {
      for (const [adress, klar] of [
        ['/redaktion/redaktionen', 'konto'],
        ['/om', 'redaktionsmedlem'],
        ['/redaktion/inloggningar', 'konto'],
      ]) {
        await page.goto(adress)
        await expect(page.getByTestId(klar).first()).toBeVisible()
        if (adress === '/redaktion/redaktionen') await page.getByTestId('lagg-till-konto').click()
        await page.waitForLoadState('networkidle')
        const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
        const fel = violations.map((v) => ({
          regel: v.id,
          hjalp: v.help,
          element: v.nodes.map((x) => x.target.join(' ')),
        }))
        expect(fel, adress).toEqual([])
      }
    } finally {
      await stada(page, epost)
    }
  })
}
