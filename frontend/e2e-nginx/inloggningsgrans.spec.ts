import AxeBuilder from '@axe-core/playwright'
import { expect, test, type APIRequestContext } from '@playwright/test'
import { WCAG } from '../e2e/wcag'

// Gränsen för inloggningsförsök per besökare (nginx.conf), mot en nginx-container vars backend svarar med det
// X-Forwarded-For som den fick. Cloudflare sätter CF-Connecting-IP, och testerna gör det i dess ställe. Varje test har
// egna adresser, så att de inte delar gräns med varandra eller med ett omtaget test.

const GRANS = process.env.NGINX_GRANS
const START = '/api/auth/google/start?mal=/hemlig-sida'
const ATER = '/api/auth/google/callback?code=x&state=y'
const DIREKT = 6 // det första försöket och 5 extra

const byte = () => Math.floor(Math.random() * 254) + 1
const ipv4 = () => `198.${byte()}.${byte()}.${byte()}`
const ipv6nat = () => `2001:db8:${byte().toString(16)}:${byte().toString(16)}`

/** Svarskoderna för `antal` anrop i rad. */
async function forsok(
  request: APIRequestContext,
  sokvag: string,
  antal: number,
  huvuden: (i: number) => Record<string, string>,
): Promise<number[]> {
  const koder: number[] = []
  for (let i = 0; i < antal; i++) {
    koder.push((await request.get(GRANS + sokvag, { headers: huvuden(i) })).status())
  }
  return koder
}
const nekade = (koder: number[]) => koder.filter((k) => k === 429).length

test.skip(!GRANS, 'Kräver containern från CI-jobbet nginx')

for (const [namn, sokvag] of [
  ['starten', START],
  ['återkomsten från Google', ATER],
]) {
  test(`${namn}: gränsen slår till, och en annan besökare har en egen gräns`, async ({ request }) => {
    const [anna, bo] = [ipv4(), ipv4()]
    const koder = await forsok(request, sokvag, 12, () => ({ 'CF-Connecting-IP': anna }))
    expect(koder.slice(0, DIREKT)).toEqual(Array(DIREKT).fill(200))
    // Ett försök till kan hinna släppas igenom om testet är långsamt (ett var sjätte sekund).
    expect(nekade(koder)).toBeGreaterThanOrEqual(4)
    expect(await forsok(request, sokvag, DIREKT, () => ({ 'CF-Connecting-IP': bo }))).toEqual(Array(DIREKT).fill(200))
  })

  test(`${namn}: en förfalskad X-Forwarded-For kringgår inte gränsen`, async ({ request }) => {
    const anna = ipv4()
    const viaCloudflare = await forsok(request, sokvag, 12, () => {
      const falsk = ipv4()
      return { 'CF-Connecting-IP': anna, 'X-Forwarded-For': `${falsk}, ${anna}`, 'X-Real-IP': falsk }
    })
    expect(nekade(viaCloudflare)).toBeGreaterThanOrEqual(4)
    // Utan Cloudflare gäller adressen som ansluter till nginx.
    const direkt = await forsok(request, sokvag, 12, () => ({ 'X-Forwarded-For': ipv4() }))
    expect(nekade(direkt)).toBeGreaterThanOrEqual(4)
  })
}

test('den som har börjat logga in får logga in klart', async ({ request }) => {
  const huvuden = () => ({ 'CF-Connecting-IP': anna })
  const anna = ipv4()
  expect(nekade(await forsok(request, START, 12, huvuden))).toBeGreaterThanOrEqual(4)
  expect(await forsok(request, ATER, 1, huvuden)).toEqual([200])
})

test('ett IPv6-nät är en besökare', async ({ request }) => {
  const [anna, bo] = [ipv6nat(), ipv6nat()]
  const koder = await forsok(request, START, 12, (i) => ({ 'CF-Connecting-IP': `${anna}:a:b:c:${i + 1}` }))
  expect(nekade(koder)).toBeGreaterThanOrEqual(4)
  expect(await forsok(request, START, 1, () => ({ 'CF-Connecting-IP': `${bo}::1` }))).toEqual([200])
})

test('backend får besökarens adress, inte den förfalskade', async ({ request }) => {
  const anna = ipv4()
  for (const sokvag of ['/api/status', '/api/sok?q=skola', ATER, START, '/kalender/alla.ics']) {
    const falsk = { 'X-Forwarded-For': '203.0.113.9' }
    const via = await request.get(GRANS + sokvag, { headers: { ...falsk, 'CF-Connecting-IP': anna } })
    expect(await via.text(), sokvag).toBe(anna)
  }
  const direkt = await (await request.get(`${GRANS}/api/sok?q=skola`, { headers: { 'X-Forwarded-For': '203.0.113.9' } })).text()
  expect(direkt).toMatch(/^[0-9a-f.:]+$/)
  expect(direkt).not.toContain('203.0.113.9')
})

test('gränsen gäller bara inloggningen', async ({ request }) => {
  const anna = ipv4()
  expect(nekade(await forsok(request, '/api/status', 20, () => ({ 'CF-Connecting-IP': anna })))).toBe(0)
})

test('läsaren får ett besked på svenska och kan försöka igen med samma mål', async ({ page, request }) => {
  const anna = ipv4()
  await forsok(request, START, 12, () => ({ 'CF-Connecting-IP': anna }))
  await page.setExtraHTTPHeaders({ 'CF-Connecting-IP': anna })
  const svar = await page.goto(GRANS + START)
  expect(svar?.status()).toBe(429)
  expect(svar?.headers()['retry-after']).toBe('60')
  expect(svar?.headers()['content-security-policy']).toContain("default-src 'self'")
  await expect(page.getByRole('heading', { name: 'För många inloggningsförsök' })).toBeVisible()
  await expect(page.getByText('Vänta en minut och försök igen.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Till startsidan' })).toHaveAttribute('href', '/')
  // Stilen kommer från en egen fil, eftersom CSP:n stoppar stilar i sidan (#385).
  await expect(page.getByRole('link', { name: 'Försök igen' })).toHaveCSS('background-color', 'rgb(0, 112, 179)')
  await expect(page.getByRole('main')).toHaveCSS('max-width', '400px')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Efter väntan (här en ny adress) leder Försök igen till inloggningen med samma mål.
  await page.setExtraHTTPHeaders({ 'CF-Connecting-IP': ipv4() })
  const igen = page.waitForResponse(GRANS + START)
  await page.getByRole('link', { name: 'Försök igen' }).click()
  expect((await igen).status()).toBe(200)
})

test('beskedet går inte att öppna för sig, och vanliga svar har ingen Retry-After', async ({ request }) => {
  expect((await request.get(`${GRANS}/for-manga-forsok.html`)).status()).toBe(404)
  expect((await request.get(`${GRANS}/`)).headers()['retry-after']).toBeUndefined()
})
