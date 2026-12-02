import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// Besöksstatistik med Cloudflare Web Analytics (#242) mot nginx-containern. Med token lägger nginx in beacon-skriptet
// och CSP:n släpper igenom det. Utan token finns inget skript. Cloudflares adresser fångas upp av testet, så att
// inget skickas till Cloudflare: skriptet byts mot ett eget som gör ett anrop till mottagaren.

const MED_TOKEN = process.env.NGINX_MED_TOKEN
const UTAN_TOKEN = process.env.NGINX_UTAN_TOKEN
const TOKEN = process.env.WEBBANALYS_TOKEN
const BEACON = 'https://static.cloudflareinsights.com/beacon.min.js'
const MOTTAGARE = 'https://cloudflareinsights.com/cdn-cgi/rum'

const ERSATTNINGSSKRIPT = `
document.documentElement.dataset.beacon = 'laddad'
fetch('${MOTTAGARE}', { method: 'POST', body: '{}' })
  .then(() => { document.documentElement.dataset.beacon = 'skickad' })
  .catch(() => { document.documentElement.dataset.beacon = 'stoppad' })
`

/**
 * Fångar Cloudflares adresser och samlar CSP-överträdelser i window.__csp. Ingen backend körs, så appen får svar på
 * de två inloggningsanropen som den behöver för att rita sidan: ingen inloggad och öppen läsning.
 */
async function forbered(page: Page) {
  await page.route('**/api/auth/jag', (route) => route.fulfill({ status: 401, json: { detail: 'Inte inloggad' } }))
  await page.route('**/api/auth/metod', (route) =>
    route.fulfill({ json: { google: false, test: false, anonym_lasning: true } }),
  )
  const anrop: string[] = []
  await page.route(`${BEACON}*`, (route) => {
    anrop.push(route.request().url())
    return route.fulfill({
      contentType: 'text/javascript',
      headers: { 'access-control-allow-origin': '*' },
      body: ERSATTNINGSSKRIPT,
    })
  })
  await page.route(`${MOTTAGARE}*`, (route) => {
    anrop.push(route.request().url())
    return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*' } })
  })
  await page.addInitScript(() => {
    const w = window as unknown as { __csp: string[] }
    w.__csp = []
    document.addEventListener('securitypolicyviolation', (e) => w.__csp.push(`${e.violatedDirective} ${e.blockedURI}`))
  })
  return anrop
}

async function cspOvertradelser(page: Page) {
  return page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)
}

test.describe('med token', () => {
  test.skip(!MED_TOKEN || !TOKEN, 'NGINX_MED_TOKEN och WEBBANALYS_TOKEN sätts av CI-jobbet nginx')

  test('skriptet finns, CSP:n släpper igenom det och policyn säger att statistiken är på', async ({ page }) => {
    const anrop = await forbered(page)
    const svar = await page.goto(`${MED_TOKEN}/integritet`)
    const csp = svar!.headers()['content-security-policy']
    expect(csp).toContain("script-src 'self' https://static.cloudflareinsights.com;")
    expect(csp).toContain("connect-src 'self' https://cloudflareinsights.com;")

    const skript = page.locator(`script[src="${BEACON}"]`)
    await expect(skript).toHaveCount(1)
    expect(JSON.parse((await skript.getAttribute('data-cf-beacon'))!)).toEqual({ token: TOKEN })
    await expect(page.locator('meta[name="webbanalys"]')).toHaveCount(1)

    // Skriptet laddades och fick skicka till mottagaren, utan CSP-fel.
    await expect(page.locator('html')).toHaveAttribute('data-beacon', 'skickad')
    expect(anrop).toEqual([BEACON, MOTTAGARE])
    expect(await cspOvertradelser(page)).toEqual([])

    await expect(page.getByTestId('statistik-status')).toContainText('Vi räknar besöken med Cloudflare Web Analytics')
    await expect(page.getByTestId('integritet-ingress')).toContainText('vi räknar besök utan kakor')

    // Inga kakor och ingen lokal lagring.
    expect(await page.context().cookies()).toEqual([])
    expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([])
  })

  test('axe hittar inga brister på integritetspolicyn med statistiken på', async ({ page }) => {
    await forbered(page)
    await page.goto(`${MED_TOKEN}/integritet`)
    await expect(page.getByTestId('statistik-status')).toBeVisible()
    for (const tema of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme: tema })
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
      expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`), tema).toEqual([])
    }
  })

  test('sidor under /redaktion får inget skript, bara markeringen', async ({ page }) => {
    const anrop = await forbered(page)
    for (const adress of ['/redaktion', '/redaktion/rattelser', '/redaktion/rattelser?flik=1']) {
      await page.goto(`${MED_TOKEN}${adress}`)
      await expect(page.locator('meta[name="webbanalys"]')).toHaveCount(1)
      await expect(page.locator(`script[src="${BEACON}"]`)).toHaveCount(0)
    }
    expect(anrop).toEqual([])
    // En sida som bara börjar likadant räknas.
    await page.goto(`${MED_TOKEN}/redaktionen`)
    await expect(page.locator(`script[src="${BEACON}"]`)).toHaveCount(1)
  })
})

test.describe('utan token', () => {
  test.skip(!UTAN_TOKEN, 'NGINX_UTAN_TOKEN sätts av CI-jobbet nginx')

  test('inget skript, ingen markering och CSP:n som förut', async ({ page }) => {
    const anrop = await forbered(page)
    const svar = await page.goto(`${UTAN_TOKEN}/integritet`)
    const csp = svar!.headers()['content-security-policy']
    expect(csp).toContain("script-src 'self';")
    expect(csp).not.toContain('cloudflareinsights')

    await expect(page.getByRole('heading', { name: 'Integritetspolicy', level: 1 })).toBeVisible()
    await expect(page.locator('script[src*="cloudflareinsights"]')).toHaveCount(0)
    await expect(page.locator('meta[name="webbanalys"]')).toHaveCount(0)
    await expect(page.getByTestId('statistik-status')).toContainText('avstängd')
    expect(anrop).toEqual([])
    expect(await cspOvertradelser(page)).toEqual([])
  })
})
