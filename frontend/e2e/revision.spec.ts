import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Revision (#337): listan, granskningens sida, analysen från utkast till publicerad, redaktionens kopplingsförslag och vägen lista → granskning →
// paragraf → tillbaka. Sidan Revisionen och sex av rapporterna är inspelade (backend/tests/fixtures/revision).
// Kommunstyrelsens protokoll 2026-02-24 har § 30 Yttrande - Granskning investeringsprocessen.

const api = `http://127.0.0.1:${API_PORT}`
const INVEST = 'Granskning av investeringsprocessen'

// Det skillen skriver (docs/revision.md). De inspelade rapporterna har bara sina två första sidor, så citaten är ur
// följebrevet. Svaret och åtgärden är ur kommunstyrelsens publicerade yttrande.
const svaret = (text: string) => ({ typ: 'svar', dokument: '18.61299ec19d429006cf63ff', sida: 2, text })
const REKOMMENDATION = 'lämnar synpunkter på de slutsatser som finns redovisade i rapporten'
const ANALYS = {
  rapport: '18.521e871a19b90f17c652bd4c',
  syfte: { sida: 1, text: 'genomfört en översiktlig granskning av kommunens investeringsprocess' },
  bedomning: { sida: 1, text: 'Uppdraget ingick i revisionsplanen för år 2025.' },
  sammanfattning: 'Revisionen har granskat hur kommunen beslutar om investeringar.',
  rekommendationer: [
    {
      text: REKOMMENDATION,
      sida: 1,
      riktad_till: 'kommunstyrelsen och samhällsnämnden',
      organ: ['KS', 'SAM'],
      svar: [{ organ: 'KS', kalla: svaret('Kommunstyrelsen är ansvarig för att riktlinjer och rutiner upprättas och efterföljs.') }],
      atgarder: [{ organ: 'KS', uppgifter: [{ status: 'paborjad', kalla: svaret('En riktlinje är idag under bearbetande') }] }],
    },
  ],
}

test.describe.configure({ mode: 'serial' })

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar kommunstyrelsens protokoll
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-ks', 'harnosand-revision']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
  // Kopplingen kan vara bekräftad sedan en tidigare körning mot samma databas.
  const bekraftade = await (await request.get(`${api}/api/revision/kopplingar?status=bekraftad`)).json()
  for (const k of bekraftade) {
    await request.post(`${api}/api/revision/kopplingar/${k.id}/beslut`, { data: { status: 'forslag', motivering: 'Test' } })
  }
  // Detsamma gäller analysen.
  await request.post(`${api}/api/auth/test/utgivare`)
  const { analyser } = await (await request.get(`${api}/api/revision/analyser`)).json()
  for (const a of analyser) {
    const steg = { publicerad: 'aterkallelse', utkast: 'avvisning', granskad: 'avvisning' }[a.granskning as string]
    if (steg) {
      await request.post(`${api}/api/revision/analyser/${a.id}/${steg}`, {
        data: { versionsmarkor: a.versionsmarkor, motivering: 'Test' },
      })
    }
  }
})

async function granska(page: Page) {
  await page.waitForLoadState('networkidle')
  await expect(page.getByText(/^Hämtar/)).toHaveCount(0)
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

const rad = (page: Page, titel: string) => page.getByTestId('granskning').filter({ hasText: titel })

test('listan visar granskningarna med typ och datum, och går att filtrera', async ({ page }) => {
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Revision' }).click()
  await expect(page).toHaveURL(/\/politik\/revision$/)
  await expect(page.getByRole('heading', { name: 'Revision', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Revision · Politik och beslut · Kommunkollen Härnösand')

  // Det senaste året visas först.
  await expect(page.getByRole('heading', { name: '2 granskningar 2026', level: 2 })).toBeVisible()
  const it = rad(page, 'Uppföljande granskning av IT-säkerhet')
  await expect(it).toContainText('Uppföljande granskning')
  await expect(it).toContainText('2026-04-22')
  await expect(it.getByTestId('saknat-svar')).toHaveText('Inget svar hittat i protokollen')
  await expect(page.getByTestId('kallrad')).toContainText('harnosand.se, Revisionen')

  await page.getByTestId('ar').selectOption('alla')
  await expect(page).toHaveURL(/ar=alla/)
  // Organ vars protokoll plattformen inte läser finns också i filtret.
  await page.getByTestId('organ').selectOption({ label: 'Överförmyndarnämnden' })
  await expect(page.getByTestId('granskning')).toHaveCount(2)
  await page.getByTestId('typ').selectOption({ label: 'Uppföljande granskning' })
  await expect(page.getByText('Ingen granskning matchar urvalet.')).toBeVisible()
  // Urvalet går att dela.
  await page.goto('/politik/revision?ar=alla&typ=revisionsberattelse')
  await expect(page.getByTestId('granskning')).toHaveCount(1)
  await expect(page.getByTestId('granskning')).toContainText('Ställd till kommunfullmäktige')
})

test('granskningens sida visar uppgifterna ur följebrevet och organ utan svar', async ({ page }) => {
  await page.goto('/politik/revision')
  await page.getByRole('link', { name: 'Uppföljande granskning av IT-säkerhet' }).click()
  await expect(page).toHaveTitle(
    'Uppföljande granskning av IT-säkerhet · Revision · Politik och beslut · Kommunkollen Härnösand',
  )
  const om = page.getByTestId('om-granskningen')
  await expect(om).toContainText('9 apr 2026')
  await expect(om.getByTestId('sista-svarsdag')).toHaveText('14 aug 2026')
  await expect(om).toContainText('Azets Revision & Rådgivning')
  await expect(om.getByTestId('rapport')).toHaveText('Öppna rapporten (PDF, 2 sidor)')
  expect((await page.request.get((await om.getByTestId('rapport').getAttribute('href'))!)).headers()['content-type']).toBe(
    'application/pdf',
  )
  await expect(page.getByTestId('organrad')).toHaveText(/Kommunstyrelsen\s*Inget svar hittat i protokollen/)

  await page.goto('/politik/revision?ar=2025')
  await page.getByRole('link', { name: 'Granskning av styrning och ledning av överförmyndarnämnden' }).click()
  await expect(page.locator('[data-testid=organrad][data-organ=OFN]')).toContainText('Kommunkollen läser inte organets protokoll')
  await expect(page.getByTestId('svar-anteckning')).toContainText('Kommunkollen läser inte överförmyndarnämndens protokoll.')
})

test('lista → granskning → paragraf → tillbaka, när redaktören har bekräftat svaret', async ({ page, browser }) => {
  // Läsaren ser att ett möjligt svar granskas, men inte vilket.
  const lasare = await (await browser.newContext()).newPage()
  await lasare.goto('/politik/revision?ar=2025')
  await expect(rad(lasare, INVEST).getByTestId('saknat-svar')).toHaveText('Ett möjligt svar granskas av redaktionen')
  await expect(rad(lasare, INVEST)).not.toContainText('§')

  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/kopplingar')
  const sektion = page.getByTestId('revisionskopplingar')
  await expect(sektion.getByRole('heading', { name: 'Revision', level: 2 })).toBeVisible()
  const forslag = sektion.getByTestId('revisionskoppling').filter({ hasText: INVEST })
  await expect(forslag).toContainText('§ 30 Yttrande - Granskning investeringsprocessen')
  await expect(forslag).toContainText('Granskningen nämns i rubriken: ”investeringsprocessen”')
  await granska(page)
  await forslag.getByTestId('bekrafta-revisions').click()
  await expect(forslag.getByTestId('revisions-beslutsfattare')).toContainText('Bekräftad av')

  await lasare.reload()
  const svar = rad(lasare, INVEST).getByTestId('svar')
  await expect(svar).toContainText('KS')
  await expect(svar.getByRole('link')).toHaveText('2026-02-24 § 30')

  await lasare.getByRole('link', { name: INVEST }).click()
  const ks = lasare.locator('[data-testid=organrad][data-organ=KS]')
  await expect(ks.getByTestId('svar')).toContainText('24 feb 2026, § 30 Yttrande - Granskning investeringsprocessen')
  await expect(ks.getByTestId('svar')).toContainText('att översända yttrandet till revisionen.')
  await expect(ks.getByTestId('publicerat-svar')).toContainText('publicerat 31 mars 2026')
  await expect(lasare.locator('[data-testid=organrad][data-organ=SAM]')).toContainText('Inget svar hittat i protokollen')

  await ks.getByTestId('svar').getByRole('link').click()
  await expect(lasare).toHaveURL(/\/paragraf\/30$/)
  await lasare.getByTestId('kopplade-granskningar').getByRole('link', { name: INVEST }).click()
  await expect(lasare.getByRole('heading', { name: INVEST, level: 1 })).toBeVisible()
  await lasare.getByRole('link', { name: '‹ Revision' }).click()
  await expect(lasare).toHaveURL(/\/politik\/revision$/)
  await lasare.context().close()
})

test('analysen läses in som utkast, granskas av en utgivare och visas sedan för läsaren', async ({ page, browser }) => {
  const lasare = await (await browser.newContext()).newPage()
  const lasIn = (analys: object) => page.request.post('/api/revision/analyser/inlasning', { data: { analyser: [analys] } })
  await page.request.post('/api/auth/test/redaktor')
  // Ett citat som inte står i rapporten avvisas.
  const avvisad = await lasIn({ ...ANALYS, bedomning: { sida: 1, text: 'Investeringsprocessen fungerar väl.' } })
  expect(avvisad.status()).toBe(422)
  expect((await avvisad.json()).detail).toContain('citatet står inte ordagrant på sidan 1')
  expect(await (await lasIn(ANALYS)).json()).toEqual({ nya: 1, oforandrade: 0 })

  // Redaktören som läste in den har inga knappar, och läsaren ser inget.
  await page.goto('/redaktion/revision')
  const kort = page.getByTestId('revisionsanalys').filter({ hasText: INVEST })
  await expect(kort.getByTestId('granskning')).toContainText('Utkast')
  await expect(kort.getByTestId('granska')).toHaveCount(0)
  await lasare.goto('/politik/revision?ar=2025')
  await expect(lasare.getByTestId('antal-rekommendationer')).toHaveCount(0)
  await rad(lasare, INVEST).getByRole('link', { name: INVEST }).click()
  await expect(lasare.getByTestId('ingen-analys')).toContainText('inte sammanställda här än')
  await expect(lasare.getByTestId('rekommendationer')).toHaveCount(0)

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/')
  await page.goto('/redaktion/revision')
  await granska(page)
  await kort.getByTestId('granska').click()
  await expect(kort.getByTestId('granskning')).toContainText('Granskad')
  await kort.getByTestId('publicera').click()
  await expect(kort.getByTestId('granskning')).toContainText('Publicerad')

  await lasare.reload()
  const bedomning = lasare.getByTestId('revisionens-bedomning')
  await expect(bedomning.getByTestId('bedomning')).toHaveText('”Uppdraget ingick i revisionsplanen för år 2025.”')
  await expect(bedomning.getByTestId('sammanfattning')).toContainText('Analys')
  const rek = lasare.getByTestId('rekommendationer')
  await expect(rek.getByRole('heading', { level: 2 })).toHaveText('1 rekommendation')
  await expect(rek.getByRole('heading', { level: 3 })).toHaveText('Till kommunstyrelsen och samhällsnämnden')
  await expect(rek.locator('[data-organ=SAM]').getByTestId('uppfoljningsstatus')).toHaveText('Ingen uppgift')
  const ks = rek.getByTestId('uppfoljning').filter({ hasText: 'Kommunstyrelsen' })
  await expect(ks.getByTestId('uppfoljningsstatus')).toHaveText('Påbörjad')
  await ks.getByText('Svar och 1 åtgärd').click()
  await expect(ks.getByTestId('uppgift')).toHaveCount(2)
  await expect(ks.getByTestId('uppgift').last()).toContainText('Åtgärd, påbörjad · 31 mars 2026')
  await expect(ks.getByRole('link', { name: 'Svaret på kommunens sida, s. 2' }).first()).toHaveAttribute(
    'href',
    /^\/api\/revision\/dokument\/\d+\/versioner\/1#page=2$/,
  )
  await granska(lasare)

  // Filtret på uppföljningsstatus.
  await lasare.goto('/politik/revision?ar=2025')
  await expect(lasare.getByTestId('antal-rekommendationer')).toContainText('1 rekommendation, sammanställda ur 1 av dem')
  await lasare.getByTestId('uppfoljningsfilter').selectOption({ label: 'Påbörjad' })
  await expect(lasare).toHaveURL(/uppfoljning=paborjad/)
  await expect(lasare.getByTestId('granskning')).toHaveCount(1)
  await expect(rad(lasare, INVEST).getByTestId('uppfoljningsstatus')).toHaveText(['Påbörjad', 'Ingen uppgift'])
  await lasare.context().close()
})

test('rapporterna hittas i Sök', async ({ page }) => {
  await page.goto('/sok?q=konsultink%C3%B6p&typ=revision')
  await page.getByRole('link', { name: /Granskning av konsultinköp/ }).first().click()
  await expect(page).toHaveURL(/\/politik\/revision\/\d+$/)
})

for (const lage of ['light', 'dark'] as const) {
  for (const bredd of [1280, 375]) {
    test(`axe: listan och granskningens sida i ${lage === 'light' ? 'ljust' : 'mörkt'} läge, ${bredd} px`, async ({ page }) => {
      await page.setViewportSize({ width: bredd, height: 900 })
      await page.emulateMedia({ colorScheme: lage })
      await page.goto('/politik/revision?ar=alla')
      await expect(page.getByTestId('granskning')).toHaveCount(6)
      await granska(page)
      await page.getByRole('link', { name: INVEST }).click()
      await expect(page.getByRole('heading', { name: INVEST, level: 1 })).toBeVisible()
      await page.getByTestId('rekommendationer').getByText('Svar och 1 åtgärd').click()
      await granska(page)
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
    })
  }
}
