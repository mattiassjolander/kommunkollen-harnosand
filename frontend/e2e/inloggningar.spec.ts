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
  await expect(nav.getByText('Konton')).toBeVisible()

  // Nyast först: utgivarens egen inloggning, därefter redaktörens.
  const inloggningar = page.getByTestId('inloggning')
  await expect(inloggningar.first()).toContainText('Test (utgivare)')
  await expect(inloggningar.first().getByTestId('metod')).toHaveText('Test')
  await expect(inloggningar.filter({ hasText: 'Test (redaktor)' }).first()).toContainText('läsare, redaktör')

  const konto = page.getByTestId('konto').filter({ hasText: 'Test (redaktor)' })
  await expect(konto).toHaveCount(1)
  await expect(konto.locator('code')).toHaveText(/^[0-9a-f]{12}$/)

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
