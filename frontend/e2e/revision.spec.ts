import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'

// Revision (#337, steg 1): listan, granskningens sida, redaktionens kopplingsförslag och vägen lista → granskning →
// paragraf → tillbaka. Sidan Revisionen och sex av rapporterna är inspelade (backend/tests/fixtures/revision).
// Kommunstyrelsens protokoll 2026-02-24 har § 30 Yttrande - Granskning investeringsprocessen.

const api = `http://127.0.0.1:${API_PORT}`
const INVEST = 'Granskning av investeringsprocessen'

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
      await granska(page)
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
    })
  }
}
