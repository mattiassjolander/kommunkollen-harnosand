import { expect, test } from '@playwright/test'

// Navigeringen (#146): undervyer i vänsternavigeringen, Redaktion som egen huvudvy,
// fast sidospalt och meny på smal skärm.

test('läsaren byter undervy i Politik och beslut och ser vyns namn som rubrik', async ({ page }) => {
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  // Undervyerna syns först när man är i huvudvyn, och Redaktion syns inte för läsaren.
  await expect(nav.getByRole('link', { name: 'Statistik' })).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Redaktion' })).toHaveCount(0)

  await nav.getByRole('link', { name: 'Politik och beslut' }).click()
  await expect(page).toHaveURL(/\/politik$/)
  await expect(nav.getByRole('button', { name: 'Undervyer till Politik och beslut' })).toHaveAttribute(
    'aria-expanded',
    'true',
  )
  await expect(nav.getByRole('link', { name: 'Sammanträden' })).toHaveAttribute('aria-current', 'page')

  await nav.getByRole('link', { name: 'Statistik' }).click()
  await expect(page).toHaveURL(/\/politik\/statistik$/)
  await expect(page.getByRole('heading', { name: 'Statistik', level: 1 })).toBeVisible()
  await expect(page.getByTestId('brodsmula')).toHaveText('Politik och beslut ›')
  await expect(nav.getByRole('link', { name: 'Statistik' })).toHaveAttribute('aria-current', 'page')
  await expect(page).toHaveTitle('Statistik · Politik och beslut · Kommunkollen Härnösand')

  // Brödsmulan leder tillbaka till huvudvyns första undervy.
  await page.getByTestId('brodsmula').getByRole('link', { name: 'Politik och beslut' }).click()
  await expect(page.getByRole('heading', { name: 'Sammanträden', level: 1 })).toBeVisible()

  // Ekonomi fungerar likadant.
  await nav.getByRole('link', { name: 'Ekonomi', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Nyckeltal', level: 1 })).toBeVisible()
  await nav.getByRole('link', { name: 'Budget och utfall' }).click()
  await expect(page.getByRole('heading', { name: 'Budget och utfall', level: 1 })).toBeVisible()
  await expect(page.getByTestId('brodsmula')).toHaveText('Ekonomi ›')
})

test('menyn har grupper med pilar som fäller ut utan att byta sida (#160)', async ({ page }) => {
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  const huvudvyer = nav.locator(':scope > ul > li > .rad > .navlank')
  await expect(huvudvyer).toHaveText([
    'Översikt',
    'Ekonomi',
    'Politik och beslut',
    'Kommunen i jämförelse',
    'Om Kommunkollen',
  ])

  // Pilen fäller ut gruppen utan att byta sida.
  const pil = nav.getByRole('button', { name: 'Undervyer till Politik och beslut' })
  await expect(pil).toHaveAttribute('aria-expanded', 'false')
  await expect(pil).toHaveText('▸')
  await expect(nav.getByRole('link', { name: 'Kalender' })).toHaveCount(0)
  await pil.click()
  await expect(page).toHaveURL(/\/$/)
  await expect(pil).toHaveAttribute('aria-expanded', 'true')
  await expect(pil).toHaveText('▾')
  const politik = nav.getByRole('list', { name: 'Politik och beslut' })
  await expect(politik.getByRole('link')).toHaveText([
    'Sammanträden',
    'Kommande ärenden',
    'Kalender',
    'Nyheter från kommunen',
    'Ledamöter',
    'Sammansättning',
    'Budgetförslag',
    'Styrande dokument',
    'Detaljplaner',
    'Revision',
    'Statistik',
    'Topplistor',
    'Voteringar',
    'Avvikelser',
  ])
  for (const rubrik of ['Sammanträden', 'Förtroendevalda', 'Dokument', 'Uppföljning']) {
    await expect(politik.locator('.grupp', { hasText: rubrik })).toBeVisible()
  }
  await expect(nav.getByRole('link', { name: 'Att anmäla' })).toHaveCount(0)

  // Med tangentbordet: Enter på pilen fäller in gruppen igen.
  await pil.focus()
  await page.keyboard.press('Enter')
  await expect(pil).toHaveAttribute('aria-expanded', 'false')
  await expect(nav.getByRole('link', { name: 'Kalender' })).toHaveCount(0)

  // Gruppen man är i är alltid utfälld.
  await page.goto('/ekonomi/floden')
  const ekonomi = nav.getByRole('button', { name: 'Undervyer till Ekonomi' })
  await expect(ekonomi).toHaveAttribute('aria-expanded', 'true')
  await expect(ekonomi).toBeDisabled() // aria-disabled: pilen kan inte fälla in den
  await expect(nav.getByRole('link', { name: 'Ekonomiska flöden' })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByTestId('brodsmula')).toHaveText('Ekonomi ›')

  // Kommunen i jämförelse leder till Rankningar, och Undersökningar hör till samma grupp.
  await nav.getByRole('link', { name: 'Kommunen i jämförelse' }).click()
  await expect(page).toHaveURL(/\/rankningar$/)
  await nav.getByRole('link', { name: 'Undersökningar' }).click()
  await expect(page.getByTestId('brodsmula')).toHaveText('Kommunen i jämförelse ›')
  await expect(page).toHaveTitle('Undersökningar · Kommunen i jämförelse · Kommunkollen Härnösand')

  // Den diskreta raden Om Kommunkollen leder till Om-sidan, och Datakällor står i samma grupp (#197).
  await nav.getByRole('link', { name: 'Om Kommunkollen' }).click()
  await expect(page).toHaveURL(/\/om$/)
  await nav.getByRole('link', { name: 'Datakällor' }).click()
  await expect(nav.getByRole('link', { name: 'Datakällor' })).toHaveAttribute('aria-current', 'page')
})

test('flyttade vyer har nya adresser och de gamla styrs om (#160)', async ({ page }) => {
  for (const [gammal, ny, rubrik] of [
    ['/floden', '/ekonomi/floden', 'Ekonomiska flöden'],
    ['/kommande', '/politik/kommande', 'Kommande ärenden'],
    ['/kalender', '/politik/kalender', 'Kalender'],
  ]) {
    await page.goto(gammal)
    await expect(page).toHaveURL(new RegExp(`${ny}$`))
    await expect(page.getByRole('heading', { name: rubrik, level: 1 })).toBeVisible()
  }
  // Frågan följer med.
  await page.goto('/kalender?organ=KF')
  await expect(page).toHaveURL(/\/politik\/kalender\?organ=KF$/)
})

test('logotypen och användarrutan syns längst ner även efter skrollning', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 700 })
  await page.goto('/politik/statistik')
  await expect(page.getByRole('heading', { name: 'Statistik', level: 1 })).toBeVisible()
  await page.mouse.wheel(0, 5000)
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  const ruta = page.getByTestId('anvandare')
  await expect(ruta).toBeInViewport()
  const box = await ruta.boundingBox()
  expect(box!.y + box!.height).toBeLessThanOrEqual(700)
  expect(box!.y + box!.height).toBeGreaterThan(600)
})

test('utgivaren öppnar Redaktion › Rättelser, och gamla adresser styrs om', async ({ page }) => {
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await nav.getByRole('link', { name: 'Redaktion' }).click()
  await expect(page).toHaveURL(/\/redaktion\/rattelser$/)
  await expect(page.getByRole('heading', { name: 'Rättelser', level: 1 })).toBeVisible()
  await expect(page.getByTestId('brodsmula')).toHaveText('Redaktion ›')
  // Utgivaren ser inte redaktörens verktyg för kopplingar och sammanträdesplaner.
  await expect(nav.getByRole('link', { name: /^Kopplingar/ })).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Budgetutkast' })).toBeVisible()
  await expect(nav.getByText('Granska')).toBeVisible()
  await expect(nav.getByText('Registrera')).toBeVisible()

  await page.goto('/politik/partitillhorighet')
  await expect(page).toHaveURL(/\/redaktion\/partitillhorighet$/)
  await expect(page.getByRole('heading', { name: 'Partitillhörighet', level: 1 })).toBeVisible()
})

test('på smal skärm öppnas navigeringen med en menyknapp', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto('/politik')
  const knapp = page.getByTestId('menyknapp')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await expect(knapp).toHaveAttribute('aria-expanded', 'false')
  await expect(nav).toBeHidden()

  await knapp.click()
  await expect(knapp).toHaveAttribute('aria-expanded', 'true')
  await expect(nav).toBeVisible()
  await expect(page.getByTestId('anvandare')).toBeInViewport()

  // Esc stänger menyn och lämnar fokus på knappen.
  await page.keyboard.press('Escape')
  await expect(nav).toBeHidden()
  await expect(knapp).toBeFocused()

  // Ett val stänger menyn.
  await knapp.click()
  await nav.getByRole('link', { name: 'Ledamöter' }).click()
  await expect(page).toHaveURL(/\/politik\/ledamoter$/)
  await expect(nav).toBeHidden()
  await expect(page.getByRole('heading', { name: 'Ledamöter', level: 1 })).toBeVisible()
})

function luminans(rgb: string): number {
  const [r, g, b] = rgb.match(/\d+(\.\d+)?/g)!.slice(0, 3).map((v) => {
    const c = Number(v) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function kontrast(a: string, b: string): number {
  const [l1, l2] = [luminans(a), luminans(b)].sort((x, y) => y - x)
  return (l1 + 0.05) / (l2 + 0.05)
}

for (const lage of ['light', 'dark'] as const) {
  test(`den valda vyn har en kantlinje i accenten som klarar 3:1 mot navigeringen, ${lage === 'light' ? 'ljust' : 'mörkt'} läge (#260)`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: lage })
    const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
    // En huvudvy utan undervyer (Översikt) och en undervy (Sammanträden).
    for (const [adress, namn] of [
      ['/', 'Översikt'],
      ['/politik', 'Sammanträden'],
    ]) {
      await page.goto(adress)
      const lank = nav.getByRole('link', { name: namn, exact: true })
      await expect(lank).toHaveAttribute('aria-current', 'page')
      const { skugga, accent, navigering } = await lank.evaluate((el) => {
        const s = getComputedStyle(el)
        return {
          skugga: s.boxShadow,
          accent: s.color,
          navigering: getComputedStyle(document.querySelector('.nav')!).backgroundColor,
        }
      })
      expect(skugga, namn).toBe(`${accent} 3px 0px 0px 0px inset`)
      expect(kontrast(accent, navigering), namn).toBeGreaterThanOrEqual(3)
    }
  })
}
