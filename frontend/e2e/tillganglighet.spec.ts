import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { TEMANAMN } from '../src/hogtider'
import { REDAKTIONSUPPGIFTER } from '../src/redaktionsuppgifter'
import { visarEpost } from './redaktionsuppgifter'

// Automatiska tillgänglighetskontroller med axe (#199). Huvudvyerna kontrolleras i ljust och mörkt läge mot
// WCAG 2.2 nivå AA (wcag.ts). Ett fel stoppar bygget. Kända brister som inte går att rätta här står i UNDANTAG med
// en motivering och redovisas på sidan Tillgänglighet.

const api = `http://127.0.0.1:${API_PORT}`

/** Element som axe hoppar över, med motivering. Varje undantag ska också stå bland de kända bristerna. */
const UNDANTAG: { valjare: string; motivering: string }[] = []

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll och bygger sökindexet
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()
})

/** Samma dag som backend (playwright.config.ts), så att inget högtidstema visas av en slump. */
async function laseDatum(page: Page) {
  await page.clock.setFixedTime(new Date('2026-11-20T12:00:00+01:00'))
}

/** Väntar tills vyn har hämtat sina uppgifter. */
async function laddad(page: Page) {
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
}

async function granska(page: Page, vy: string) {
  await laddad(page)
  let axe = new AxeBuilder({ page }).withTags(WCAG)
  for (const u of UNDANTAG) axe = axe.exclude(u.valjare)
  const { violations } = await axe.analyze()
  const fel = violations.map((v) => ({
    regel: v.id,
    niva: v.impact,
    hjalp: v.help,
    element: v.nodes.map((n) => `${n.target.join(' ')}: ${n.failureSummary?.split('\n').slice(1).join(' ')}`),
  }))
  expect(fel, `axe hittade brister i ${vy}`).toEqual([])
}

/** Kalenderns vyer: namn, adress och om detaljpanelen ska öppnas. */
const KALENDERVYER: [string, string, boolean][] = [
  ['månad', '/politik/kalender?vy=manad&datum=2026-11-23', false],
  ['vecka', '/politik/kalender?vy=vecka&datum=2026-11-23', false],
  ['dag', '/politik/kalender?vy=dag&datum=2026-11-23', false],
  ['lista, tidigare', '/politik/kalender?vy=lista&flik=tidigare', false],
  ['detaljpanel', '/politik/kalender?vy=vecka&datum=2026-11-23', true],
]

const VYER: { namn: string; till: (page: Page) => Promise<void> }[] = [
  { namn: 'Översikt', till: async (page) => void (await page.goto('/')) },
  {
    namn: 'Översikt på mobil',
    till: async (page) => {
      await page.setViewportSize({ width: 390, height: 844 })
      await page.goto('/')
    },
  },
  { namn: 'Sammanträden', till: async (page) => void (await page.goto('/politik')) },
  {
    namn: 'ett sammanträde',
    till: async (page) => {
      await page.goto('/politik?organ=KF')
      await page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByRole('rowheader').getByRole('link').click()
      await expect(page).toHaveURL(/\/politik\/sammantraden\/\d+$/)
    },
  },
  {
    namn: 'en paragraf',
    till: async (page) => {
      await page.goto('/politik?organ=KF')
      await page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByRole('rowheader').getByRole('link').click()
      await page.locator('[data-testid="behandling"][data-paragraf="3"]').getByRole('link').first().click()
      await expect(page).toHaveURL(/\/paragraf\/3$/)
    },
  },
  { namn: 'Sök', till: async (page) => void (await page.goto('/sok?q=fr%C3%A5gestund')) },
  { namn: 'Ledamöter', till: async (page) => void (await page.goto('/politik/ledamoter')) },
  { namn: 'Ekonomi', till: async (page) => void (await page.goto('/ekonomi')) },
  { namn: 'Kalender', till: async (page) => void (await page.goto('/politik/kalender')) },
  // Kalenderns vyer (#269), på dator och mobil.
  ...KALENDERVYER.flatMap(([namn, url, detaljpanel]) =>
    (['dator', 'mobil'] as const).map((enhet) => ({
      namn: `Kalender, ${namn} på ${enhet}`,
      till: async (page: Page) => {
        if (enhet === 'mobil') await page.setViewportSize({ width: 375, height: 812 })
        await page.goto(url)
        if (detaljpanel) {
          await laddad(page)
          await page.locator('[data-sammantrade-id]').first().click()
          await expect(page.getByRole('dialog')).toBeVisible()
        }
      },
    })),
  ),
  // Fler vyer än issuen kräver: här hittade axe brister som har rättats, och kontrollen hindrar att de kommer tillbaka.
  { namn: 'Kommande ärenden', till: async (page) => void (await page.goto('/politik/kommande')) },
  { namn: 'Statistik', till: async (page) => void (await page.goto('/politik/statistik')) },
  { namn: 'Skatteunderlagsprognos', till: async (page) => void (await page.goto('/ekonomi/skatteunderlag')) },
  { namn: 'Ekonomiska flöden', till: async (page) => void (await page.goto('/ekonomi/floden')) },
  { namn: 'Om Kommunkollen', till: async (page) => void (await page.goto('/om')) },
  { namn: 'Datakällor', till: async (page) => void (await page.goto('/datakallor')) },
  { namn: 'Tillgänglighet', till: async (page) => void (await page.goto('/tillganglighet')) },
  { namn: 'Integritet', till: async (page) => void (await page.goto('/integritet')) },
  { namn: 'Begrepp', till: async (page) => void (await page.goto('/begrepp')) },
]

for (const lage of ['light', 'dark'] as const) {
  test.describe(lage === 'light' ? 'ljust läge' : 'mörkt läge', () => {
    test.use({ colorScheme: lage })
    for (const vy of VYER) {
      test(`axe: ${vy.namn}`, async ({ page }) => {
        await laseDatum(page)
        await vy.till(page)
        await granska(page, vy.namn)
      })
    }
    // Högtidstemana byter färger i ramen runt innehållet, så varje tema kontrolleras på Översikt.
    for (const tema of TEMANAMN) {
      test(`axe: Översikt med temat ${tema}`, async ({ page }) => {
        await laseDatum(page)
        await page.goto(`/?tema=${tema}`)
        await granska(page, `Översikt med temat ${tema}`)
      })
    }
  })
}

// Målstorlek i mobilbredd (#264): på en smal skärm står paragraflänkar, chips och knappar tätast, och regeln
// target-size (WCAG 2.5.8, minst 24 × 24 px eller 24 px avstånd) ska inte hitta något.
const MOBILVYER = ['Översikt', 'Sammanträden', 'ett sammanträde', 'en paragraf']
  .map((namn) => VYER.find((v) => v.namn === namn)!)
  .concat([
    { namn: 'Kalender, månad', till: async (page) => void (await page.goto('/politik/kalender?vy=manad&datum=2026-11-23')) },
    { namn: 'Kalender, lista', till: async (page) => void (await page.goto('/politik/kalender?vy=lista')) },
    { namn: 'Nyheter', till: async (page) => void (await page.goto('/politik/nyheter')) },
  ])

for (const lage of ['light', 'dark'] as const) {
  test.describe(`390 px bredd, ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, () => {
    test.use({ colorScheme: lage, viewport: { width: 390, height: 844 } })
    for (const vy of MOBILVYER) {
      test(`axe: ${vy.namn}`, async ({ page }) => {
        await laseDatum(page)
        await vy.till(page)
        await granska(page, `${vy.namn} i 390 px bredd`)
      })
    }
  })
}

test('sidan Tillgänglighet nås från Om Kommunkollen och har redogörelsens delar', async ({ page }) => {
  await page.goto('/om')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Tillgänglighet' }).click()
  await expect(page).toHaveURL(/\/tillganglighet$/)
  await expect(page.getByRole('heading', { name: 'Tillgänglighetsredogörelse', level: 1 })).toBeVisible()
  for (const rubrik of ['Hur tillgänglig är webbplatsen?', 'Kända brister', 'Hur vi testat webbplatsen', 'Rapportera brister']) {
    await expect(page.getByRole('heading', { name: rubrik, level: 2 })).toBeVisible()
  }
  await expect(page.getByTestId('frivillig')).toContainText('frivillig')
  await expect(page.getByTestId('bedomningsdatum')).toHaveText(/^\d{1,2} [a-zä]+ \d{4}$/)
  // Bristerna rapporteras till redaktionens e-post, som är en platshållare tills den är ifylld (#197).
  await visarEpost(page.getByRole('region', { name: 'Rapportera brister' }), REDAKTIONSUPPGIFTER.epost)
  await expect(page).toHaveTitle(/^Tillgänglighet · Om Kommunkollen · Kommunkollen Härnösand$/)
})

test('länken Hoppa till innehållet är det första tangentbordet når och flyttar fokus till innehållet', async ({ page }) => {
  await page.goto('/politik')
  await laddad(page)
  const lank = page.getByRole('link', { name: 'Hoppa till innehållet' })
  await expect(lank).not.toBeInViewport()
  await page.keyboard.press('Tab')
  await expect(lank).toBeFocused()
  await expect(lank).toBeInViewport()
  await page.keyboard.press('Enter')
  await expect(page.locator('main')).toBeFocused()
  // Nästa tabbsteg hamnar i innehållet, inte i navigeringen.
  await page.keyboard.press('Tab')
  expect(await page.evaluate(() => !!document.activeElement?.closest('main'))).toBe(true)
})
