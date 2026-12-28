import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import AxeBuilder from '@axe-core/playwright'
import { devices, expect, test, type BrowserContext, type Page } from '@playwright/test'
import { WCAG } from './wcag'

// Kommunkollen som app i mobilen (#375): rutan på Översikten, instruktionen på Mitt konto och service workern, som
// aldrig får spara något innehåll. Manifestet, cachehuvudena och CSP:n testas mot nginx i e2e-nginx/app.spec.ts.

const NYCKEL = 'kommunkollen-appruta'
const { viewport, userAgent, isMobile, hasTouch, deviceScaleFactor } = devices['Pixel 7']
const MOBIL = { viewport, userAgent, isMobile, hasTouch, deviceScaleFactor }

async function loggaIn(page: Page, roll = 'lasare') {
  expect((await page.request.post(`/api/auth/test/${roll}`)).ok()).toBeTruthy()
}

/** Playwright kan inte köra sidan i ett eget appfönster. Därför svarar sidan som i den installerade appen. */
async function somApp(mal: Page | BrowserContext) {
  await mal.addInitScript(() => {
    const fraga = window.matchMedia.bind(window)
    window.matchMedia = (q: string) => (q === '(display-mode: standalone)' ? fraga('all') : fraga(q))
  })
}

async function granska(page: Page) {
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`), lage).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })
}

test.describe('på mobil', () => {
  test.use(MOBIL)

  test('rutan visas för inloggade, leder till instruktionen och förblir stängd', async ({ page }) => {
    await loggaIn(page)
    await page.goto('/')
    const ruta = page.getByRole('region', { name: 'Kommunkollen som app' })
    await expect(ruta).toBeVisible()
    // Överst på sidan, före bilden och rubriken.
    expect((await ruta.boundingBox())!.y).toBeLessThan((await page.locator('.platsbild').boundingBox())!.y)
    for (const mal of [ruta.getByRole('link'), ruta.getByRole('button')]) {
      const matt = (await mal.boundingBox())!
      expect(matt.height).toBeGreaterThanOrEqual(44)
      expect(matt.width).toBeGreaterThanOrEqual(44)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
    await granska(page)

    await ruta.getByRole('link', { name: 'Så gör du' }).click()
    await expect(page).toHaveURL(/\/konto#konto-app$/)
    await expect(page.locator('#konto-app')).toBeFocused()
    await expect(page.locator('#konto-app')).toBeInViewport()
    expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([])

    // Stängs med tangentbordet. Fokus försvinner inte, och valet finns kvar efter omladdning.
    await page.goto('/')
    await ruta.getByRole('button', { name: 'Stäng rutan om appen' }).focus()
    await page.keyboard.press('Enter')
    await expect(ruta).toHaveCount(0)
    await expect(page.locator('#innehall')).toBeFocused()
    expect(await page.evaluate((n) => ({ alla: Object.keys(localStorage), varde: localStorage.getItem(n) }), NYCKEL)).toEqual({
      alla: [NYCKEL],
      varde: 'stangd',
    })
    await page.reload()
    await expect(page.getByTestId('oversikt-kommande')).toBeVisible()
    await expect(ruta).toHaveCount(0)
  })

  test('rutan visas inte utan inloggning', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('oversikt-kommande')).toBeVisible()
    await expect(page.getByTestId('appruta')).toHaveCount(0)
  })

  test('rutan visas inte i den installerade appen, och Mitt konto säger att den används', async ({ page }) => {
    await somApp(page)
    await loggaIn(page)
    await page.goto('/')
    await expect(page.getByTestId('oversikt-kommande')).toBeVisible()
    await expect(page.getByTestId('appruta')).toHaveCount(0)
    await page.goto('/konto')
    await expect(page.getByTestId('app-installerad')).toBeVisible()
  })

  test('rutan visas inte på iPhone när sidan är öppnad från hemskärmen', async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(navigator, 'standalone', { value: true }))
    await loggaIn(page)
    await page.goto('/')
    await expect(page.getByTestId('oversikt-kommande')).toBeVisible()
    await expect(page.getByTestId('appruta')).toHaveCount(0)
  })

  test('en app som har legat öppen länge laddas om vid nästa byte av vy', async ({ page }) => {
    await page.clock.install()
    await somApp(page)
    await page.goto('/om')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    const marke = () => page.evaluate(() => (window as unknown as { kvar?: boolean }).kvar)
    await page.evaluate(() => ((window as unknown as { kvar: boolean }).kvar = true))
    const till = async (namn: string) => {
      await page.getByTestId('menyknapp').click()
      await page.getByTestId('lankrad').getByRole('link', { name: namn }).click()
    }
    await till('Integritet')
    await expect(page).toHaveURL(/\/integritet$/)
    expect(await marke()).toBe(true)
    await page.clock.fastForward('05:00:00')
    await till('Tillgänglighet')
    await expect(page).toHaveURL(/\/tillganglighet$/)
    await expect.poll(marke).toBeUndefined()
  })
})

test('rutan visas inte på dator', async ({ page }) => {
  await loggaIn(page)
  await page.setViewportSize({ width: 600, height: 800 })
  await page.goto('/')
  await expect(page.getByTestId('oversikt-kommande')).toBeVisible()
  await expect(page.getByTestId('appruta')).toHaveCount(0)
})

test('instruktionen står alltid på Mitt konto, och knappen bara med en installationsfråga', async ({ page }) => {
  await loggaIn(page)
  await page.goto('/konto')
  const del = page.getByRole('region', { name: 'Kommunkollen som app' })
  await expect(del.getByRole('heading', { level: 3 })).toHaveText(['iPhone', 'Android'])
  await expect(del.getByRole('listitem').filter({ hasText: 'Lägg till på hemskärmen' })).toBeVisible()
  await expect(del.getByRole('listitem').filter({ hasText: 'Lägg till på startskärmen' })).toBeVisible()
  const knapp = del.getByRole('button', { name: 'Installera appen' })
  await expect(knapp).toHaveCount(0)

  // Webbläsaren säger att den kan installera. Playwright får ingen sådan händelse, så testet skickar den.
  await page.evaluate(() => {
    const e = new Event('beforeinstallprompt', { cancelable: true })
    Object.assign(e, {
      prompt: async () => void (document.documentElement.dataset.fraga = 'öppnad'),
      userChoice: Promise.resolve({ outcome: 'dismissed' }),
    })
    window.dispatchEvent(e)
  })
  await expect(knapp).toBeVisible()
  expect((await knapp.boundingBox())!.height).toBeGreaterThanOrEqual(44)
  await granska(page)
  await knapp.click()
  await expect(page.locator('html')).toHaveAttribute('data-fraga', 'öppnad')
  await expect(knapp).toHaveCount(0)
  await expect(page.locator('#konto-app')).toBeFocused()
})

// Service workern -----------------------------------------------------------------------------------------------

const fil = (namn: string) =>
  readFileSync(fileURLToPath(new URL(`../public/${namn}`, import.meta.url)), 'utf8').replace(/\r\n/g, '\n')

test('VERSION i sw.js följer filerna som sparas', () => {
  const version = createHash('sha256').update(fil('utan-internet.html') + fil('tema.js') + fil('fristaende.css')).digest('hex').slice(0, 12)
  expect(fil('sw.js'), `Ändra VERSION i public/sw.js till ${version}`).toContain(`const VERSION = '${version}'`)
})

/** Allt som ligger i Cache Storage, som sökvägar. */
const sparat = (page: Page) =>
  page.evaluate(async () => {
    const ut: string[] = []
    for (const namn of await caches.keys())
      for (const r of await (await caches.open(namn)).keys()) ut.push(new URL(r.url).pathname + new URL(r.url).search)
    return ut.sort()
  })

test.describe('service workern', () => {
  test.use({ serviceWorkers: 'allow' })

  test('registreras inte hos den som bara besöker webbplatsen', async ({ page }) => {
    await loggaIn(page)
    for (const adress of ['/', '/politik', '/konto']) {
      await page.goto(adress)
      await page.waitForLoadState('networkidle')
    }
    expect(await page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length)).toBe(0)
    expect(await sparat(page)).toEqual([])
  })

  test('sparar bara sidan om att internet saknas och visar den utan uppkoppling', async ({ page, context }) => {
    // Sammanträdena i kalendern behövs, så att det finns innehåll som inte får sparas.
    test.setTimeout(180_000)
    await loggaIn(page, 'redaktor')
    expect((await page.request.post('/api/insamlingar?kalla=harnosand-sammantradesplaner')).ok()).toBeTruthy()
    await page.request.post('/api/auth/logga-ut')
    await somApp(context)
    await loggaIn(page)
    await page.goto('/')
    await page.evaluate(() => navigator.serviceWorker.ready)
    await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true)

    // Appen används: sidor med innehåll, API-svar, ett dokument, en sökning och en kalenderfil.
    const sammantraden = (await (await page.request.get('/api/kalender')).json()).handelser as { id: number }[]
    expect(sammantraden.length).toBeGreaterThan(0)
    for (const adress of ['/', '/politik', `/politik/sammantraden/${sammantraden[0].id}`, '/ekonomi', '/sok?q=budget', '/konto']) {
      const svar = await page.goto(adress)
      expect(svar!.fromServiceWorker(), adress).toBe(true)
      await page.waitForLoadState('networkidle')
    }
    const status = await page.evaluate(
      (adresser) => Promise.all(adresser.map(async (a) => (await fetch(a)).status)),
      ['/api/status', '/api/kalender', `/kalender/sammantraden/${sammantraden[0].id}.ics`, '/delning.png'],
    )
    expect(status).toEqual([200, 200, 200, 200])
    expect(await sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
    // Ingen annan lagring heller: varken lokal lagring, databaser eller sessionslagring. vue-router skriver ett tomt
    // objekt i sessionslagringen. Med scrollBehavior i routern skulle det innehålla adresser, även sökord.
    expect(
      await page.evaluate(async () => ({
        lokal: Object.keys(localStorage),
        databaser: (await indexedDB.databases()).length,
        session: Object.entries(sessionStorage).filter(([, varde]) => varde !== '{}'),
      })),
    ).toEqual({ lokal: [], databaser: 0, session: [] })
    // Läsarens val av mörkt läge gäller också utan internet.
    await page.evaluate(() => localStorage.setItem('kommunkollen-tema', 'morkt'))

    await context.setOffline(true)
    for (const adress of ['/', '/politik', '/en-sida-som-inte-har-besokts']) {
      await page.goto(adress)
      await expect(page.getByRole('heading', { name: 'Internet saknas', level: 1 })).toBeVisible()
      await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    }
    await page.goto('/ekonomi')
    const knapp = page.getByRole('link', { name: 'Försök igen' })
    expect((await knapp.boundingBox())!.height).toBeGreaterThanOrEqual(44)
    await page.evaluate(() => delete document.documentElement.dataset.theme)
    await granska(page)
    // API:t svarar aldrig ur något sparat.
    expect(await page.evaluate(() => fetch('/api/status').then(() => 'svar', () => 'fel'))).toBe('fel')

    // Med internet igen kommer läsaren till sidan den ville till.
    await context.setOffline(false)
    await knapp.click()
    await expect(page).toHaveURL(/\/ekonomi$/)
    await expect(page.getByRole('heading', { level: 1 })).not.toHaveText('Internet saknas')
    expect(await sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
  })

  test('byte av vy utan internet visar sidan om att internet saknas', async ({ page, context }) => {
    await somApp(context)
    await page.goto('/om')
    await page.evaluate(() => navigator.serviceWorker.ready)
    await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true)
    await context.setOffline(true)
    await page.getByRole('link', { name: 'Integritet' }).first().click()
    await expect(page).toHaveURL(/\/integritet$/)
    await expect(page.getByRole('heading', { name: 'Internet saknas' })).toBeVisible()
  })

  test('en ny service worker tar över och tar bort den gamla cachen', async ({ page, context }) => {
    await somApp(context)
    await page.goto('/om')
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready
      await (await caches.open('kommunkollen-utan-internet-gammal')).put('/gammal', new Response('x'))
    })
    // Samma skript med en annan adress är en ny service worker för webbläsaren.
    await page.evaluate(() => navigator.serviceWorker.register('/sw.js?ny'))
    await expect.poll(() => sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
    await expect
      .poll(() => page.evaluate(() => navigator.serviceWorker.controller?.scriptURL.endsWith('/sw.js?ny')))
      .toBe(true)
  })
})
