import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'

const api = `http://127.0.0.1:${API_PORT}`

test.beforeAll(async ({ request }) => {
  test.setTimeout(180_000)
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=harnosand-protokoll-kf`)).ok()).toBeTruthy()
})

test('en rättelse från utkast till publicerad, sedd som läsare', async ({ page }) => {
  // Redaktören rättar beslutet i den första behandlingen vid KF 2026-03-23.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-03-23"]').getByRole('rowheader').getByRole('link').click()
  await page.getByTestId('behandling').first().getByRole('link').first().click()
  await expect(page).toHaveURL(/\/paragraf\/\d+$/)
  const tolkat = (await page.getByTestId('beslut').textContent())?.trim()
  const adress = page.url()

  const formular = page.getByTestId('rattelseformular')
  await formular.getByTestId('rattelse-uppgift').selectOption('beslut')
  await formular.getByTestId('rattelse-varde').fill('Kommunfullmäktige godkänner dagordningen med ändringar.')
  await formular.getByTestId('rattelse-motivering').fill('Beslutet på sidan 3.')
  // Var felet finns är obligatoriskt (#74).
  await formular.getByTestId('spara-rattelse').click()
  await expect(formular.getByTestId('rattelse-sparad')).toHaveCount(0)
  await formular.getByTestId('felet-i-protokollet').check()
  await formular.getByTestId('spara-rattelse').click()
  await expect(formular.getByTestId('rattelse-sparad')).toBeVisible()

  // Utkastet syns inte för läsaren.
  await page.request.post('/api/auth/logga-ut')
  await page.goto(adress)
  await expect(page.getByTestId('beslut')).toHaveText(tolkat ?? '')
  await expect(page.getByTestId('ratta')).toHaveCount(0)

  // Utgivaren granskar och publicerar.
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Redaktion' }).click()
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Rättelser' }).click()
  const utkast = page.getByTestId('rattelser-utkast').getByTestId('rattelse').first()
  await expect(utkast.getByTestId('nytt')).toHaveText('Kommunfullmäktige godkänner dagordningen med ändringar.')
  await expect(utkast.getByTestId('felet-i')).toHaveText('I protokollet')
  await utkast.getByTestId('granska').click()
  const granskad = page.getByTestId('rattelser-granskad').getByTestId('rattelse').first()
  await granskad.getByTestId('publicera').click()
  await expect(page.getByTestId('rattelser-publicerad').getByTestId('rattelse')).toHaveCount(1)

  // Läsaren ser den rättade uppgiften med markering och vad tolkningen sa.
  await page.request.post('/api/auth/logga-ut')
  await page.goto(adress)
  await expect(page.getByTestId('beslut')).toHaveText('Kommunfullmäktige godkänner dagordningen med ändringar.')
  const markering = page.locator('[data-testid="rattad"][data-falt="beslut"]')
  await expect(markering).toContainText('Rättad av redaktionen')
  await markering.locator('summary').click()
  await expect(markering.getByTestId('ursprungligt')).toHaveText(tolkat ?? '')
  await expect(markering).toContainText('Beslutet på sidan 3.')

  // Söm 2 (#74): protokollet är märkt och rättelsen syns i listan över felaktigheter.
  await page.goto('/politik?organ=KF')
  const rad = page.locator('[data-testid="sammantrade"][data-datum="2026-03-23"]')
  await expect(rad.getByTestId('felaktigheter')).toHaveText(/Innehåller felaktigheter/)
  await expect(page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByTestId('felaktigheter')).toHaveCount(0)
  await rad.getByRole('rowheader').getByRole('link').click()
  await page.getByTestId('felaktigheter').click()
  await expect(page).toHaveURL(/\/politik\/avvikelser\?.*felet=protokollet/)
  const felaktighet = page.getByTestId('felaktighet')
  await expect(felaktighet).toHaveCount(1)
  await expect(felaktighet).toHaveAttribute('data-felet-i', 'protokollet')
  await expect(felaktighet).toContainText(`Protokollet: ${tolkat}`)
  await expect(felaktighet.getByTestId('rattat')).toHaveText('Kommunfullmäktige godkänner dagordningen med ändringar.')
  await expect(felaktighet).toContainText('Beslutet på sidan 3.')
  await page.getByTestId('filter-felet').selectOption('inlasningen')
  await expect(page.getByTestId('felaktighet')).toHaveCount(0)

  // Söm 3 (#74): redaktören ändrar den publicerade rättelsen till fel i inläsningen genom en ny version.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/rattelser')
  const publicerad = page.getByTestId('rattelser-publicerad').getByTestId('rattelse').first()
  await publicerad.getByTestId('ny-version').click()
  const version = publicerad.getByTestId('ny-version-formular')
  await expect(version.getByTestId('version-varde')).toHaveValue('Kommunfullmäktige godkänner dagordningen med ändringar.')
  await expect(version.getByTestId('felet-i-protokollet')).toBeChecked()
  await version.getByTestId('felet-i-inlasningen').check()
  await version.getByTestId('andring-motivering').fill('Beslutet står rätt i protokollet, tolkningen missade det.')
  await version.getByTestId('spara-andring').click()
  await expect(publicerad.getByTestId('version-vantar')).toBeVisible()

  // En annan person med rollen utgivare granskar och publicerar den nya versionen.
  await page.request.post('/api/auth/test/utgivare')
  await page.reload()
  const nyVersion = page.getByTestId('rattelser-utkast').getByTestId('rattelse').first()
  await expect(nyVersion.getByTestId('felet-i')).toHaveText('I inläsningen')
  await expect(nyVersion.getByTestId('tidigare-versioner')).toContainText('Ersätter (1)')
  await nyVersion.getByTestId('granska').click()
  await page.getByTestId('rattelser-granskad').getByTestId('rattelse').first().getByTestId('publicera').click()
  await expect(page.getByTestId('rattelser-ersatt').getByTestId('rattelse')).toHaveCount(1)
  await expect(page.getByTestId('rattelser-publicerad').getByTestId('felet-i')).toHaveText('I inläsningen')

  // Markeringen försvinner, och läsaren ser den gamla versionen i historiken.
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik?organ=KF')
  await expect(page.locator('[data-testid="sammantrade"][data-datum="2026-03-23"]').getByTestId('felaktigheter')).toHaveCount(0)
  await page.goto(adress)
  await markering.locator('summary').click()
  await expect(markering.getByTestId('tidigare-versioner')).toContainText('Beslutet på sidan 3.')
})

test('en redaktör som också är utgivare kan inte godkänna sin egen rättelse', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor+utgivare')
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-03-23"]').getByRole('rowheader').getByRole('link').click()
  await page.getByTestId('behandling').nth(1).getByRole('link').first().click()
  const formular = page.getByTestId('rattelseformular')
  await formular.getByTestId('rattelse-uppgift').selectOption('rubrik')
  await formular.getByTestId('rattelse-varde').fill('Rättad rubrik')
  await formular.getByTestId('rattelse-motivering').fill('Rubriken i protokollet.')
  await formular.getByTestId('felet-i-inlasningen').check()
  await formular.getByTestId('spara-rattelse').click()
  await formular.getByRole('link', { name: 'Till rättelserna' }).click()

  const egen = page.getByTestId('rattelser-utkast').getByTestId('rattelse').filter({ hasText: 'Rättad rubrik' })
  await expect(egen.getByTestId('egen')).toBeVisible()
  await expect(egen.getByTestId('granska')).toHaveCount(0)
  await egen.getByTestId('ta-bort').click()
  await expect(egen).toHaveCount(0)
  await page.request.post('/api/auth/logga-ut')
})

test('en redaktör rättar partiet i närvarolistan från sammanträdet', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik?organ=KF')
  await page.locator('[data-testid="sammantrade"][data-datum="2026-02-23"]').getByRole('rowheader').getByRole('link').click()
  await expect(page.getByTestId('narvaro')).toBeVisible()
  await expect(page.getByTestId('rattelseformular')).toHaveCount(0)

  await page.request.post('/api/auth/test/redaktor')
  await page.reload()
  const formular = page.getByTestId('rattelseformular')
  const forsta = await formular.getByTestId('rattelse-uppgift').locator('option').first().getAttribute('value')
  expect(forsta).toMatch(/^parti:/)
  await formular.getByTestId('rattelse-varde').fill('-')
  await formular.getByTestId('rattelse-motivering').fill('Närvarolistan på sidan 2.')
  await formular.getByTestId('felet-i-protokollet').check()
  await formular.getByTestId('spara-rattelse').click()
  await expect(formular.getByTestId('rattelse-sparad')).toBeVisible()
})

// Söm 2 (#204): en granskad rättelse som är en dubblett kasseras av en utgivare med motivering. Den syns i
// historiken men inte bland de väntande, och samma rättelse går att registrera igen.
test('en utgivare kasserar en granskad rättelse', async ({ page, request }) => {
  const sammantrade = (await (await request.get(`${api}/api/sammantraden?organ=KF`)).json()).find(
    (s: { datum: string }) => s.datum === '2026-03-23',
  )
  const { behandlingar } = await (await request.get(`${api}/api/sammantraden/${sammantrade.id}`)).json()
  const data = {
    sammantrade_id: sammantrade.id,
    objekt: 'behandling',
    paragraf: behandlingar[2].paragraf,
    falt: 'rubrik',
    nytt: 'Rubrik som ska kasseras',
    motivering: 'Prov.',
    felet_i: 'inlasningen',
  }
  await request.post(`${api}/api/auth/test/redaktor`)
  const rattelse = await (await request.post(`${api}/api/rattelser`, { data })).json()
  await request.post(`${api}/api/auth/test/utgivare`)
  expect((await request.post(`${api}/api/rattelser/${rattelse.id}/granskning`)).ok()).toBeTruthy()
  // Samma rättelse kan inte registreras igen medan den första väntar.
  await request.post(`${api}/api/auth/test/redaktor`)
  const dubblett = await request.post(`${api}/api/rattelser`, { data })
  expect(dubblett.status()).toBe(409)
  expect((await dubblett.json()).detail).toBe(
    `Det finns redan en granskad rättelse av uppgiften: Rubrik som ska kasseras (rättelse ${rattelse.id})`,
  )

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/rattelser')
  const granskad = page.locator(`[data-testid="rattelser-granskad"] [data-testid="rattelse"][data-id="${rattelse.id}"]`)
  await expect(granskad.getByTestId('publicera')).toBeVisible()
  await granskad.getByTestId('kassera').click()
  // Motiveringen krävs.
  await granskad.getByTestId('spara-kassering').click()
  await expect(granskad.getByTestId('kassera-formular')).toBeVisible()
  await granskad.getByTestId('kassera-motivering').fill('Registrerad två gånger.')
  await granskad.getByTestId('spara-kassering').click()

  await expect(page.getByTestId('rattelser-granskad').locator(`[data-id="${rattelse.id}"]`)).toHaveCount(0)
  const kasserad = page.locator(`[data-testid="rattelser-aterkallad"] [data-testid="rattelse"][data-id="${rattelse.id}"]`)
  await expect(kasserad).toContainText('Kasserad')
  await expect(kasserad.getByTestId('aterkallelse')).toContainText('Registrerad två gånger.')
  await expect(kasserad.getByTestId('aterkallelse')).toContainText('test-utgivare@kommunkollen.test')

  // Den kasserade rättelsen hindrar inte en ny. Den nya tas bort så att följande tester inte påverkas.
  await request.post(`${api}/api/auth/test/redaktor`)
  const ny = await request.post(`${api}/api/rattelser`, { data })
  expect(ny.status()).toBe(201)
  expect((await request.delete(`${api}/api/rattelser/${(await ny.json()).id}`)).ok()).toBeTruthy()
})
