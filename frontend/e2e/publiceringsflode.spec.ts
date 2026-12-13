import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { steg } from './steg'
import { WCAG } from './wcag'

// Söm 2 (#330): en utgivare godkänner den version som hen ser. Har uppgiften ändrats sedan sidan öppnades nekas
// steget, beskedet och den nya versionen visas, och knappen gäller därefter den. `request` är redaktören som ändrar
// medan sidan är öppen. API:ts regler för alla typer prövas i söm 1 (test_publiceringsflode.py).

const api = `http://127.0.0.1:${API_PORT}`
const ANDRAD = 'Uppgiften har ändrats sedan du öppnade den. Läs igenom den igen.'

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

async function axe(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

test('en rättelse som har ändrats visas i sin nya version innan den kan granskas', async ({ page, request }) => {
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const { behandlingar } = await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()
  await request.post(`${api}/api/auth/test/redaktor`)
  const skapad = await request.post(`${api}/api/rattelser`, {
    data: {
      sammantrade_id: sammantrade.id, objekt: 'behandling', paragraf: behandlingar[4].paragraf, falt: 'rubrik',
      nytt: 'Den första rubriken', motivering: 'Prov.', felet_i: 'inlasningen',
    },
  })
  expect(skapad.status(), await skapad.text()).toBe(201)
  const { id } = await skapad.json()

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/rattelser')
  const rattelse = page.locator(`#rattelse-${id}`)
  await expect(rattelse.getByTestId('nytt')).toHaveText('Den första rubriken')

  // Redaktören ändrar utkastet medan utgivaren läser.
  expect((await request.patch(`${api}/api/rattelser/${id}`, { data: { nytt: 'Den andra rubriken' } })).ok()).toBeTruthy()
  await rattelse.getByTestId('granska').click()
  await expect(rattelse.getByRole('alert')).toHaveText(ANDRAD)
  await expect(rattelse.getByTestId('nytt')).toHaveText('Den andra rubriken')
  await expect(page.getByTestId('rattelser-utkast').locator(`[data-id="${id}"]`)).toBeVisible()
  await axe(page)

  // Knappen gäller nu den nya versionen.
  await rattelse.getByTestId('granska').click()
  await expect(page.getByTestId('rattelser-granskad').locator(`[data-id="${id}"]`)).toBeVisible()
  await expect(rattelse.getByRole('alert')).toHaveCount(0)
  await request.post(`${api}/api/auth/test/utgivare`)
  await steg(request, 'rattelser', id, 'kassering', 'Test.')
})

test('en batch där en period har ändrats nekas, och beskedet anger personen', async ({ page, request }) => {
  await request.post(`${api}/api/auth/test/redaktor`)
  const personer = (await (await request.get(`${api}/api/sammansattning/personer`)).json()).slice(0, 2)
  const skapade = await request.post(`${api}/api/partitillhorighet/batcher`, {
    data: {
      motivering: 'Prov.',
      perioder: personer.map((p: { id: number }) => ({ ledamot_id: p.id, parti: '-', fran: '2018-01-01', till: '2018-12-31' })),
    },
  })
  expect(skapade.status(), await skapade.text()).toBe(201)
  const perioder: { id: number; batch: number; ledamot: { namn: string } }[] = await skapade.json()

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/partitillhorighet')
  const batch = page.locator(`[data-testid="batch"][data-batch="${perioder[0].batch}"]`)
  await expect(batch).toBeVisible()
  const andring = await request.patch(`${api}/api/partitillhorighet/${perioder[1].id}`, { data: { till: '2018-06-30' } })
  expect(andring.ok(), await andring.text()).toBeTruthy()

  await batch.getByTestId('granska-batch').click()
  await expect(page.locator(`[data-batchfel="${perioder[0].batch}"]`)).toHaveText(`${ANDRAD} Det gäller ${perioder[1].ledamot.namn}.`)
  await expect(page.locator(`#period-${perioder[1].id}`)).toContainText('2018-06-30')
  for (const p of perioder) await expect(page.getByTestId('perioder-utkast').locator(`[data-id="${p.id}"]`)).toBeVisible()
  await axe(page)

  await batch.getByTestId('granska-batch').click()
  for (const p of perioder) await expect(page.getByTestId('perioder-granskad').locator(`[data-id="${p.id}"]`)).toBeVisible()
  await request.post(`${api}/api/auth/test/utgivare`)
  for (const p of perioder) await steg(request, 'partitillhorighet', p.id, 'kassering', 'Test.')
})

// Budgetförslagen läses in när servern startar, och budget.spec.ts publicerar dem. Här används ett utkast om det finns,
// annars en ny version av det publicerade, som kasseras sist.
test('två redaktörer rättar samma budgetförslag, och den andra har kvar sina ändringar', async ({ page, request }) => {
  await request.post(`${api}/api/auth/test/redaktor`)
  const alla: { id: number; nyckel: string; budgetar: number; status: string }[] =
    await (await request.get(`${api}/api/budgetforslag`)).json()
  const m = alla.filter((f) => f.nyckel === 'M' && f.budgetar === 2027)
  let id = m.find((f) => f.status === 'utkast')?.id
  const nyVersion = id === undefined
  if (id === undefined) {
    const publicerad = m.find((f) => f.status === 'publicerad')!
    const ny = await request.post(`${api}/api/budgetforslag/${publicerad.id}/versioner`, { data: { motivering: 'Prov.' } })
    expect(ny.status(), await ny.text()).toBe(201)
    id = (await ny.json()).id as number
  }
  const den_andra_sparar = async (anmarkning: string) => {
    const { versionsmarkor } = await (await request.get(`${api}/api/budgetforslag/${id}`)).json()
    const svar = await request.patch(`${api}/api/budgetforslag/${id}`, { data: { anmarkning, versionsmarkor } })
    expect(svar.ok(), await svar.text()).toBeTruthy()
  }

  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/budgetutkast')
  const kort = page.locator('[data-testid="budgetutkast"][data-nyckel="M"]')
  const anmarkning = kort.getByLabel('Anmärkning')
  await kort.getByRole('button', { name: 'Rätta' }).click()
  await anmarkning.fill('Min anmärkning.')

  await den_andra_sparar('Den andras anmärkning.')
  await kort.getByTestId('spara').click()
  await expect(kort.getByRole('status')).toHaveText(ANDRAD)
  // Det skrivna finns kvar, och den sparade versionen visas ovanför formuläret.
  await expect(anmarkning).toHaveValue('Min anmärkning.')
  await expect(kort.getByTestId('krock')).toContainText('Dina ändringar finns kvar i formuläret.')
  await expect(kort.getByTestId('uppgifter')).toBeVisible()
  await expect(kort.getByText('Den andras anmärkning.', { exact: true })).toBeVisible()
  await axe(page)

  // Ett nytt Spara gäller den version som nu visas.
  await kort.getByTestId('spara').click()
  await expect(kort.getByRole('status')).toHaveText('Sparat som utkast.')
  await expect(kort.getByTestId('krock')).toHaveCount(0)

  // Redaktören kan i stället utgå från den andras version.
  await den_andra_sparar('Den andras nya anmärkning.')
  await anmarkning.fill('Min nya anmärkning.')
  await kort.getByTestId('spara').click()
  await kort.getByTestId('borja-om').click()
  await expect(anmarkning).toHaveValue('Den andras nya anmärkning.')
  await expect(kort.getByTestId('krock')).toHaveCount(0)

  if (nyVersion) {
    await request.post(`${api}/api/auth/test/utgivare`)
    await steg(request, 'budgetforslag', id, 'kassering', 'Test.')
  }
})
