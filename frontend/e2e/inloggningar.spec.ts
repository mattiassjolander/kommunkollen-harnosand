import { expect, test } from '@playwright/test'

// Söm 2 (#227): en testinloggning skrivs i inloggningsloggen med metoden Test, och utgivaren ser posten under
// Redaktion › Inloggningar. Loggen har inga e-postadresser.
test('utgivaren ser testinloggningen i inloggningsloggen', async ({ page }) => {
  await page.request.post('/api/auth/test/redaktor')
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await nav.getByRole('link', { name: 'Redaktion' }).click()
  await nav.getByRole('link', { name: 'Inloggningar' }).click()
  await expect(page).toHaveURL(/\/redaktion\/inloggningar$/)
  await expect(page.getByRole('heading', { name: 'Inloggningar', level: 1 })).toBeVisible()
  await expect(nav.getByText('Konfiguration')).toBeVisible()

  // Nyast först: utgivarens egen inloggning, därefter redaktörens.
  const inloggningar = page.getByTestId('inloggning')
  await expect(inloggningar.first()).toContainText('Test (utgivare)')
  await expect(inloggningar.first().getByTestId('metod')).toHaveText('Test')
  await expect(inloggningar.filter({ hasText: 'Test (redaktor)' }).first()).toContainText('läsare, redaktör')

  // Exakt namn: Test (redaktor+utgivare) kan också finnas i loggen.
  // Kontona står nyast först. Utan SESSION_SECRET får ett testkonto en ny kod när servern startas om, så med en
  // e2e-databas från en tidigare körning kan samma namn stå på flera rader. Den översta är den här körningens.
  const rad = (namn: string) =>
    page.getByTestId('konto').filter({ has: page.getByRole('rowheader', { name: namn, exact: true }) }).first()
  await expect(rad('Test (redaktor)').locator('code')).toHaveText(/^[0-9a-f]{12}$/)
  // Varje rad har sin egen kod: samma kod på två rader vore samma konto två gånger.
  const koder = await page.getByTestId('konto').locator('code').allTextContents()
  expect(new Set(koder).size).toBe(koder.length)
  // Senast aktiv (#270): utgivaren har anropat API:t, så kontot har en tid.
  await expect(rad('Test (utgivare)').getByTestId('senast-aktiv')).toHaveText(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)

  await expect(page.getByRole('heading', { name: 'Nekade försök per dag' })).toBeVisible()
  await expect(page.locator('main')).not.toContainText('@')
})

test('inloggningarna är dolda för alla utom utgivare, i navigeringen, på sidan och i API:t', async ({ page }) => {
  for (const roll of [null, 'lasare', 'redaktor']) {
    await page.request.post('/api/auth/logga-ut')
    if (roll) await page.request.post(`/api/auth/test/${roll}`)
    await page.goto('/redaktion/inloggningar')
    await expect(page.getByTestId('ej-behorig')).toBeVisible()
    await expect(page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Inloggningar' }))
      .toHaveCount(0)
    await expect(page.getByTestId('inloggning')).toHaveCount(0)
    expect((await page.request.get('/api/inloggningar')).status()).toBe(roll ? 403 : 401)
  }
})
