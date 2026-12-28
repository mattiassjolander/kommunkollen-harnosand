import { expect, test, type BrowserContext } from '@playwright/test'

// Kommunkollen som app (#375) mot nginx-containrarna: manifestet, cachehuvudena, CSP:n och service workern i den byggda
// sajten. Adresserna kommer från CI-jobbet nginx.

const STANGD = process.env.NGINX_STANGD // ANONYM_LASNING=false, ingen statistik
const MED_TOKEN = process.env.NGINX_MED_TOKEN // med besöksstatistik

test.skip(!STANGD || !MED_TOKEN, 'NGINX_STANGD och NGINX_MED_TOKEN sätts av CI-jobbet nginx')

test('manifestet och ikonerna går att hämta utan inloggning', async ({ request }) => {
  const svar = await request.get(`${STANGD}/manifest.webmanifest`)
  expect(svar.status()).toBe(200)
  expect(svar.headers()['content-type']).toContain('application/manifest+json')
  expect(svar.headers()['x-robots-tag']).toBe('noindex, nofollow')
  const manifest = await svar.json()
  expect(manifest).toMatchObject({ short_name: 'Kommunkollen', display: 'standalone', start_url: '/', scope: '/' })
  const ikoner = manifest.icons as { src: string; sizes: string; purpose?: string }[]
  expect(ikoner.map((i) => `${i.sizes} ${i.purpose}`)).toEqual(['192x192 any', '512x512 any', '512x512 maskable'])
  for (const { src, sizes } of [...ikoner, { src: '/ikoner/apple-touch-icon.png', sizes: '180x180' }]) {
    const ikon = await request.get(`${STANGD}${src}`)
    expect(ikon.status(), src).toBe(200)
    expect(ikon.headers()['content-type'], src).toBe('image/png')
    const png = await ikon.body()
    expect(`${png.readUInt32BE(16)}x${png.readUInt32BE(20)}`, src).toBe(sizes)
  }
})

test('cachehuvudena låter en ny version nå fram', async ({ request }) => {
  const cachning = async (sokvag: string) => (await request.get(`${STANGD}${sokvag}`)).headers()['cache-control']
  for (const sokvag of ['/', '/politik/kalender', '/index.html', '/utan-internet.html', '/tema.js', '/fristaende.css', '/manifest.webmanifest']) {
    expect(await cachning(sokvag), sokvag).toBe('no-cache')
  }
  expect(await cachning('/sw.js')).toBe('no-store')

  const skript = /src="(\/assets\/[^"]+\.js)"/.exec(await (await request.get(`${STANGD}/`)).text())![1]
  expect(await cachning(skript)).toBe('public, max-age=31536000, immutable')
  // En fil från en äldre version ger 404 och inte index.html, och svaret sparas inte.
  const borta = await request.get(`${STANGD}/assets/index-gammal.js`)
  expect(borta.status()).toBe(404)
  expect(borta.headers()['cache-control']).toBeUndefined()
  // Säkerhetshuvudena finns kvar på de nya adresserna.
  for (const sokvag of ['/sw.js', '/manifest.webmanifest', skript]) {
    const huvuden = (await request.get(`${STANGD}${sokvag}`)).headers()
    expect(huvuden['content-security-policy'], sokvag).toContain("worker-src 'self'; manifest-src 'self'")
    expect(huvuden['x-content-type-options'], sokvag).toBe('nosniff')
  }
})

async function somApp(context: BrowserContext) {
  await context.addInitScript(() => {
    const fraga = window.matchMedia.bind(window)
    window.matchMedia = (q: string) => (q === '(display-mode: standalone)' ? fraga('all') : fraga(q))
  })
}

test('service workern fungerar med CSP:n, sparar bara sidan utan internet och behåller statistiken', async ({
  page,
  context,
}) => {
  await somApp(context)
  await context.route('**/api/auth/jag', (r) => r.fulfill({ status: 401, json: { detail: 'Inte inloggad' } }))
  await context.route('**/api/auth/metod', (r) =>
    r.fulfill({ json: { google: false, test: false, anonym_lasning: true } }),
  )
  await context.route('https://static.cloudflareinsights.com/**', (r) =>
    r.fulfill({ contentType: 'text/javascript', headers: { 'access-control-allow-origin': '*' }, body: '' }),
  )
  await page.goto(`${MED_TOKEN}/integritet`)
  await page.evaluate(() => navigator.serviceWorker.ready)
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true)

  // nginx markeringar i index.html finns kvar när sidan går genom service workern.
  const svar = await page.goto(`${MED_TOKEN}/integritet`)
  expect(svar!.fromServiceWorker()).toBe(true)
  await expect(page.locator('meta[name="webbanalys"]')).toHaveCount(1)
  await expect(page.locator('script[src*="cloudflareinsights"]')).toHaveCount(1)
  await page.goto(`${MED_TOKEN}/redaktion/rattelser`)
  await expect(page.locator('meta[name="webbanalys"]')).toHaveCount(1)
  await expect(page.locator('script[src*="cloudflareinsights"]')).toHaveCount(0)

  const sparat = await page.evaluate(async () => {
    const ut: string[] = []
    for (const n of await caches.keys())
      for (const r of await (await caches.open(n)).keys()) ut.push(new URL(r.url).pathname)
    return ut.sort()
  })
  expect(sparat).toEqual(['/fristaende.css', '/tema.js', '/utan-internet.html'])

  await context.setOffline(true)
  await page.goto(`${MED_TOKEN}/politik`)
  await expect(page.getByRole('heading', { name: 'Internet saknas', level: 1 })).toBeVisible()
  // Stilen kommer från den sparade filen, eftersom CSP:n stoppar stilar i sidan (#385).
  await expect(page.getByRole('link', { name: 'Försök igen' })).toHaveCSS('background-color', 'rgb(0, 112, 179)')
  await expect(page.getByRole('main')).toHaveCSS('max-width', '400px')
})
