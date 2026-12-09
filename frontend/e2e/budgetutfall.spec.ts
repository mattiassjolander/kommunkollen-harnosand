import AxeBuilder from '@axe-core/playwright'
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { WCAG } from './wcag'

// Budget och utfall (#322): Nyckeltal för året ur Kolada och SCB, och Investeringar och finansiering ur
// årsredovisningen och delårsrapporten med kontroll mot SCB. Uppföljningen för 2025 läses in ur
// `tests/fixtures/uppfoljning` och publiceras här. Den för 2027 läses in när servern startar och har inget utfall
// i Kolada och SCB. Filen körs efter budget.spec.ts, som publicerar 2027 genom gränssnittet.

// Som i budget.spec.ts: läser in en mapp mot samma databas som servern.
function lasIn(mapp: string) {
  const backend = join(process.cwd(), '..', 'backend')
  const url =
    process.env.DATABASE_URL ??
    execFileSync('uv', ['run', 'python', '-c', "import pgserver; print(pgserver.get_server('.e2e-db', cleanup_mode=None).get_uri())"], {
      cwd: backend,
      encoding: 'utf8',
    }).trim()
  execFileSync('uv', ['run', 'python', '-m', 'app.budgetforslag', mapp, '--redaktor', 'import@kommunkollen.test'], {
    cwd: backend,
    env: { ...process.env, DATABASE_URL: url },
  })
}

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll
  const api = `http://127.0.0.1:${API_PORT}`
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar`, { timeout: 300_000 })).ok()).toBeTruthy()
  lasIn(join(process.cwd(), '..', 'backend', 'tests', 'fixtures', 'uppfoljning'))
  // Utgivaren granskar och publicerar det som är utkast för 2025 och 2027.
  expect((await request.post(`${api}/api/auth/test/utgivare`)).ok()).toBeTruthy()
  for (const u of await (await request.get(`${api}/api/uppfoljning?status=utkast`)).json()) {
    if (![2025, 2027].includes(u.budgetar)) continue
    expect((await request.post(`${api}/api/uppfoljning/${u.id}/granskning`)).ok()).toBeTruthy()
    expect((await request.post(`${api}/api/uppfoljning/${u.id}/publicering`)).ok()).toBeTruthy()
  }
  await request.post(`${api}/api/auth/logga-ut`)
})

async function axe(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual([])
}

test('läsaren ser nyckeltalen för året och investeringarna och finansieringen (#322)', async ({ page }) => {
  await page.goto('/ekonomi/budget-och-utfall?ar=2025')

  // Åtta kort för 2025 ur Kolada och SCB, med riket och året före.
  const nyckeltal = page.getByTestId('arets-nyckeltal')
  await expect(nyckeltal.getByRole('heading', { name: 'Nyckeltal för 2025' })).toBeVisible()
  const kort = nyckeltal.getByTestId('statkort')
  await expect(kort).toHaveCount(8)
  const kassa = nyckeltal.locator('[data-matt="kolada:N03105"]')
  await expect(kassa.getByRole('heading')).toHaveText('Kassalikviditet')
  await expect(kassa.locator('.period')).toHaveText('2025')
  await expect(kassa.getByTestId('statforandring')).toContainText('mot 2024')
  await expect(kassa.getByTestId('statriket')).toContainText('Riket:')
  await expect(kassa.getByRole('link', { name: 'Kassalikviditet' })).toHaveAttribute('href', '/ekonomi#kort-kolada-N03105')
  // Likvida medel i mnkr ur SCB, som inte har riket.
  const likvida = nyckeltal.locator('[data-matt="scb:BalansKnN:065"]')
  await expect(likvida.getByTestId('statvarde')).toHaveText('83,3 mnkr')
  await expect(likvida.getByTestId('statriket')).toHaveText('Ingen siffra för riket')
  // Låneskulden per invånare länkar till lånekortet i varianten per invånare.
  await expect(
    nyckeltal.locator('[data-matt="kommunkollen:laneskuld-per-invanare"]').getByRole('link', { name: 'Låneskuld per invånare' }),
  ).toHaveAttribute('href', '/ekonomi?enhet=inv#kort-scb-BalansKnN-081')
  const kallor = nyckeltal.getByTestId('nyckeltal-kallor')
  await expect(kallor).toContainText('Kolada')
  await expect(kallor).toContainText('SCB')
  await expect(kallor).toContainText('hämtad')

  // Investeringar och finansiering: det som dokumentet anger med sida, annars "anges inte".
  const tabell = page.getByTestId('finansieringstabell')
  await expect(tabell.locator('caption')).toHaveText('Investeringar och finansiering 2025, mnkr')
  const inv = tabell.locator('tr[data-rad="investeringar"]')
  await expect(inv.locator('[data-kolumn="budget"]').getByRole('link')).toHaveAttribute('href', /arsredovisning-2025\.pdf#page=84$/)
  await expect(inv.locator('[data-kolumn="prognos"]').getByRole('link')).toHaveAttribute('href', /delarsrapport-2025\.pdf#page=30$/)
  await expect(inv.locator('[data-kolumn="avvikelse"]')).toContainText('+37,7 mnkr')
  await expect(inv.locator('[data-kolumn="avvikelse"]')).toContainText('budget minus utfall')
  const ny = tabell.locator('tr[data-rad="nyupplaning"]')
  await expect(ny.locator('[data-kolumn="prognos"]')).toHaveText('anges inte')
  await expect(ny.locator('[data-kolumn="avvikelse"]')).toHaveText('anges inte')
  await expect(tabell.locator('tr[data-rad="likvida_medel"] [data-kolumn="budget"]')).toHaveText('anges inte')
  await expect(page.getByTestId('finansiering-kontroll')).toBeVisible()

  // Utfallet mot SCB: låneskulden stämmer, de likvida medlen skiljer sig och skillnaden visas.
  const scb = page.getByTestId('scbkontroll')
  await expect(scb.locator('[data-rad="laneskuld"]')).toHaveAttribute('data-stammer', 'true')
  await expect(scb.locator('[data-rad="laneskuld"]')).toContainText('stämmer med SCB')
  const likvidaScb = scb.locator('[data-rad="likvida_medel"]')
  await expect(likvidaScb).toHaveAttribute('data-stammer', 'false')
  await expect(likvidaScb).toContainText('skiljer sig från SCB')
  await expect(likvidaScb).toContainText('+1,7 mnkr')
  await expect(likvidaScb.getByRole('link', { name: '83,3 mnkr' })).toHaveAttribute('href', '/ekonomi#kort-scb-BalansKnN-065')

  await axe(page)
  await page.setViewportSize({ width: 375, height: 812 })
  await axe(page)

  // Ett år utan bokslut i Kolada och SCB visar en mening i stället för korten. Finansieringen är inte avläst.
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.getByTestId('uppfoljning-ar').selectOption('2027')
  await expect(page.getByTestId('nyckeltal-saknas')).toHaveText('Kolada och SCB har inget utfall för 2027 än.')
  await expect(page.getByTestId('arets-nyckeltal').getByTestId('statkort')).toHaveCount(0)
  await expect(page.getByTestId('finansiering-ej-avlast')).toContainText('inte avlästa för 2027')
  await axe(page)
})

test('kortet länkar till nyckeltalet på Ekonomisidan (#322)', async ({ page }) => {
  await page.goto('/ekonomi/budget-och-utfall?ar=2025')
  const kassa = page.getByTestId('arets-nyckeltal').locator('[data-matt="kolada:N03105"]')
  const varde = await kassa.getByTestId('statvarde').textContent()
  await kassa.getByRole('link', { name: 'Kassalikviditet' }).click()
  await expect(page).toHaveURL(/\/ekonomi#kort-kolada-N03105$/)
  const ekonomikort = page.locator('#kort-kolada-N03105')
  await expect(ekonomikort).toBeVisible()
  // Samma värde för 2025 som i tabellen på Ekonomisidan, där enheten står i rubriken.
  await ekonomikort.getByRole('button', { name: 'Tabell' }).click()
  await expect(ekonomikort.locator('tr', { hasText: '2025' })).toContainText(varde!.replace(/\s*%\s*$/, '').trim())
})
