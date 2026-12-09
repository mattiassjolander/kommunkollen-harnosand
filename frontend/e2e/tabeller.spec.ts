import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import type { Behandling, Kalender, KommandeSammantrade, Sammantrade } from '../src/api'
import { WCAG } from './wcag'

// Tabeller i beslut och förslag till beslut (#321). Backend läser ut tabellen och sparar den som tabbseparerade rader
// i samma textfält (tests/test_tabeller.py). Här byts svaret ut mot tjänstgöringsordningen i KS 2026-12-01 § 186 och
// KF 2026-12-14 § 210, så att sidan visar tabellen och reservrutan på desktop och mobil.
const api = `http://127.0.0.1:${API_PORT}`
const PROTOKOLL = 'https://harnosand.se/download/18.1/1/Protokoll%20kommunstyrelsen%202026-12-01.pdf'
const KALLELSE = 'https://harnosand.se/download/18.2/2/Handlingar%20kommunfullm%C3%A4ktige%202026-12-14.pdf'

const RUBRIKER = ['Parti', '1:a', '2:a', '3:e', '4:e', '5:e', '6:e', '7:e', '8:e', '9:e']
const RADER = [
  RUBRIKER,
  ['S', 'S', 'M', 'L', 'V', 'C', 'MP', 'KD', 'NP', 'SD'],
  ['M', 'M', 'L', 'S', 'KD', 'SD', 'NorrP', 'C', 'V', 'MP'],
  ['MP', 'MP', 'C', 'V', 'S', 'KD', 'L', 'M', 'NorrP', '-'],
  ['SD', '', '', '', '', '', '', '', '', ''],
  ['C', 'C', 'MP', 'V', '-', '-', '-', '-', '-', '-'],
  ['V', 'V', 'MP', 'C', '-', '-', '-', '-', '-', '-'],
  ['NorrP', 'NorrP', 'KD', 'SD', 'C', 'M', 'S', 'MP', 'V', '-'],
  ['KD', 'KD', 'NorrP', 'SD', '-', '-', '-', '-', '-', '-'],
  ['L', 'L', 'M', 'S', '-', '-', '-', '-', '-', '-'],
]
const TABELL = RADER.map((r) => r.join('\t')).join('\n')
const SATS = 'att fastställa ersättarnas tjänstgöringsordning för ersättare i kommunstyrelsen, nämnderna och utskott för ' +
  'mandatperioden 2027-2030 enligt nedanstående tabell:'
const INLEDNING = 'Kommunstyrelsen beslutar att föreslå kommunfullmäktige besluta'

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar fullmäktiges protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-kf', 'harnosand-sammantradesplaner']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
  expect((await request.post(`${api}/api/auth/logga-ut`)).ok()).toBeTruthy()
})

async function axe(page: Page) {
  await page.waitForLoadState('networkidle')
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

const ingenSidledsrullning = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)

/** Tabellen med 10 kolumner och 9 rader under rubrikraden, där SD-raden är tom efter partinamnet. */
async function forvantaTabell(omrade: Locator, etikett: string, bredd: number) {
  await expect(omrade.getByTestId('lopande').first()).toHaveText(`${INLEDNING} ${SATS}`)
  const ram = omrade.getByRole('region', { name: etikett })
  await expect(ram).toHaveAttribute('tabindex', '0')
  const tabell = ram.getByRole('table')
  await expect(tabell.getByRole('columnheader')).toHaveText(RUBRIKER)
  await expect(tabell.locator('th[scope="col"]')).toHaveCount(10)
  // Den första kolumnen blir inte radrubriker.
  await expect(tabell.getByRole('rowheader')).toHaveCount(0)
  const rader = tabell.locator('tbody tr')
  await expect(rader).toHaveCount(9)
  for (const [i, rad] of RADER.slice(1).entries()) await expect(rader.nth(i).locator('td')).toHaveText(rad)
  // Tabellens text krymper inte på mobil.
  expect(await tabell.locator('td').first().evaluate((e) => getComputedStyle(e).fontSize)).toBe('13px')
  // Sidan rullar inte i sidled. På mobil rullar tabellen i sin ram.
  expect(await ingenSidledsrullning(ram.page())).toBe(true)
  if (bredd < 600) expect(await ram.evaluate((e) => e.scrollWidth > e.clientWidth)).toBe(true)
  await ram.focus()
  await expect(ram).toBeFocused()
}

async function sammantradeMedId(page: Page, datum: string): Promise<number> {
  const lista: { id: number; datum: string }[] = await (await page.request.get(`${api}/api/sammantraden?organ=KF`)).json()
  return lista.find((x) => x.datum === datum)!.id
}

// KF 2025-03-24 § 25 i inspelningarna får beslutet med tabellen, eller en oläst tabell.
const DATUM = '2025-03-24'
const PARAGRAF = 25

async function medBeslut(page: Page, andra: Partial<Behandling>) {
  const id = await sammantradeMedId(page, DATUM)
  await page.route(new RegExp(`/api/sammantraden/${id}/behandlingar/${PARAGRAF}$`), async (route) => {
    const svar = await route.fetch()
    await route.fulfill({ response: svar, json: { ...((await svar.json()) as Behandling), ...andra } })
  })
  await page.route(new RegExp(`/api/sammantraden/${id}$`), async (route) => {
    const svar = await route.fetch()
    const data = (await svar.json()) as Sammantrade
    data.behandlingar = data.behandlingar.map((b) => (b.paragraf === PARAGRAF ? { ...b, ...andra } : b))
    await route.fulfill({ response: svar, json: data })
  })
  return id
}

const MED_TABELL = {
  beslut: `${INLEDNING}\n${SATS}\n${TABELL}`, inledning: INLEDNING, att_satser: [`${SATS}\n${TABELL}`], olasta_tabeller: [],
}

for (const lage of ['light', 'dark'] as const) {
  for (const bredd of [1280, 390]) {
    const namn = `${lage === 'light' ? 'ljust' : 'mörkt'} läge, ${bredd} px`

    test(`beslut med en tabell på paragrafsidan och sammanträdet, ${namn}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: lage })
      await page.setViewportSize({ width: bredd, height: 900 })
      const id = await medBeslut(page, MED_TABELL)

      await page.goto(`/politik/sammantraden/${id}/paragraf/${PARAGRAF}`)
      await forvantaTabell(page.getByTestId('beslut'), `Tabell i beslutet § ${PARAGRAF}`, bredd)
      await expect(page.getByTestId('olast-tabell')).toHaveCount(0)
      await axe(page)

      await page.goto(`/politik/sammantraden/${id}`)
      const rad = page.locator(`[data-testid="behandling"][data-paragraf="${PARAGRAF}"]`)
      await forvantaTabell(rad.getByTestId('beslutstext'), `Tabell i beslutet § ${PARAGRAF}`, bredd)
      await axe(page)
    })
  }
}

test('en tabell som inte kunde läsas ut ger reservrutan med en sidlänk', async ({ page }) => {
  for (const bredd of [1280, 390]) {
    await page.setViewportSize({ width: bredd, height: 900 })
    const rader = RADER.map((r) => r.filter((c) => c).join(' ')).join(' ')
    const id = await medBeslut(page, {
      beslut: `${INLEDNING}\n${SATS} ${rader}`, inledning: INLEDNING, att_satser: [`${SATS} ${rader}`],
      olasta_tabeller: [{ sida: 30, url: `${PROTOKOLL}#page=30` }],
    })
    await page.goto(`/politik/sammantraden/${id}/paragraf/${PARAGRAF}`)
    const ruta = page.getByTestId('beslut').getByTestId('olast-tabell')
    await expect(ruta).toHaveText('!Tabellen kunde inte läsas ut ur dokumentet. Se tabellen i protokollet, s. 30')
    await expect(ruta.getByRole('link', { name: 'Se tabellen i protokollet, s. 30' })).toHaveAttribute(
      'href', `${PROTOKOLL}#page=30`)
    // Ingen gissad tabell.
    await expect(page.getByTestId('beslutstabell')).toHaveCount(0)
    expect(await ingenSidledsrullning(page)).toBe(true)
    const hojd = await ruta.getByRole('link').evaluate((e) => e.getBoundingClientRect().height)
    expect(hojd).toBeGreaterThanOrEqual(24)
    await axe(page)
    await page.unrouteAll({ behavior: 'ignoreErrors' })
  }
})

function kommande(id: number, forslag: KommandeSammantrade['punkter'][number]['forslag']): KommandeSammantrade {
  return {
    id,
    kommande: true,
    organ: { id: 'KF', namn: 'Kommunfullmäktige' },
    datum: '2026-12-14',
    starttid: '13:00',
    plats: 'Sambiblioteket',
    plats_kalla: 'kallelse',
    status: 'planerat',
    kallelse: {
      titel: 'Handlingar kommunfullmäktige 2026-12-14', typ: 'handlingar', url: `${KALLELSE}#page=1`,
      storlek: 54_000_000, sidor: 470, status: 'last', finns_inte_langre: false, senast_sedd: '2026-12-08',
    },
    punkter: [{
      ordning: 5, paragraf: 210, rubrik: 'Ersättarnas tjänstgöringsordning för mandatperioden 2027-2030',
      diarienummer: ['KS/2026-649'], sida: 8, underlag: { fran: 8, till: 12, storlek: 54_000_000, url: `${KALLELSE}#page=8` },
      forslag, arenden: [],
    }],
    antal: { punkter: 1, med_underlag: 1, arenden_med_tidigare_behandlingar: 0 },
    avvikelser: [],
  }
}

async function planerat(page: Page, data: (id: number) => KommandeSammantrade): Promise<number> {
  const kalender: Kalender = await (await page.request.get('/api/kalender?organ=KF')).json()
  const h = kalender.handelser.find((x) => x.status === 'planerat' && x.datum > kalender.idag)!
  expect(h).toBeTruthy()
  await page.route(`**/api/sammantraden/${h.id}`, (route) => route.fulfill({ json: data(h.id) }))
  return h.id
}

const KF_SATS = 'att fastställa ersättarnas tjänstgöringsordning för mandatperioden 2027-2030 enligt nedanstående tabell:'
const KF_INLEDNING = 'Kommunstyrelsen föreslår kommunfullmäktige besluta'

for (const bredd of [1280, 390]) {
  test(`förslaget till beslut i kallelsen med en tabell och med reservrutan, ${bredd} px`, async ({ page }) => {
    await page.setViewportSize({ width: bredd, height: 900 })
    const id = await planerat(page, (id) => kommande(id, {
      inledning: KF_INLEDNING, att_satser: [`${KF_SATS}\n${TABELL}`], olasta_tabeller: [],
    }))
    await page.goto(`/politik/sammantraden/${id}`)
    const forslag = page.getByTestId('forslag')
    await expect(forslag.getByTestId('lopande').first()).toHaveText(`${KF_INLEDNING} ${KF_SATS}`)
    const ram = forslag.getByRole('region', { name: 'Tabell i förslaget § 210' })
    await expect(ram.locator('th[scope="col"]')).toHaveText(RUBRIKER)
    await expect(ram.locator('tbody tr')).toHaveCount(9)
    await expect(ram.locator('tbody tr').nth(3).locator('td')).toHaveText(RADER[4])
    expect(await ingenSidledsrullning(page)).toBe(true)
    await axe(page)

    await page.unrouteAll({ behavior: 'ignoreErrors' })
    await planerat(page, (id) => kommande(id, {
      inledning: KF_INLEDNING, att_satser: [`${KF_SATS} Parti 1:a 2:a`],
      olasta_tabeller: [{ sida: 8, url: `${KALLELSE}#page=8` }],
    }))
    await page.goto(`/politik/sammantraden/${id}`)
    const ruta = page.getByTestId('forslag').getByTestId('olast-tabell')
    await expect(ruta.getByRole('link', { name: 'Se tabellen i kallelsen, s. 8' })).toHaveAttribute(
      'href', `${KALLELSE}#page=8`)
    await expect(page.getByTestId('beslutstabell')).toHaveCount(0)
    await axe(page)
  })
}
