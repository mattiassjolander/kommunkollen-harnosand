import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import type { Kalender, KommandeSammantrade, Sammantrade } from '../src/api'
import { WCAG } from './wcag'

// Sammanträdessidan före protokollet (#314): kallelsens punkter med underlag och ärendekedja. Backend räknar
// punkterna, sidorna och kedjan (tests/test_kallelsesida.py). Här byts svaret ut, så att sidan visar alla fall.
const api = `http://127.0.0.1:${API_PORT}`
const PDF = 'https://harnosand.se/download/18.1/1/Handlingar%20kommunfullm%C3%A4ktige%202026-12-14.pdf'

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar fullmäktiges protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-kf', 'harnosand-sammantradesplaner']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
  expect((await request.post(`${api}/api/auth/logga-ut`)).ok()).toBeTruthy()
})

async function axe(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

/** Alla länkar och knappar i `omrade` är minst 24 px höga (WCAG 2.5.8, #264). */
async function klickytor(page: Page, omrade: string) {
  const hojder = await page.$$eval(`${omrade} a, ${omrade} button`, (el) =>
    el.map((e) => [e.textContent?.trim().slice(0, 30), Math.round(e.getBoundingClientRect().height)] as const),
  )
  expect(hojder.length).toBeGreaterThan(0)
  expect(hojder.filter(([, h]) => h < 24)).toEqual([])
}

function kommande(id: number, andra: Partial<KommandeSammantrade> = {}): KommandeSammantrade {
  const tidigare = {
    sammantrade: { id: 9001, datum: '2026-12-01', organ: { id: 'KS', namn: 'Kommunstyrelsen' } },
    paragraf: 180,
    rubrik: 'Svar på motion om cykelvägar',
    beslut: 'Kommunstyrelsen föreslår kommunfullmäktige att avslå motionen.',
    utfall: { typ: 'forslag' as const, organ: 'kommunfullmäktige' },
    markningar: [
      { id: 'votering' as const, text: 'Votering 9–6' },
      { id: 'reservation' as const, text: 'Reservation C, MP' },
      { id: 'oenighet' as const, text: 'Oenighet' },
    ],
  }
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
      titel: 'Handlingar kommunfullmäktige 2026-12-14',
      typ: 'handlingar',
      url: `${PDF}#page=1`,
      storlek: 54_000_000,
      sidor: 300,
      status: 'last',
      finns_inte_langre: false,
      senast_sedd: '2026-12-08',
    },
    punkter: [
      { ordning: 0, paragraf: 170, rubrik: 'Val av justerare', diarienummer: [], sida: null, underlag: null, forslag: null, arenden: [] },
      {
        ordning: 1, paragraf: 171, rubrik: 'Svar på motion om cykelvägar', diarienummer: ['KS/2026-100'], sida: 142,
        underlag: { fran: 142, till: 159, storlek: 54_000_000, url: `${PDF}#page=142` },
        forslag: {
          inledning: 'Kommunstyrelsen föreslår kommunfullmäktige besluta',
          att_satser: ['att avslå motionen,', 'att uppdra åt samhällsnämnden att utreda cykelvägarna.'],
          olasta_tabeller: [],
        },
        arenden: [{ id: 77, behandlingar: [tidigare] }],
      },
      { ordning: 2, paragraf: 172, rubrik: 'Mål och budget 2027', diarienummer: ['KS/2026-200'], sida: null, underlag: null, forslag: null, arenden: [] },
      {
        ordning: 3, paragraf: 173, rubrik: 'Avsägelser och fyllnadsval', diarienummer: [], sida: 170,
        underlag: { fran: 170, till: 300, storlek: 54_000_000, url: `${PDF}#page=170` }, forslag: null, arenden: [],
      },
    ],
    antal: { punkter: 4, med_underlag: 2, arenden_med_tidigare_behandlingar: 1 },
    avvikelser: [],
    ...andra,
  }
}

/** Ett planerat sammanträde i fullmäktige efter dagens datum (2026-11-20), med kallelsens punkter på sin sida. */
async function planerat(page: Page, data: (id: number) => KommandeSammantrade): Promise<number> {
  const kalender: Kalender = await (await page.request.get('/api/kalender?organ=KF')).json()
  const h = kalender.handelser.find((x) => x.status === 'planerat' && x.datum > kalender.idag)!
  expect(h).toBeTruthy()
  await page.route(`**/api/sammantraden/${h.id}`, (route) => route.fulfill({ json: data(h.id) }))
  await page.route('**/api/kalender', async (route) => {
    const svar = await route.fetch()
    const k: Kalender = await svar.json()
    for (const x of k.handelser) if (x.id === h.id) x.kallelsens_punkter = true
    await route.fulfill({ response: svar, json: k })
  })
  return h.id
}

test('ett planerat sammanträde med läst kallelse har en sida med punkterna och underlaget (#314)', async ({ page }) => {
  const id = await planerat(page, (id) => kommande(id))

  // Kalendern länkar till sammanträdets sida.
  await page.goto('/politik/kalender?vy=lista&organ=KF')
  const rad = page.locator(`#sammantrade-${id}`)
  await rad.getByTestId('kallelsens-arenden').click()
  await expect(page).toHaveURL(new RegExp(`/politik/sammantraden/${id}$`))

  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Kommunfullmäktige')
  await expect(page.getByTestId('kommande-sammantrade')).toContainText('Kommande sammanträde, enligt kallelsen')
  await expect(page.getByTestId('sammantradesinfo')).toContainText('kl. 13:00 · Sambiblioteket')
  const kallelsen = page.getByTestId('kallelselank')
  await expect(kallelsen).toHaveAttribute('href', `${PDF}#page=1`)
  await expect(kallelsen).toContainText('Handlingarna: Handlingar kommunfullmäktige 2026-12-14 (PDF, 54 MB, 300 sidor)')
  await expect(page.getByTestId('antal')).toHaveText('4 punkter i kallelsen, 2 med underlag, 1 ärende med tidigare behandlingar')

  const punkter = page.getByTestId('punkt')
  await expect(punkter).toHaveCount(4)
  await expect(page.getByText('Paragrafnumren är preliminära')).toBeVisible()
  // En punkt utan sida visas bara med rubriken.
  await expect(punkter.nth(2)).toContainText('§ 172Mål och budget 2027')
  await expect(punkter.nth(2).getByTestId('underlag')).toHaveCount(0)
  // Underlaget länkar till kommunens PDF på punktens sida, med sidorna och storleken i texten.
  const motion = punkter.nth(1)
  await expect(motion.getByTestId('punktens-dnr')).toHaveText('KS/2026-100')
  const underlag = motion.getByTestId('underlag')
  await expect(underlag).toHaveText('Underlag s. 142–159 (PDF, 54 MB)')
  await expect(underlag).toHaveAttribute('href', `${PDF}#page=142`)
  await expect(punkter.nth(3).getByTestId('underlag')).toHaveText('Underlag s. 170–300 (PDF, 54 MB)')
  // Ärendekedjan: tidigare behandlingar och länken till ärendet.
  await expect(motion.getByTestId('arendelank')).toHaveAttribute('href', '/politik/arenden/77')
  const tidigare = motion.getByTestId('tidigare-behandlingar')
  await expect(tidigare.getByRole('heading', { level: 3 })).toHaveText('Tidigare behandlingar')
  await expect(tidigare.getByTestId('tidigare-behandling')).toContainText(
    'Kommunstyrelsen 2026-12-01 § 180: Kommunstyrelsen föreslår kommunfullmäktige att avslå motionen. (Förslag till kommunfullmäktige)',
  )
  await expect(tidigare.getByRole('link').first()).toHaveAttribute('href', '/politik/sammantraden/9001/paragraf/180')
  // Märkningarna på den tidigare behandlingen, med samma färger som på sammanträdets sida (#319).
  const chips = tidigare.getByTestId('markning')
  await expect(chips).toHaveText(['Votering 9–6', 'Reservation C, MP', 'Oenighet'])
  await expect(chips.first()).toHaveClass(/fylld votering/)
  // Förslaget till beslut ur kallelsen, med en rad per att-sats (#319).
  const forslag = motion.getByTestId('forslag')
  await expect(forslag.getByRole('heading', { level: 3 })).toHaveText('Förslag till beslut')
  // Två att-satser blir en punktlista, som besluten.
  await expect(forslag.getByTestId('inledning')).toHaveText('Kommunstyrelsen föreslår kommunfullmäktige besluta')
  await expect(forslag.getByTestId('att-sats')).toHaveText([
    'att avslå motionen,',
    'att uppdra åt samhällsnämnden att utreda cykelvägarna.',
  ])
  await expect(punkter.nth(0).getByTestId('forslag')).toHaveCount(0)

  await klickytor(page, '[data-testid="kallelsen"]')
  await klickytor(page, '[data-testid="punkter"]')
  await axe(page)
})

test('delvis läst föredragningslista och kallelse som inte längre finns hos kommunen (#314)', async ({ page }) => {
  const id = await planerat(page, (id) =>
    kommande(id, {
      kallelse: { ...kommande(id).kallelse, url: null, finns_inte_langre: true, senast_sedd: '2026-12-06' },
      punkter: kommande(id).punkter.map((p) => ({ ...p, underlag: p.underlag && { ...p.underlag, url: null } })),
    }),
  )
  await page.goto(`/politik/sammantraden/${id}`)
  await expect(page.getByTestId('kallelsen-finns-inte')).toContainText(
    'Kallelsen finns inte längre på kommunens webbplats (senast sedd 2026-12-06)',
  )
  await expect(page.getByTestId('kallelselank')).toHaveCount(0)
  await expect(page.getByTestId('punkt').nth(1).getByTestId('underlag')).toHaveText('Underlag s. 142–159')
  await expect(page.locator('main a[href^="https://harnosand.se"]')).toHaveCount(0)
  await axe(page)

  await page.unrouteAll({ behavior: 'ignoreErrors' })
  await planerat(page, (id) =>
    kommande(id, {
      kallelse: { ...kommande(id).kallelse, status: 'delvis_fel' },
      punkter: kommande(id).punkter.map((p) => ({ ...p, underlag: null })),
      antal: { punkter: 4, med_underlag: 0, arenden_med_tidigare_behandlingar: 1 },
      avvikelser: [{ text: 'Handlingar kommunfullmäktige 2026-12-14: kunde bara delvis läsas (Sidan 9 hittades inte). Sidorna anges därför inte.', lank: null }],
    }),
  )
  await page.goto(`/politik/sammantraden/${id}`)
  await expect(page.getByTestId('avvikelser')).toContainText('kunde bara delvis läsas')
  await expect(page.getByTestId('underlag')).toHaveCount(0)
  await expect(page.getByTestId('antal')).not.toContainText('med underlag')
  await axe(page)
})

test('en behandling i protokollet får länken Underlag ur kallelsen (#314)', async ({ page }) => {
  await page.route(/\/api\/sammantraden\/\d+$/, async (route) => {
    const svar = await route.fetch()
    const data = (await svar.json()) as Sammantrade
    data.behandlingar[0].underlag = {
      fran: 13, till: 18, storlek: 17_400_000, url: `${PDF}#page=13`, titel: 'Kungörelse', typ: 'kungorelse',
    }
    await route.fulfill({ response: svar, json: data })
  })
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByRole('rowheader').getByRole('link').click()
  const forsta = page.getByTestId('behandling').first()
  const underlag = forsta.getByTestId('underlag')
  await expect(underlag).toHaveText('Underlag ur kallelsen, s. 13–18 (PDF, 17 MB)')
  await expect(underlag).toHaveAttribute('href', `${PDF}#page=13`)
  await expect(page.getByTestId('behandling').nth(1).getByTestId('underlag')).toHaveCount(0)
  expect((await underlag.boundingBox())!.height).toBeGreaterThanOrEqual(24)
  await axe(page)
})
