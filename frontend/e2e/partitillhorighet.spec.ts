import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'

const api = `http://127.0.0.1:${API_PORT}`

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

// Söm 2 (#100): redaktören fastställer partiet för en period, utgivaren publicerar, och läsaren ser partiet med
// markering och vad protokollet anger. Perioden återkallas sist, så att protokollens uppgifter gäller igen.
test('en fastställd partitillhörighet från personsidan till sammanträdet', async ({ page, request }) => {
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const narvaro = (await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()).narvaro
  const person = narvaro.find(
    (p: { parti: string | null; ledamot_id: number | null; kategori: string; parti_harlett?: unknown }) =>
      p.parti && p.parti !== '-' && p.ledamot_id && p.kategori === 'beslutande' && !p.parti_harlett,
  )

  // Redaktören registrerar en period som partilös på personens sida.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto(`/politik/ledamoter/${person.ledamot_id}`)
  const sektion = page.getByTestId('faststalld-partitillhorighet')
  await expect(sektion).toContainText('Ingen period är fastställd.')
  await sektion.getByTestId('period-parti').fill('-')
  await sektion.getByTestId('period-fran').fill('2026-01-01')
  await sektion.getByTestId('period-motivering').fill('Lämnade partiet enligt protokollet från december.')
  await sektion.getByTestId('spara-period').click()
  await expect(sektion.getByTestId('period-sparad')).toContainText('sparad som utkast')

  // Utkastet gäller inte.
  await page.request.post('/api/auth/logga-ut')
  await page.goto(`/politik/sammantraden/${sammantrade.id}`)
  const rad = page.getByTestId('person').filter({ hasText: person.namn }).first()
  await expect(rad.getByTestId('parti')).toHaveAttribute('data-parti', person.parti)
  await expect(rad.getByTestId('partitillhorighet')).toHaveCount(0)

  // Utgivaren granskar och publicerar under fliken Partitillhörighet.
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Redaktion' }).click()
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Partitillhörighet' }).click()
  const utkast = page.getByTestId('perioder-utkast').getByTestId('period').first()
  await expect(utkast).toContainText(person.namn)
  await utkast.getByTestId('granska').click()
  await page.getByTestId('perioder-granskad').getByTestId('period').first().getByTestId('publicera').click()
  await expect(page.getByTestId('perioder-publicerad').getByTestId('period')).toHaveCount(1)

  // Läsaren ser partiet med markering och vad protokollet anger.
  await page.request.post('/api/auth/logga-ut')
  await page.goto(`/politik/sammantraden/${sammantrade.id}`)
  await expect(rad.getByTestId('parti')).toHaveAttribute('data-parti', '-')
  const markering = rad.getByTestId('partitillhorighet')
  await expect(markering).toContainText('Fastställt av redaktionen')
  await expect(markering).toHaveAttribute('data-protokollet', person.parti)
  await markering.locator('summary').click()
  await expect(markering).toContainText('2026-01-01 – tills vidare')
  await expect(markering).toContainText('Lämnade partiet enligt protokollet från december.')
  await page.goto(`/politik/ledamoter/${person.ledamot_id}`)
  await expect(page.getByTestId('faststalld-period')).toHaveCount(1)
  await expect(page.getByTestId('periodformular')).toHaveCount(0)

  // Utgivaren återkallar perioden, och protokollets uppgift gäller igen.
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/partitillhorighet')
  const publicerad = page.getByTestId('perioder-publicerad').getByTestId('period').first()
  await publicerad.getByTestId('aterkalla').click()
  await publicerad.getByTestId('aterkalla-motivering').fill('Perioden var fel.')
  await publicerad.getByTestId('spara-aterkallelse').click()
  await expect(page.getByTestId('perioder-aterkallad').getByTestId('period')).toHaveCount(1)
  await page.request.post('/api/auth/logga-ut')
  await page.goto(`/politik/sammantraden/${sammantrade.id}`)
  await expect(rad.getByTestId('parti')).toHaveAttribute('data-parti', person.parti)
  await expect(rad.getByTestId('partitillhorighet')).toHaveCount(0)
})

// Söm 2 (#100, del 2): redaktören ändrar ett förslag och bekräftar det i en batch, en utgivare publicerar
// batchen, och läsaren ser partiet med markering och vad protokollet anger. Perioderna återkallas sist.
test('förslag bekräftas i en batch och publiceras tillsammans', async ({ page, request }) => {
  await request.post(`${api}/api/auth/test/redaktor`)
  const forslag = await (await request.get(`${api}/api/partitillhorighet/forslag`)).json()
  const person = forslag.find(
    (f: { perioder: { parti: string; krockar: unknown[] }[] }) =>
      f.perioder.length === 1 && f.perioder[0].parti !== '-' && !f.perioder[0].krockar.length,
  )
  expect(person).toBeTruthy()

  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/partitillhorighet')
  const sektion = page.getByTestId('periodforslag')
  await sektion.getByTestId('forslag-sok').fill(person.ledamot.namn)
  const rad = sektion.locator(`[data-testid="forslag"][data-ledamot="${person.ledamot.id}"]`)
  await expect(rad.getByTestId('forslag-parti')).toHaveValue(person.perioder[0].parti)
  await expect(rad.getByTestId('belagg')).toContainText(String(person.perioder[0].antal_per_parti[person.perioder[0].parti]))
  await rad.getByTestId('forslag-parti').fill('-')
  await rad.getByTestId('forslag-motivering').fill('Partilös enligt prov.')
  await rad.getByTestId('valj').check()
  await sektion.getByTestId('bekrafta-forslag').click()
  await expect(page.getByTestId('batch-sparad')).toContainText('1 period är sparad som utkast')
  await expect(sektion.locator(`[data-testid="forslag"][data-ledamot="${person.ledamot.id}"]`)).toHaveCount(0)

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/partitillhorighet')
  await page.getByTestId('perioder-utkast').locator('..').getByTestId('granska-batch').first().click()
  await page.getByTestId('publicera-batch').first().click()
  await expect(page.getByTestId('perioder-publicerad').getByTestId('period')).toHaveCount(1)

  // Läsaren ser partiet med markering och vad protokollet anger.
  await page.request.post('/api/auth/logga-ut')
  const sida = await (await request.get(`${api}/api/ledamoter/${person.ledamot.id}`)).json()
  const s = sida.sammantraden.find((x: { partitillhorighet: unknown }) => x.partitillhorighet)
  await page.goto(`/politik/sammantraden/${s.sammantrade.id}`)
  const markering = page.getByTestId('person').filter({ hasText: s.namn }).first().getByTestId('partitillhorighet')
  await expect(markering).toContainText('Fastställt av redaktionen')
  await markering.locator('summary').click()
  await expect(markering).toHaveAttribute('data-protokollet', person.perioder[0].parti)
  await expect(markering).toContainText('Partilös enligt prov.')

  // Återkalla, så att protokollens uppgifter gäller igen för följande tester.
  await request.post(`${api}/api/auth/test/utgivare`)
  for (const t of await (await request.get(`${api}/api/partitillhorighet?status=publicerad`)).json()) {
    expect((await request.post(`${api}/api/partitillhorighet/${t.id}/aterkallelse`, { data: { motivering: 'Test.' } })).ok()).toBeTruthy()
  }
})

// Söm 2 (#100, del 3): en krock syns i fliken, redaktören bekräftar den som fel i protokollet, och när rättelsen är
// publicerad är protokollet märkt med felaktigheter. Rättelsen och perioden återkallas sist.
test('en krock bekräftas som fel i protokollet', async ({ page, request }) => {
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const narvaro = (await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()).narvaro
  const person = narvaro.find(
    (p: { parti: string | null; ledamot_id: number | null; kategori: string; parti_harlett?: unknown }) =>
      p.parti && p.parti !== '-' && p.ledamot_id && p.kategori === 'beslutande' && !p.parti_harlett,
  )
  await request.post(`${api}/api/auth/test/redaktor`)
  const period = await (await request.post(`${api}/api/partitillhorighet`, {
    data: { ledamot_id: person.ledamot_id, parti: '-', fran: '2026-03-23', till: '2026-03-23', motivering: 'Prov.' },
  })).json()
  await request.post(`${api}/api/auth/test/utgivare`)
  await request.post(`${api}/api/partitillhorighet/${period.id}/granskning`)
  await request.post(`${api}/api/partitillhorighet/${period.id}/publicering`)

  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/partitillhorighet')
  await page.getByTestId('filter-krockar').click()
  await expect(page.locator(`[data-testid="periodperson"][data-ledamot="${person.ledamot_id}"] [data-testid="antal-krockar"]`)).toHaveText('1')
  const krock = page.locator(`[data-testid="krockperson"][data-ledamot="${person.ledamot_id}"] [data-testid="krock"]`)
  await expect(krock).toHaveCount(1)
  await expect(krock).toContainText('protokollet anger')
  await krock.getByTestId('valj-krock').check()
  const formular = page.getByTestId('bekrafta-krockar-formular')
  await formular.getByTestId('felet-i-protokollet').check()
  await formular.getByTestId('krock-motivering').fill('Partilös enligt beslut i fullmäktige.')
  await formular.getByTestId('bekrafta-krockar').click()
  await expect(page.getByTestId('krockar-bekraftade')).toContainText('1 krock är bekräftad')
  await expect(krock).toHaveCount(0)

  // Utgivaren publicerar rättelsen, och protokollet är märkt med felaktigheter.
  await request.post(`${api}/api/auth/test/utgivare`)
  const rattelse = (await (await request.get(`${api}/api/rattelser?status=utkast`)).json()).find(
    (r: { namn: string; sammantrade: { id: number } }) => r.namn === person.namn && r.sammantrade.id === sammantrade.id,
  )
  await request.post(`${api}/api/rattelser/${rattelse.id}/granskning`)
  await request.post(`${api}/api/rattelser/${rattelse.id}/publicering`)
  await page.request.post('/api/auth/logga-ut')
  await page.goto(`/politik/sammantraden/${sammantrade.id}`)
  await expect(page.getByTestId('felaktigheter')).toContainText('Innehåller felaktigheter')

  for (const [url, motivering] of [
    [`${api}/api/rattelser/${rattelse.id}/aterkallelse`, 'Test.'],
    [`${api}/api/partitillhorighet/${period.id}/aterkallelse`, 'Test.'],
  ]) {
    expect((await request.post(url, { data: { motivering } })).ok()).toBeTruthy()
  }
})

// Söm 2 (#328): en publicerad rättelse och en publicerad period med olika parti. Rättelsen gäller överallt, och raden i
// krocklistan länkar till båda, kan inte bekräftas och försvinner när rättelsen återkallas.
test('en rättelse som skiljer sig från perioden visas i krocklistan med länk till båda', async ({ page, request }) => {
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const narvaro = (await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()).narvaro
  const person = narvaro.find(
    (p: { parti: string | null; ledamot_id: number | null; kategori: string; parti_harlett?: unknown }) =>
      p.parti && p.parti !== '-' && p.ledamot_id && p.kategori === 'beslutande' && !p.parti_harlett,
  )
  await request.post(`${api}/api/auth/test/redaktor`)
  const period = await (await request.post(`${api}/api/partitillhorighet`, {
    data: { ledamot_id: person.ledamot_id, parti: person.parti, fran: '2026-03-23', till: '2026-03-23', motivering: 'Prov.' },
  })).json()
  const rattelse = await (await request.post(`${api}/api/rattelser`, {
    data: {
      sammantrade_id: sammantrade.id, objekt: 'narvaro', namn: person.namn, falt: 'parti', nytt: '-',
      motivering: 'Prov.', felet_i: 'inlasningen',
    },
  })).json()
  await request.post(`${api}/api/auth/test/utgivare`)
  for (const url of [`partitillhorighet/${period.id}`, `rattelser/${rattelse.id}`]) {
    expect((await request.post(`${api}/api/${url}/granskning`)).ok()).toBeTruthy()
    expect((await request.post(`${api}/api/${url}/publicering`)).ok()).toBeTruthy()
  }

  // Sammanträdets sida och ledamotens sida visar rättelsens parti.
  await page.goto(`/politik/sammantraden/${sammantrade.id}`)
  const rad = page.getByTestId('person').filter({ hasText: person.namn }).first()
  await expect(rad.getByTestId('parti')).toHaveAttribute('data-parti', '-')
  const sida = await (await request.get(`${api}/api/ledamoter/${person.ledamot_id}`)).json()
  expect(
    sida.sammantraden.find((x: { sammantrade: { id: number } }) => x.sammantrade.id === sammantrade.id).parti,
  ).toBe('-')

  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/partitillhorighet')
  const krock = page.locator(`[data-testid="rattelsekrock"][data-rattelse="${rattelse.id}"]`)
  await expect(krock).toContainText('rättelsen anger')
  await expect(krock.getByRole('checkbox')).toHaveCount(0)
  await krock.getByTestId('till-perioden').click()
  await expect(page.locator(`#period-${period.id}`)).toBeInViewport()
  await krock.getByTestId('till-rattelsen').click()
  await expect(page).toHaveURL(new RegExp(`/redaktion/rattelser#rattelse-${rattelse.id}$`))
  await expect(page.locator(`#rattelse-${rattelse.id}`)).toBeInViewport()

  // När rättelsen återkallas är det ingen krock längre.
  await request.post(`${api}/api/auth/test/utgivare`)
  expect((await request.post(`${api}/api/rattelser/${rattelse.id}/aterkallelse`, { data: { motivering: 'Test.' } })).ok()).toBeTruthy()
  await page.goto('/redaktion/partitillhorighet')
  await expect(page.locator(`#period-${period.id}`)).toBeVisible()
  await expect(page.getByTestId('krocklista')).not.toContainText('Hämtar krockar')
  await expect(krock).toHaveCount(0)
  expect((await request.post(`${api}/api/partitillhorighet/${period.id}/aterkallelse`, { data: { motivering: 'Test.' } })).ok()).toBeTruthy()
})

// Söm 2 (#202): en granskad period som är en dubblett kasseras av en utgivare med motivering. Den syns i
// historiken men inte bland de väntande, och en ny period för samma tid går att registrera igen.
test('en utgivare kasserar en granskad period', async ({ page, request }) => {
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const narvaro = (await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()).narvaro
  const person = narvaro.find((p: { ledamot_id: number | null; kategori: string }) => p.ledamot_id && p.kategori === 'beslutande')
  const data = { ledamot_id: person.ledamot_id, parti: 'SD', fran: '2019-01-01', till: '2019-12-31', motivering: 'Prov.' }
  await request.post(`${api}/api/auth/test/redaktor`)
  const period = await (await request.post(`${api}/api/partitillhorighet`, { data })).json()
  await request.post(`${api}/api/auth/test/utgivare`)
  expect((await request.post(`${api}/api/partitillhorighet/${period.id}/granskning`)).ok()).toBeTruthy()
  // Samma period kan inte registreras igen medan den första väntar.
  await request.post(`${api}/api/auth/test/redaktor`)
  const dubblett = await request.post(`${api}/api/partitillhorighet`, { data })
  expect(dubblett.status()).toBe(409)
  expect((await dubblett.json()).detail).toBe('Det finns redan ett granskat förslag: SD, 2019-01-01–2019-12-31')

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/partitillhorighet')
  const granskad = page.locator(`[data-testid="perioder-granskad"] [data-testid="period"][data-id="${period.id}"]`)
  await expect(granskad.getByTestId('publicera')).toBeVisible()
  await granskad.getByTestId('kassera').click()
  // Motiveringen krävs.
  await granskad.getByTestId('spara-kassering').click()
  await expect(granskad.getByTestId('kassera-formular')).toBeVisible()
  await granskad.getByTestId('kassera-motivering').fill('Registrerad två gånger.')
  await granskad.getByTestId('spara-kassering').click()

  await expect(page.getByTestId('perioder-granskad').locator(`[data-id="${period.id}"]`)).toHaveCount(0)
  const kasserad = page.locator(`[data-testid="perioder-aterkallad"] [data-testid="period"][data-id="${period.id}"]`)
  await expect(kasserad).toContainText('Kasserad')
  await expect(kasserad.getByTestId('aterkallelse')).toContainText('Registrerad två gånger.')
  await expect(kasserad.getByTestId('aterkallelse')).toContainText('test-utgivare@kommunkollen.test')

  // Den kasserade perioden hindrar inte en ny. Den nya kasseras via API:t så att följande tester inte påverkas.
  await request.post(`${api}/api/auth/test/redaktor`)
  const ny = await request.post(`${api}/api/partitillhorighet`, { data })
  expect(ny.status()).toBe(201)
  await request.post(`${api}/api/auth/test/utgivare`)
  const kassering = await request.post(`${api}/api/partitillhorighet/${(await ny.json()).id}/kassering`, {
    data: { motivering: 'Test.' },
  })
  expect(kassering.ok()).toBeTruthy()
})
