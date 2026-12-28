import { expect, test, type Page } from '@playwright/test'

// CSP:n tillåter inga stilar i HTML:en (#385): <style> och style="…" stoppas. Vues :style går via webbläsarens stil-API
// (CSSOM) och ska fungera. Sidorna körs i den byggda sajten bakom nginx mot en riktig backend med inspelade källsvar,
// eftersom Vites utvecklingsserver inte använder policyn. Containrarna och backend startas av CI-jobbet nginx.
// De fristående sidorna testas i app.spec.ts (utan internet) och inloggningsgrans.spec.ts (för många försök).

const MED_BACKEND = process.env.NGINX_MED_BACKEND
const MED_TOKEN = process.env.NGINX_MED_TOKEN
const UTAN_TOKEN = process.env.NGINX_UTAN_TOKEN

const POLICY = (skript = '', anrop = '') =>
  `default-src 'self'; script-src 'self'${skript}; style-src 'self'; img-src 'self' data:; font-src 'self'; ` +
  `connect-src 'self'${anrop}; worker-src 'self'; manifest-src 'self'; object-src 'none'; base-uri 'self'; ` +
  `form-action 'self'; frame-ancestors 'none'`

test.describe('policyn', () => {
  test.skip(!MED_TOKEN || !UTAN_TOKEN, 'NGINX_MED_TOKEN och NGINX_UTAN_TOKEN sätts av CI-jobbet nginx')

  test("båda varianterna har style-src 'self' och är i övrigt oförändrade", async ({ request }) => {
    const policy = async (bas: string) => (await request.get(`${bas}/`)).headers()['content-security-policy']
    expect(await policy(UTAN_TOKEN!)).toBe(POLICY())
    expect(await policy(MED_TOKEN!)).toBe(
      POLICY(' https://static.cloudflareinsights.com', ' https://cloudflareinsights.com'),
    )
  })
})

test.describe('sidorna', () => {
  test.skip(!MED_BACKEND, 'NGINX_MED_BACKEND sätts av CI-jobbet nginx')
  test.use({ baseURL: MED_BACKEND })

  test.beforeAll(async ({ request }) => {
    test.setTimeout(300_000) // insamlingen tolkar fullmäktiges protokoll
    expect((await request.post(`${MED_BACKEND}/api/auth/test/redaktor`)).ok()).toBeTruthy()
    for (const kalla of ['kolada', 'valmyndigheten', 'harnosand-sammantradesplaner', 'harnosand-protokoll-kf']) {
      expect((await request.post(`${MED_BACKEND}/api/insamlingar?kalla=${kalla}`)).ok(), kalla).toBeTruthy()
    }
  })

  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      const w = window as unknown as { __csp: string[] }
      w.__csp = []
      document.addEventListener('securitypolicyviolation', (e) =>
        w.__csp.push(`${e.violatedDirective} ${e.blockedURI} ${e.sourceFile}:${e.lineNumber}`),
      )
    })
  })

  const overtradelser = (page: Page) => page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)

  /** Färgen som webbläsaren räknar fram för en token, till exempel --organ-kf. */
  const tokenfarg = (page: Page, token: string) =>
    page.evaluate((t) => {
      const prov = document.body.appendChild(document.createElement('i'))
      prov.style.color = `var(${t})`
      const farg = getComputedStyle(prov).color
      prov.remove()
      return farg
    }, token)

  test('lyssnaren märker en stil i HTML:en', async ({ page }) => {
    // Utan det här skulle testerna nedan vara gröna också om lyssnaren inte fungerade.
    await page.goto('/om')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await overtradelser(page)).toEqual([])
    await page.evaluate(() => {
      document.body.insertAdjacentHTML('beforeend', '<p id="prov" style="position: fixed">x</p><style>#prov { color: red }</style>')
    })
    // Chromium kan rapportera samma stil flera gånger.
    const sorter = async () => [...new Set((await overtradelser(page)).map((o) => o.split(' ')[0]))].sort()
    await expect.poll(sorter).toEqual(['style-src-attr', 'style-src-elem'])
    await expect(page.locator('#prov')).toHaveCSS('position', 'static')
  })

  test('diagram och begreppsförklaringar', async ({ page }) => {
    await page.goto('/ekonomi')
    const stapel = page.getByTestId('stapel').first()
    await expect(stapel).toBeVisible()
    // Tipset över diagrammet placeras med :style.
    await page.locator('.diagram .traffyta').last().hover()
    const tips = page.locator('.diagram .tips')
    await expect(tips).toBeVisible()
    expect(await tips.evaluate((e) => parseFloat(e.style.left))).toBeGreaterThan(0)
    expect(await tips.evaluate((e) => parseFloat(getComputedStyle(e).left))).toBeGreaterThan(0)

    await page.getByRole('button').and(page.getByTestId('begrepp')).first().focus()
    const forklaring = page.getByRole('tooltip').and(page.locator('[id]'))
    await expect(forklaring).toBeVisible()
    const lage = await forklaring.evaluate((e) => ({ satt: e.style.top, raknat: getComputedStyle(e).top }))
    expect(parseFloat(lage.satt)).toBeGreaterThan(0)
    expect(parseFloat(lage.raknat)).toBeCloseTo(parseFloat(lage.satt), 0)
    expect(await overtradelser(page)).toEqual([])
  })

  test('kalendern: organfärgen syns i varje vy', async ({ page }) => {
    const kf = 'organ=KF&datum=2026-11-20'
    await page.goto(`/politik/kalender?vy=manad&${kf}`)
    await expect(page.getByTestId('chip').first()).toBeVisible()
    await expect(page.getByTestId('chip').first()).toHaveCSS('border-left-color', await tokenfarg(page, '--organ-kf'))
    for (const vy of ['vecka', 'dag', 'lista']) {
      await page.goto(`/politik/kalender?vy=${vy}&${kf}`)
      await page.waitForLoadState('networkidle')
      if (vy !== 'lista') await expect(page.getByTestId('tidsrutnat')).toBeVisible()
      expect(await overtradelser(page), vy).toEqual([])
    }
  })

  test('sammansättning: staplarna har bredd och färg, och teckenförklaringen samma färger', async ({ page }) => {
    await page.goto('/politik/sammansattning')
    const valda = page.getByTestId('led-valda')
    const rad = valda.locator('[data-testid="sammansattningsrad"][data-grupp="totalt"]')
    const [kvinnor, man] = [rad.locator('.del').nth(0), rad.locator('.del').nth(1)]
    await expect(kvinnor).toBeVisible()
    const farger = [await tokenfarg(page, '--series-1'), await tokenfarg(page, '--series-2')]
    expect(farger[0]).not.toBe(farger[1])
    await expect(kvinnor).toHaveCSS('background-color', farger[0])
    await expect(man).toHaveCSS('background-color', farger[1])
    await expect(valda.locator('.forklaring .ruta').nth(0)).toHaveCSS('background-color', farger[0])
    await expect(valda.locator('.forklaring .ruta').nth(1)).toHaveCSS('background-color', farger[1])
    // Bredderna följer antalen, här 22 kvinnor av 43 valda ledamöter.
    const [k, m] = [(await kvinnor.boundingBox())!.width, (await man.boundingBox())!.width]
    expect(k / (k + m)).toBeCloseTo(22 / 43, 2)
    expect(await overtradelser(page)).toEqual([])
  })

  test('statistik: staplarnas delar har teckenförklaringens färger', async ({ page }) => {
    await page.goto('/politik/statistik')
    const segment = page.getByTestId('segment')
    await expect(segment.first()).toBeVisible()
    const rutor = await page
      .getByTestId('teckenforklaring')
      .locator('.ruta')
      .evaluateAll((r) => r.map((e) => getComputedStyle(e).backgroundColor))
    expect(new Set(rutor).size).toBeGreaterThan(1)
    const delar = await segment.evaluateAll((s) => s.map((e) => getComputedStyle(e).fill))
    for (const farg of delar) expect(rutor).toContain(farg)
    expect(await overtradelser(page)).toEqual([])
  })

  test('användarmanualen', async ({ page }) => {
    expect((await page.request.post('/api/auth/test/redaktor')).ok()).toBeTruthy()
    await page.goto('/redaktion/hjalp')
    await expect(page.getByTestId('manual').getByRole('table').first()).toBeVisible()
    expect(await overtradelser(page)).toEqual([])
  })
})
