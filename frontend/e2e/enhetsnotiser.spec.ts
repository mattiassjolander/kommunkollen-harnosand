import { createECDH, randomBytes } from 'node:crypto'
import AxeBuilder from '@axe-core/playwright'
import { devices, expect, test, type BrowserContext, type Page } from '@playwright/test'
import { WCAG } from './wcag'

// Notiser till enheten (#376) på Mitt konto. Webbläsaren i testet når ingen notistjänst, så PushManager är utbytt mot en
// som ger en påhittad adress hos en känd tjänst. API:t, service workern och databasen är på riktigt. Utskicket testas i
// backend/tests/test_enhetsnotiser.py. Testläsarens val och enheter nollställs före och efter varje test.

test.use({ serviceWorkers: 'allow' })

const NYCKLAR = {
  p256dh: createECDH('prime256v1').generateKeys().toString('base64url'),
  auth: randomBytes(16).toString('base64url'),
}

/** En notistjänst i sidan. Prenumerationen ligger i sessionStorage, så att den finns kvar när sidan laddas om. */
async function medNotistjanst(mal: Page | BrowserContext, svar: NotificationPermission = 'granted') {
  await mal.addInitScript(
    ({ nycklar, svar }) => {
      const LAGE = 'test-prenumeration'
      let fraga = 0
      Object.defineProperty(window, 'antalFragor', { get: () => fraga })
      Object.defineProperty(Notification, 'permission', {
        get: () => (sessionStorage.getItem(LAGE) ? 'granted' : 'default'),
      })
      Notification.requestPermission = async () => {
        fraga++
        return svar
      }
      const las = () => {
        const sparad = sessionStorage.getItem(LAGE)
        if (!sparad) return null
        const { endpoint, nyckel } = JSON.parse(sparad)
        return {
          endpoint,
          options: { applicationServerKey: new Uint8Array(nyckel).buffer },
          toJSON: () => ({ endpoint, keys: nycklar }),
          unsubscribe: async () => (sessionStorage.removeItem(LAGE), true),
        }
      }
      PushManager.prototype.getSubscription = async () => las() as unknown as PushSubscription
      PushManager.prototype.subscribe = async (val) => {
        if (!val?.userVisibleOnly) throw new Error('userVisibleOnly saknas')
        const endpoint = `https://fcm.googleapis.com/fcm/send/${Math.random().toString(36).slice(2)}`
        sessionStorage.setItem(LAGE, JSON.stringify({ endpoint, nyckel: [...(val.applicationServerKey as Uint8Array)] }))
        return las() as unknown as PushSubscription
      }
    },
    { nycklar: NYCKLAR, svar },
  )
}

async function loggaIn(page: Page) {
  expect((await page.request.post('/api/auth/test/lasare')).ok()).toBeTruthy()
}
const folj = (page: Page, organ: string[]) => page.request.put('/api/konto/organ', { data: { organ } })
const antal = async (page: Page) =>
  (await (await page.request.post('/api/konto/enheter/status', { data: {} })).json()).antal as number

async function nollstall(page: Page) {
  await loggaIn(page)
  await folj(page, [])
  await page.request.put('/api/konto/enheter/val', { data: { paslagna: ['paminnelse'] } })
  await page.request.post('/api/konto/enheter/borttagning', { data: { alla: true } })
}
test.beforeEach(({ page }) => nollstall(page))
test.afterEach(({ page }) => nollstall(page))

const del = (page: Page) => page.getByRole('region', { name: 'Notiser till enheten' })
const slaPa = (page: Page) => del(page).getByRole('button', { name: 'Slå på notiser på den här enheten' })
const registreringar = (page: Page) =>
  page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length)
const sparat = (page: Page) =>
  page.evaluate(async () => {
    const ut: string[] = []
    for (const namn of await caches.keys())
      for (const r of await (await caches.open(namn)).keys()) ut.push(new URL(r.url).pathname)
    return ut.sort()
  })

async function granska(page: Page) {
  for (const lage of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: lage })
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).include('#innehall').analyze()
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`), lage).toEqual([])
  }
  await page.emulateMedia({ colorScheme: 'light' })
  for (const knapp of await del(page).getByRole('button').all())
    expect((await knapp.boundingBox())!.height).toBeGreaterThanOrEqual(44)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
}

test('läsaren väljer först ett organ, slår på, stänger av och slår på igen', async ({ page }) => {
  await medNotistjanst(page)
  await page.goto('/konto')
  await expect(del(page).getByTestId('enhetsnotiser-valj-organ')).toBeVisible()
  await expect(slaPa(page)).toHaveCount(0)
  await granska(page)

  // Ett ikryssat organ räknas först när det är sparat.
  await page.getByRole('checkbox', { name: 'Skolnämnden' }).check()
  await expect(slaPa(page)).toHaveCount(0)
  await page.getByTestId('spara-organ').click()
  await expect(slaPa(page)).toBeVisible()
  await granska(page)
  // Inget är sparat och ingen fråga är ställd förrän läsaren trycker på knappen.
  expect(await registreringar(page)).toBe(0)
  expect(await page.evaluate(() => (window as unknown as { antalFragor: number }).antalFragor)).toBe(0)

  await slaPa(page).click()
  await expect(del(page).getByTestId('enhetsnotiser-pa')).toBeVisible()
  await expect(del(page).getByRole('status')).toHaveText('Notiserna är påslagna på den här enheten.')
  await expect(del(page).getByTestId('enhetsnotiser-antal')).toHaveText('1 enhet har notiser.')
  await expect(page.locator('#konto-enhetsnotiser')).toBeFocused()
  expect(await antal(page)).toBe(1)
  await expect.poll(() => sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
  await granska(page)
  await page.reload()
  await expect(del(page).getByTestId('enhetsnotiser-pa')).toBeVisible()

  // Utan följda organ och bevakade ärenden kommer inget, och det står på sidan.
  await page.getByRole('checkbox', { name: 'Skolnämnden' }).uncheck()
  await page.getByTestId('spara-organ').click()
  await expect(del(page).getByTestId('enhetsnotiser-inget-kommer')).toBeVisible()
  await page.getByRole('checkbox', { name: 'Skolnämnden' }).check()
  await page.getByTestId('spara-organ').click()

  // Avstängt: inget finns kvar på servern eller i webbläsaren.
  await del(page).getByTestId('stang-av-notiser').click()
  await expect(slaPa(page)).toBeVisible()
  await expect(del(page).getByTestId('enhetsnotiser-antal')).toHaveText('Ingen enhet har notiser.')
  expect(await antal(page)).toBe(0)
  expect(await registreringar(page)).toBe(0)
  expect(await sparat(page)).toEqual([])

  // På igen utan omladdning: sidan om att internet saknas sparas på nytt.
  await slaPa(page).click()
  await expect(del(page).getByTestId('enhetsnotiser-pa')).toBeVisible()
  await expect.poll(() => sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
})

test('läsaren väljer vilka sorter som ska komma (#377)', async ({ page }) => {
  await medNotistjanst(page)
  await folj(page, ['KS'])
  await page.goto('/konto')
  const sort = (namn: string) => del(page).getByRole('checkbox', { name: namn, exact: true })
  // Bara påminnelsen är vald från början. Rättelsen hör till den och har ingen egen ruta.
  await expect(del(page).getByRole('checkbox')).toHaveCount(3)
  await expect(sort('Påminnelse dagen före')).toBeChecked()
  await expect(sort('Nya kallelser')).not.toBeChecked()
  await expect(sort('Bevakade ärenden')).not.toBeChecked()
  await granska(page)

  await sort('Nya kallelser').check()
  await sort('Påminnelse dagen före').uncheck()
  await del(page).getByRole('button', { name: 'Spara valen' }).click()
  await expect(del(page).getByRole('status')).toHaveText('Sparat. Valen gäller alla dina enheter.')
  await page.reload()
  await expect(sort('Nya kallelser')).toBeChecked()
  await expect(sort('Påminnelse dagen före')).not.toBeChecked()

  // Den som följer ett organ men bara har valt bevakade ärenden, och inte bevakar något, får veta att inget kommer.
  // Ett kryss som inte är sparat gäller när notiserna slås på.
  await sort('Bevakade ärenden').check()
  await slaPa(page).click()
  await expect(del(page).getByTestId('enhetsnotiser-pa')).toBeVisible()
  await expect(del(page).getByTestId('enhetsnotiser-inget-kommer')).toHaveCount(0)
  const status = await page.request.post('/api/konto/enheter/status', { data: {} })
  expect((await status.json()).val).toEqual(['kallelser', 'bevakade'])
  await sort('Nya kallelser').uncheck()
  await del(page).getByRole('button', { name: 'Spara valen' }).click()
  await expect(del(page).getByTestId('enhetsnotiser-inget-kommer')).toBeVisible()
  await granska(page)
})

test('stäng av på alla enheter', async ({ page }) => {
  await medNotistjanst(page)
  await folj(page, ['KS'])
  await page.request.post('/api/konto/enheter', {
    data: { adress: 'https://web.push.apple.com/en-annan-enhet', ...NYCKLAR },
  })
  await page.goto('/konto')
  await expect(del(page).getByTestId('enhetsnotiser-antal')).toHaveText('1 enhet har notiser.')
  await slaPa(page).click()
  await expect(del(page).getByTestId('enhetsnotiser-antal')).toHaveText('2 enheter har notiser.')
  await del(page).getByRole('button', { name: 'Stäng av på alla enheter' }).click()
  await expect(del(page).getByRole('status')).toHaveText('Notiserna är avstängda på alla enheter.')
  await expect(slaPa(page)).toBeVisible()
  expect(await antal(page)).toBe(0)
})

test('logga ut stänger av notiserna på enheten', async ({ page }) => {
  await medNotistjanst(page)
  await folj(page, ['KS'])
  await page.request.post('/api/konto/enheter', {
    data: { adress: 'https://web.push.apple.com/en-annan-enhet', ...NYCKLAR },
  })
  await page.goto('/konto')
  await slaPa(page).click()
  await expect(del(page).getByTestId('enhetsnotiser-antal')).toHaveText('2 enheter har notiser.')
  await page.getByTestId('anvandare').getByRole('button', { name: 'Logga ut' }).click()
  await expect(page.getByTestId('anvandare').getByRole('button', { name: 'Logga in' })).toBeVisible()
  expect(await page.evaluate(() => sessionStorage.getItem('test-prenumeration'))).toBeNull()
  expect(await registreringar(page)).toBe(0)
  await loggaIn(page)
  expect(await antal(page)).toBe(1) // den andra enheten har dem kvar
})

for (const [svar, text] of [
  ['denied', 'blockerade'],
  ['default', 'inte påslagna'],
] as const)
  test(`den som svarar nej på webbläsarens fråga får veta det (${svar})`, async ({ page }) => {
    await medNotistjanst(page, svar)
    await folj(page, ['KS'])
    await page.goto('/konto')
    await slaPa(page).click()
    await expect(del(page).getByRole('status')).toContainText(text)
    expect(await antal(page)).toBe(0)
    expect(await registreringar(page)).toBe(0)
  })

test('utan nycklar på servern syns inte avsnittet', async ({ page }) => {
  await page.route('**/api/konto/enheter/status', (r) =>
    r.fulfill({ json: { publik_nyckel: null, antal: 0, denna: false, val: ['paminnelse'] } }),
  )
  await folj(page, ['KS'])
  await page.goto('/konto')
  await expect(page.getByTestId('notisinstallningar')).toBeVisible()
  await page.waitForLoadState('networkidle')
  await expect(del(page)).toHaveCount(0)
})

test.describe('på iPhone', () => {
  const { viewport, userAgent, isMobile, hasTouch } = devices['iPhone 15']
  test.use({ viewport, userAgent, isMobile, hasTouch })

  test('i Safari visas instruktionen för att installera i stället för knappen', async ({ page }) => {
    await folj(page, ['KS'])
    await page.goto('/konto')
    const text = del(page).getByTestId('enhetsnotiser-iphone')
    await expect(text).toBeVisible()
    await expect(slaPa(page)).toHaveCount(0)
    await granska(page)
    await text.getByRole('link', { name: 'Kommunkollen som app' }).click()
    await expect(page.locator('#konto-app')).toBeInViewport()
  })

  test('i appen på hemskärmen visas knappen', async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(navigator, 'standalone', { value: true }))
    await medNotistjanst(page)
    await folj(page, ['KS'])
    await page.goto('/konto')
    await expect(slaPa(page)).toBeVisible()
    await granska(page)
    await slaPa(page).click()
    await expect(del(page).getByTestId('enhetsnotiser-pa')).toBeVisible()
    // Appen behåller service workern när notiserna stängs av.
    await del(page).getByTestId('stang-av-notiser').click()
    await expect(slaPa(page)).toBeVisible()
    expect(await registreringar(page)).toBe(1)
    expect(await sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
  })
})

test('service workern visar notisen och öppnar bara den egna webbplatsen', async ({ page, context }) => {
  await medNotistjanst(page)
  await folj(page, ['KS'])
  await page.goto('/konto')
  await slaPa(page).click()
  await expect(del(page).getByTestId('enhetsnotiser-pa')).toBeVisible()
  const sw = context.serviceWorkers()[0]
  // Webbläsaren visar inga notiser i testet, så anropen fångas i service workern.
  const visad = (data: string | null) =>
    sw.evaluate(async (data) => {
      const g = self as unknown as {
        registration: { showNotification: unknown }
        PushEvent: new (t: string, o: object) => Event
      }
      let ut: unknown
      g.registration.showNotification = async (titel: string, val: object) => void (ut = { titel, ...val })
      self.dispatchEvent(new g.PushEvent('push', data === null ? {} : { data }))
      return ut
    }, data)
  expect(
    await visad(
      JSON.stringify({ titel: 'Påminnelse', text: 'I morgon: Skolnämnden', till: '/kalender?sammantrade=7', tagg: 't' }),
    ),
  ).toMatchObject({ titel: 'Påminnelse', body: 'I morgon: Skolnämnden', tag: 't', data: { till: '/kalender?sammantrade=7' } })
  // En tom eller trasig notis visas ändå.
  expect(await visad(null)).toMatchObject({ titel: 'Kommunkollen' })
  expect(await visad('inte json')).toMatchObject({ titel: 'Kommunkollen' })

  const oppnad = (till: string) =>
    sw.evaluate((till) => {
      const g = self as unknown as { clients: { openWindow: unknown } }
      let ut = ''
      g.clients.openWindow = async (url: string) => void (ut = url)
      const e = Object.assign(new Event('notificationclick'), {
        notification: { close() {}, data: { till } },
        waitUntil() {},
      })
      self.dispatchEvent(e)
      return ut
    }, till)
  expect(await oppnad('/kalender?sammantrade=7')).toBe(new URL('/kalender?sammantrade=7', page.url()).href)
  expect(await oppnad('https://example.se/x')).toBe('/')
  expect(await oppnad('//example.se/x')).toBe('/')
  expect(await sparat(page)).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])
})

test('den som trycker på en notis utan att vara inloggad får logga in och kommer till sidan', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.route('**/api/auth/metod', (r) =>
    r.fulfill({ json: { google: true, test: true, anonym_lasning: false, lasarkonton: true } }),
  )
  await page.goto('/kalender?sammantrade=7')
  await expect(page.locator('a[href^="/api/auth/google/start"]').first()).toHaveAttribute(
    'href',
    `/api/auth/google/start?mal=${encodeURIComponent('/politik/kalender?sammantrade=7')}`,
  )
})
