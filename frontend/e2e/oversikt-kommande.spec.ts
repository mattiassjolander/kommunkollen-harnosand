import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import type { Kalender, Kalenderhandelse } from '../src/api'
import { WCAG } from './wcag'

// Översiktens länkar till ärenden och handlingar (#331). Backend räknar storleken och vad som är läst
// (tests/test_kallelsesida.py). Här byts de fem närmaste sammanträdena ut, så att rutan visar alla fall.
const api = `http://127.0.0.1:${API_PORT}`
const FIL = 'https://harnosand.se/download'

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-sammantradesplaner`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/auth/logga-ut`)).ok()).toBeTruthy()
})

type Andring = Partial<Kalenderhandelse>
const KF = { id: 'KF', namn: 'Kommunfullmäktige', flode: 'kommunfullmaktige' }
const KS = { id: 'KS', namn: 'Kommunstyrelsen', flode: 'kommunstyrelsen' }
const SAM = { id: 'SAM', namn: 'Samhällsnämnden', flode: 'samhallsnamnden' }
const SKOL = { id: 'SKOL', namn: 'Skolnämnden', flode: 'skolnamnden' }
const SOC = { id: 'SOC', namn: 'Socialnämnden', flode: 'socialnamnden' }

const handling = (namn: string, storlek: number | null) => ({ titel: namn, url: `${FIL}/${namn}.pdf`, storlek })
const kungorelse: Kalenderhandelse['kallelse'] = { ...handling('kungorelse', 172_100), typ: 'kungorelse' }

/** Byter ut de närmaste sammanträdena i kalenderns svar. Raderna får id 9001, 9002 … */
async function visa(page: Page, andringar: Andring[]): Promise<Locator> {
  await page.route(/\/api\/kalender(\?|$)/, async (route) => {
    const svar = await route.fetch()
    const k: Kalender = await svar.json()
    const mall = k.handelser.find((h) => h.status === 'planerat' && h.datum > k.idag)!
    k.handelser = andringar.map((a, i) => ({
      ...mall, id: 9001 + i, datum: '2026-12-14', starttid: '13:15', sluttid: '17:15', status: 'planerat',
      protokoll: false, kallelse: null, handlingar: [], kallelsens_punkter: false, handlingar_lasta: false, ...a,
    }))
    await route.fulfill({ response: svar, json: k })
  })
  await page.goto('/')
  const rader = page.getByTestId('oversikt-sammantrade')
  await expect(rader).toHaveCount(andringar.length)
  return rader
}

const FALL: Andring[] = [
  // Fullmäktige: handlingarna går före kungörelsen.
  {
    organ: KF, kallelse: kungorelse, handlingar: [handling('kf', 53_300_000)], kallelsens_punkter: true,
    handlingar_lasta: true,
  },
  // En nämnds kallelse är handlingarna.
  {
    organ: SKOL, datum: '2026-12-17', kallelse: { ...handling('skol', 12_300_000), typ: 'kallelse' },
    kallelsens_punkter: true, handlingar_lasta: true,
  },
  // Föredragningslistan är inte läst: sammanträdets sida finns inte än. Storleken är inte känd.
  { organ: SAM, datum: '2026-12-17', kallelse: { ...handling('sam', null), typ: 'kallelse' } },
  // Inget har kommit.
  { organ: SOC, datum: '2026-12-17' },
  // Inställt, fast dokumenten finns.
  {
    organ: KS, datum: '2026-12-18', status: 'installt', handlingar: [handling('ks', 9_000_000)],
    kallelsens_punkter: true, handlingar_lasta: true,
  },
]

test('handlingar ger sammanträdets sida först och sedan hela dokumentet (#331)', async ({ page }) => {
  const rader = await visa(page, FALL)
  const lankar = rader.nth(0).getByTestId('oversikt-handlingar').getByRole('link')
  await expect(lankar).toHaveText(['Ärenden och handlingar', 'Hela dokumentet (PDF, 53 MB)'])
  await expect(lankar.nth(0)).toHaveAttribute('href', '/politik/sammantraden/9001')
  await expect(lankar.nth(1)).toHaveAttribute('href', `${FIL}/kf.pdf`)
  await expect(lankar.nth(0)).toHaveAccessibleName('Ärenden och handlingar, Kommunfullmäktige 14 december 2026')
  await expect(lankar.nth(1)).toHaveAccessibleName('Hela dokumentet (PDF, 53 MB), Kommunfullmäktige 14 december 2026')
  // Länken till dokumentet är sekundär.
  await expect(lankar.nth(1)).toHaveCSS('font-size', '13px')
  // Datumet länkar till kalendern som förut.
  await expect(rader.nth(0).getByRole('link', { name: 'Måndag 14 december 2026', exact: true })).toHaveAttribute(
    'href',
    '/politik/kalender?vy=lista&sammantrade=9001',
  )
})

test('en nämnds kallelse, en oläst lista, inget dokument och ett inställt sammanträde (#331)', async ({ page }) => {
  const rader = await visa(page, FALL)
  const skol = rader.nth(1).getByTestId('oversikt-handlingar').getByRole('link')
  await expect(skol).toHaveText(['Ärenden och handlingar', 'Hela dokumentet (PDF, 12 MB)'])
  await expect(skol.nth(0)).toHaveAttribute('href', '/politik/sammantraden/9002')
  await expect(skol.nth(1)).toHaveAttribute('href', `${FIL}/skol.pdf`)

  const sam = rader.nth(2).getByTestId('oversikt-handlingar').getByRole('link')
  await expect(sam).toHaveText(['Hela dokumentet (PDF)'])
  await expect(sam).toHaveAttribute('href', `${FIL}/sam.pdf`)

  for (const i of [3, 4]) {
    await expect(rader.nth(i).getByTestId('oversikt-handlingar')).toHaveCount(0)
    await expect(rader.nth(i).getByRole('link')).toHaveCount(1) // datumet
  }
  await expect(rader.nth(3)).toHaveText(/^\s*Socialnämnden\s*Torsdag 17 december 2026\s*kl\. 13\.15–.*17\.15\s*$/)
  await expect(rader.nth(4)).toContainText('Inställt')
})

test('en kungörelse är inte handlingar (#331)', async ({ page }) => {
  const rader = await visa(page, [
    { organ: KF, kallelse: kungorelse, kallelsens_punkter: true },
    // En kungörelse vars lista inte är läst ger ingenting.
    { organ: KF, datum: '2026-12-15', kallelse: kungorelse },
    // Handlingarna har kommit, men sidan har bara kungörelsens ärenden.
    { organ: KF, datum: '2026-12-16', kallelse: kungorelse, handlingar: [handling('olast', 700_000_000)], kallelsens_punkter: true },
  ])
  const forsta = rader.nth(0).getByTestId('oversikt-handlingar').getByRole('link')
  await expect(forsta).toHaveText(['Ärendena'])
  await expect(forsta).toHaveAttribute('href', '/politik/sammantraden/9001')
  await expect(forsta).toHaveAccessibleName('Ärendena, Kommunfullmäktige 14 december 2026')
  await expect(rader.nth(1).getByTestId('oversikt-handlingar')).toHaveCount(0)
  await expect(rader.nth(2).getByTestId('oversikt-handlingar').getByRole('link')).toHaveText([
    'Ärendena',
    'Hela dokumentet (PDF, 700 MB)',
  ])
})

test('två sammanträden samma dag och flera handlingar har egna länkar med olika namn (#331)', async ({ page }) => {
  const last = { kallelsens_punkter: true, handlingar_lasta: true }
  const rader = await visa(page, [
    { organ: KF, starttid: '11:10', handlingar: [handling('elva', 2_000_000)], ...last },
    { organ: KF, starttid: '13:15', handlingar: [handling('del 1', 5_000_000), handling('del 2', 5_000_000)], ...last },
  ])
  await expect(rader.nth(0).getByTestId('oversikt-dokument')).toHaveAttribute('href', `${FIL}/elva.pdf`)
  const dokument = rader.nth(1).getByTestId('oversikt-dokument')
  await expect(dokument).toHaveCount(2)
  await expect(dokument.nth(0)).toHaveAttribute('href', `${FIL}/del 1.pdf`)
  await expect(dokument.nth(1)).toHaveAttribute('href', `${FIL}/del 2.pdf`)
  await expect(rader.nth(0).getByTestId('oversikt-arenden')).toHaveAccessibleName(
    'Ärenden och handlingar, Kommunfullmäktige 14 december 2026 kl. 11.10',
  )
  await expect(dokument.nth(1)).toHaveAccessibleName(
    'Hela dokumentet (PDF, 5 MB), Kommunfullmäktige 14 december 2026 kl. 13.15, del 2',
  )
})

test('länken Ärenden och handlingar öppnar sammanträdets sida med tangentbordet (#331)', async ({ page }) => {
  const rader = await visa(page, FALL)
  await rader.nth(0).getByRole('link').first().focus()
  await page.keyboard.press('Tab')
  await expect(rader.nth(0).getByTestId('oversikt-arenden')).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(rader.nth(0).getByTestId('oversikt-dokument')).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/politik\/sammantraden\/9001$/)
})

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(colorScheme === 'light' ? 'ljust läge' : 'mörkt läge', () => {
    test.use({ colorScheme })
    for (const [enhet, width] of [['dator', 1280], ['mobil', 375]] as const) {
      test(`klickytor, placering, bredd och axe på ${enhet} (#331)`, async ({ page }) => {
        await page.setViewportSize({ width, height: 812 })
        const rader = await visa(page, FALL)
        const lankar = page.getByTestId('oversikt-handlingar').getByRole('link')
        await expect(lankar).toHaveCount(5)
        for (const l of await lankar.all()) expect((await l.boundingBox())!.height).toBeGreaterThanOrEqual(24)

        const rad = (await rader.nth(0).boundingBox())!
        const datum = (await rader.nth(0).getByRole('link').first().boundingBox())!
        const grupp = (await rader.nth(0).getByTestId('oversikt-handlingar').boundingBox())!
        if (enhet === 'dator') {
          // Till höger på samma rad.
          expect(Math.abs(grupp.x + grupp.width - (rad.x + rad.width))).toBeLessThanOrEqual(1)
          expect(grupp.y).toBeLessThan(datum.y + datum.height)
        } else {
          // På en egen rad under datumet, från radens början.
          expect(grupp.y).toBeGreaterThanOrEqual(datum.y + datum.height)
          expect(Math.abs(grupp.x - rad.x)).toBeLessThanOrEqual(1)
        }
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0)

        const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
        expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
      })
    }
  })
}
