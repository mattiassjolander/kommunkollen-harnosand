import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import type { Kalender, Kalenderhandelse } from '../src/api'

const api = `http://127.0.0.1:${API_PORT}`

// Backend kör med dagens datum låst till 2026-11-20 (playwright.config.ts).
test.use({ permissions: ['clipboard-read', 'clipboard-write'] })

test.beforeAll(async ({ request }) => {
  test.setTimeout(300_000) // insamlingen tolkar fullmäktiges protokoll
  // Förbered data: fullmäktiges protokoll och organens sammanträdesplaner (#68).
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  for (const kalla of ['harnosand-protokoll-kf', 'harnosand-sammantradesplaner']) {
    expect((await request.post(`${api}/api/insamlingar?kalla=${kalla}`)).ok()).toBeTruthy()
  }
})

async function kalendern(page: Page): Promise<Kalender> {
  return (await page.request.get('/api/kalender')).json()
}

/** Byter ut kalendersvaret: `andra` får lägga till eller ändra sammanträden. */
async function andraKalendern(page: Page, andra: (k: Kalender) => void) {
  await page.route('**/api/kalender', async (route) => {
    const svar = await route.fetch()
    const k: Kalender = await svar.json()
    andra(k)
    k.handelser.sort((a, b) => a.datum.localeCompare(b.datum) || (a.starttid ?? '').localeCompare(b.starttid ?? ''))
    await route.fulfill({ response: svar, json: k })
  })
}

const chip = (page: Page, dag: string) => page.locator(`td[data-dag="${dag}"]`).getByTestId('chip')
const titel = (page: Page) => page.getByTestId('periodtitel')

test('kalendern har prenumeration, lista och ics per sammanträde (#68, #269)', async ({ page }) => {
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Kalender' }).click()
  await expect(page).toHaveURL(/\/politik\/kalender$/)
  await expect(page.getByRole('heading', { name: 'Kalender', level: 1 })).toBeVisible()
  // Ingen inloggning krävs för att läsa.
  await expect(page.getByTestId('anvandare').getByRole('button', { name: 'Logga in' })).toBeVisible()
  // Månad är standard på dator.
  await expect(page.getByTestId('vy-manad')).toHaveAttribute('aria-pressed', 'true')
  await expect(titel(page)).toHaveText('November 2026')

  // Prenumerationen nås från knappen i toppraden. Alla organ: flödet "alla".
  const knapp = page.getByTestId('prenumerera-knapp')
  await expect(knapp).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByTestId('prenumerera')).toHaveCount(0)
  await knapp.click()
  await expect(knapp).toHaveAttribute('aria-expanded', 'true')
  const pren = page.getByTestId('prenumerera')
  await expect(pren).toHaveAttribute('data-flode', 'alla')
  await expect(pren.getByTestId('webcal')).toHaveAttribute('href', /^webcal:\/\/127\.0\.0\.1:\d+\/kalender\/alla\.ics$/)

  await page.getByTestId('organfilter').selectOption('KF')
  await expect(page).toHaveURL(/organ=KF/)
  await expect(pren).toHaveAttribute('data-flode', 'kommunfullmaktige')
  await expect(pren.getByTestId('webcal')).toHaveAttribute('href', /\/kalender\/kommunfullmaktige\.ics$/)
  await expect(pren.getByTestId('google')).toHaveAttribute(
    'href',
    /^https:\/\/calendar\.google\.com\/calendar\/r\?cid=webcal%3A%2F%2F.+kommunfullmaktige\.ics$/,
  )
  await pren.getByTestId('kopiera').click()
  await expect(pren.getByTestId('kopierad')).toBeVisible()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/^http:\/\/.+\/kalender\/kommunfullmaktige\.ics$/)

  // Listan: fliken Kommande.
  await page.getByTestId('vy-lista').click()
  await expect(page).toHaveURL(/vy=lista/)
  await expect(page.getByTestId('kalendernavigering')).toHaveCount(0)
  await expect(page.getByTestId('flik-kommande')).toHaveAttribute('aria-selected', 'true')
  const kommande = page.getByTestId('kommande').getByTestId('kalenderhandelse')
  await expect(kommande).toHaveCount(2) // 23 november och 14 december
  const dec = page.locator('[data-testid="kalenderhandelse"][data-datum="2026-12-14"]')
  await expect(dec).toContainText('kl. 13.15–ca 17.15')
  await expect(dec).toContainText('(enligt senaste protokollet)')
  // Fullmäktige webbsänds: före sammanträdet länkar kalendern till sidan för webb-tv (#68, del 3).
  await expect(dec.getByTestId('webbsandning')).toHaveText('Webb-tv')
  await expect(dec.getByTestId('webbsandning')).toHaveAttribute('href', /kommunfullmaktige\/webb-tv\.html$/)

  // Ett sammanträde som .ics-fil.
  const nedladdning = page.waitForEvent('download')
  await dec.getByTestId('ladda-ner-ics').click()
  const fil = await nedladdning
  expect(fil.suggestedFilename()).toBe('kommunfullmaktige-2026-12-14.ics')

  // Fliken Tidigare: de senaste först, inställda är överstrukna och hållna har protokoll.
  await page.getByTestId('flik-tidigare').click()
  await expect(page).toHaveURL(/flik=tidigare/)
  await expect(page.getByTestId('flik-tidigare')).toHaveAttribute('aria-selected', 'true')
  const datum = await page.getByTestId('tidigare').getByTestId('kalenderhandelse').evaluateAll((l) => l.map((e) => e.dataset.datum!))
  expect(datum.length).toBeGreaterThan(2)
  expect(datum).toEqual([...datum].sort().reverse())
  const installt = page.getByTestId('tidigare').locator('[data-datum="2026-10-15"]')
  await expect(installt).toHaveAttribute('data-status', 'installt')
  await expect(installt.locator('strong')).toHaveCSS('text-decoration-line', 'line-through')
  await expect(installt).toContainText('Inställt')
  // Efter sammanträdet: kungörelsen och inspelningen.
  const mars = page.getByTestId('tidigare').locator('[data-datum="2026-03-23"]')
  await expect(mars.getByTestId('kallelse')).toHaveText('Kungörelse')
  await expect(mars.getByTestId('webbsandning')).toHaveAttribute('href', /^https:\/\/qcnl\.tv\/p\//)
  // e2e läser två av fullmäktiges protokoll (februari och mars).
  await mars.getByRole('link', { name: 'Protokoll' }).click()
  await expect(page).toHaveURL(/\/politik\/sammantraden\/\d+$/)
})

test('fliken Tidigare visar 20 i taget och flikarna går att byta med piltangenterna (#269)', async ({ page }) => {
  const k = await kalendern(page)
  const tidigare = k.handelser.filter((h) => h.datum < k.idag)
  expect(tidigare.length).toBeGreaterThan(20)
  await page.goto('/politik/kalender?vy=lista')
  await page.getByTestId('flik-kommande').focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('flik-tidigare')).toBeFocused()
  await expect(page).toHaveURL(/flik=tidigare/)
  const rader = page.getByTestId('tidigare').getByTestId('kalenderhandelse')
  await expect(rader).toHaveCount(20)
  await page.getByTestId('visa-fler').click()
  await expect(rader).toHaveCount(Math.min(40, tidigare.length))
  await page.getByTestId('flik-tidigare').focus()
  await page.keyboard.press('Home')
  await expect(page.getByTestId('flik-kommande')).toBeFocused()
  await expect(page).toHaveURL(/flik=kommande/)

  // Ett valt sammanträde långt bak i listan visas och markeras.
  const aldsta = tidigare[0]
  await page.goto(`/politik/kalender?vy=lista&sammantrade=${aldsta.id}`)
  await expect(page.getByTestId('flik-tidigare')).toHaveAttribute('aria-selected', 'true')
  await expect(page.locator('.handelse.vald')).toHaveAttribute('data-datum', aldsta.datum)
})

test('månadsvyn har alltid 6 veckorader, samma höjd varje månad och chips med tid och förkortning (#269)', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/politik/kalender?vy=manad&organ=KF&datum=2026-11-20')
  await expect(titel(page)).toHaveText('November 2026')
  const vy = page.getByTestId('manadsvy')
  const hojder: number[] = []
  // Februari 2027 ryms på 4 rader, mars 2026 behöver 6 och november 2026 5: höjden är ändå densamma.
  for (const [manad, d] of [['Februari 2027', '2027-02-01'], ['Mars 2026', '2026-03-01'], ['November 2026', '2026-11-01']]) {
    await page.goto(`/politik/kalender?vy=manad&datum=${d}`)
    await expect(titel(page)).toHaveText(manad)
    await expect(vy.locator('tbody tr')).toHaveCount(6)
    await expect(vy.getByTestId('dag')).toHaveCount(42)
    hojder.push((await vy.boundingBox())!.height)
  }
  expect(new Set(hojder).size).toBe(1)
  // Bara en månad visas, även på en bred skärm.
  await page.setViewportSize({ width: 1600, height: 900 })
  await expect(page.getByTestId('manadsvy')).toHaveCount(1)

  await page.goto('/politik/kalender?vy=manad&organ=KF&datum=2026-11-20')
  // Dagens datum är markerat, och dagarna från grannmånaderna är grå men visar sina sammanträden.
  await expect(page.locator('td[data-dag="2026-11-20"]')).toHaveClass(/idag/)
  await expect(page.locator('td[data-dag="2026-11-20"] [aria-current="date"]')).toBeVisible()
  await expect(page.locator('td[data-dag="2026-10-26"]')).toHaveClass(/utanfor/)
  await expect(chip(page, '2026-10-26').getByTestId('chiptext')).toHaveText('11:00 KF')

  const kf = chip(page, '2026-11-23')
  await expect(kf.getByTestId('chiptext')).toHaveText('13:15 KF')
  await expect(kf).toHaveAttribute('title', /^Kommunfullmäktige 23 november kl\. 13\.15/)
  await expect(kf).toHaveAccessibleName(/^Kommunfullmäktige 23 november kl\. 13\.15/)
  // Neutral bakgrund, texten i --ink och organets färg i en kantlinje på 3 px (--organ-kf = --series-1).
  const farger = await kf.evaluate((el) => {
    const rot = getComputedStyle(document.documentElement)
    const prov = document.createElement('span')
    document.body.append(prov)
    const losa = (v: string) => ((prov.style.color = v), getComputedStyle(prov).color)
    const svar = {
      text: getComputedStyle(el).color,
      kant: getComputedStyle(el).borderLeftColor,
      bredd: getComputedStyle(el).borderLeftWidth,
      ink: losa(rot.getPropertyValue('--ink')),
      serie: losa(rot.getPropertyValue('--series-1')),
    }
    prov.remove()
    return svar
  })
  expect(farger.text).toBe(farger.ink)
  expect(farger.kant).toBe(farger.serie)
  expect(farger.bredd).toBe('3px')

  // Inställt: överstruket och "inställt" för skärmläsare.
  await page.getByTestId('foregaende-period').click()
  await expect(titel(page)).toHaveText('Oktober 2026')
  const installt = chip(page, '2026-10-15')
  await expect(installt).toHaveAttribute('data-status', 'installt')
  await expect(installt).toHaveCSS('text-decoration-line', 'line-through')
  await expect(installt).toHaveAccessibleName(/^Kommunfullmäktige .*, inställt$/)

  // Ett hållet sammanträde med protokoll har en liten ikon.
  await page.goto('/politik/kalender?vy=manad&organ=KF&datum=2026-03-01')
  await expect(chip(page, '2026-03-23').getByTestId('protokollikon')).toBeVisible()
  await expect(chip(page, '2026-03-23')).toHaveAccessibleName(/protokollet är publicerat$/)
})

test('gamla adresser med vy=manad&manad=ÅÅÅÅ-MM fungerar (#269)', async ({ page }) => {
  await page.goto('/kalender?vy=manad&manad=2026-10&organ=KF')
  await expect(page).toHaveURL(/datum=2026-10-01/)
  await expect(page).not.toHaveURL(/manad=2026/)
  await expect(titel(page)).toHaveText('Oktober 2026')
  await expect(chip(page, '2026-10-26').getByTestId('chiptext')).toHaveText('11:00 KF')
})

test('pilarna stannar vid det första och det sista sammanträdet (#269)', async ({ page }) => {
  const k = await kalendern(page)
  const kf = k.handelser.filter((h) => h.organ.id === 'KF')
  await page.goto('/politik/kalender?vy=manad&organ=KF&datum=2026-11-20')
  const nasta = page.getByTestId('nasta-period')
  while (await nasta.isEnabled()) await nasta.click()
  await expect(page.getByTestId('manadsvy')).toHaveAttribute('data-manad', kf.at(-1)!.datum.slice(0, 7))
  const forega = page.getByTestId('foregaende-period')
  while (await forega.isEnabled()) await forega.click()
  await expect(page.getByTestId('manadsvy')).toHaveAttribute('data-manad', kf[0].datum.slice(0, 7))
  // Idag går tillbaka till dagens månad.
  await page.getByTestId('idag').click()
  await expect(titel(page)).toHaveText('November 2026')
})

test('hoppknapparna går till föregående och nästa sammanträde med hänsyn till organfiltret (#269)', async ({ page }) => {
  const k = await kalendern(page)
  await page.goto('/politik/kalender?vy=dag&organ=KF&datum=2026-11-20')
  await expect(titel(page)).toHaveText('Fredag 20 november 2026')
  await page.getByTestId('nasta-sammantrade').click()
  await expect(titel(page)).toHaveText('Måndag 23 november 2026')
  await expect(page.getByTestId('dagkort').getByTestId('sammantradesdetaljer')).toHaveCount(1)
  await page.getByTestId('nasta-sammantrade').click()
  await expect(titel(page)).toHaveText('Måndag 14 december 2026')
  await page.getByTestId('foregaende-sammantrade').click()
  await expect(page).toHaveURL(/datum=2026-11-23/)

  // Månadsvyn hoppar förbi månader utan sammanträden för det valda organet.
  for (const organ of ['KF', 'SKOL']) {
    const lista = k.handelser.filter((h) => h.organ.id === organ)
    const efter = lista.find((h) => h.datum > '2026-11-30')!
    const fore = lista.filter((h) => h.datum < '2026-11-01').at(-1)!
    await page.goto(`/politik/kalender?vy=manad&organ=${organ}&datum=2026-11-20`)
    await page.getByTestId('nasta-sammantrade').click()
    await expect(page).toHaveURL(new RegExp(`datum=${efter.datum}`))
    await page.goto(`/politik/kalender?vy=manad&organ=${organ}&datum=2026-11-20`)
    await page.getByTestId('foregaende-sammantrade').click()
    await expect(page).toHaveURL(new RegExp(`datum=${fore.datum}`))
  }
})

test('en dag med fler än tre sammanträden visar tre och "+N till", som öppnar dagvyn (#269)', async ({ page }) => {
  await andraKalendern(page, (k) => {
    const mall = k.handelser.find((h) => h.datum === '2026-11-23')!
    for (const [i, organ] of ['KS', 'SAM', 'SOC', 'SKOL'].entries()) {
      k.handelser.push({ ...mall, id: 900_000 + i, organ: { ...mall.organ, id: organ, namn: organ }, starttid: `0${8 + i}:00` })
    }
  })
  await page.goto('/politik/kalender?vy=manad&datum=2026-11-20')
  const dag = page.locator('td[data-dag="2026-11-23"]')
  const antal = (await kalendern(page)).handelser.filter((h) => h.datum === '2026-11-23').length + 4
  await expect(dag.getByTestId('chip')).toHaveCount(3)
  await expect(dag.getByTestId('flertext')).toHaveText(`+${antal - 3} till`)
  await dag.getByTestId('fler').click()
  await expect(page).toHaveURL(/vy=dag/)
  await expect(page).toHaveURL(/datum=2026-11-23/)
  await expect(page.getByTestId('block')).toHaveCount(antal)
})

test('veckovyn har ett tidsrutnät där krockande sammanträden står bredvid varandra (#269)', async ({ page }) => {
  await andraKalendern(page, (k) => {
    const mall = k.handelser.find((h) => h.datum === '2026-11-23')!
    // Bara de två påhittade sammanträdena den 24 november.
    k.handelser = k.handelser.filter((h) => h.datum !== '2026-11-24')
    k.handelser.push(
      { ...mall, id: 900_100, organ: { ...mall.organ, id: 'KS', namn: 'Kommunstyrelsen' }, datum: '2026-11-24', starttid: '09:00', sluttid: '12:00', sluttid_ungefarlig: false },
      { ...mall, id: 900_101, organ: { ...mall.organ, id: 'SOC', namn: 'Socialnämnden' }, datum: '2026-11-24', starttid: '10:00', sluttid: null, sluttid_ungefarlig: false },
    )
  })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/politik/kalender?vy=vecka&datum=2026-11-23')
  await expect(titel(page)).toHaveText('Vecka 48 · 23–29 november 2026')
  await expect(page.getByTestId('dagkolumn')).toHaveCount(7)
  const ks = page.locator('[data-testid="block"][data-sammantrade-id="900100"]')
  const soc = page.locator('[data-testid="block"][data-sammantrade-id="900101"]')
  await expect(ks).toHaveAttribute('data-kolumner', '2')
  await expect(soc).toHaveAttribute('data-kolumner', '2')
  const [a, b] = [(await ks.boundingBox())!, (await soc.boundingBox())!]
  expect(b.x).toBeGreaterThanOrEqual(a.x + a.width - 1)
  // Blocket går från start- till sluttid: 09–12 är tre timmar.
  expect(a.height).toBeGreaterThan(3 * 44 - 4)
  // Saknad sluttid: standardlängd och streckat slut. Fast sluttid: helt slut.
  await expect(soc).toHaveAttribute('data-osakert', 'true')
  await expect(soc).toHaveCSS('border-bottom-style', 'dashed')
  await expect(ks).not.toHaveCSS('border-bottom-style', 'dashed')
  await expect(ks).toHaveText(/09:00\s+KS/)

  // Rubriken för en dag öppnar dagvyn, som har samma rutnät i en kolumn och detaljkort bredvid.
  await page.locator('[data-testid="dagrubrik"][data-dag="2026-11-24"]').click()
  await expect(titel(page)).toHaveText('Tisdag 24 november 2026')
  await expect(page.getByTestId('dagkolumn')).toHaveCount(1)
  await expect(page.getByTestId('dagkort').getByTestId('sammantradesdetaljer')).toHaveCount(2)
  await expect(page.getByTestId('nasta-period')).toHaveAccessibleName('Nästa dag')
  await page.getByTestId('nasta-period').click()
  await expect(titel(page)).toHaveText('Onsdag 25 november 2026')
})

test('detaljpanelen öppnas från ett sammanträde, går att länka till och hanterar fokus (#269)', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/politik/kalender?vy=manad&organ=KF&datum=2026-12-01')
  const dec = chip(page, '2026-12-14')
  await dec.click()
  await expect(page).toHaveURL(/sammantrade=\d+/)
  const panel = page.getByRole('dialog', { name: 'Kommunfullmäktige' })
  await expect(panel).toBeVisible()
  await expect(panel).toBeFocused()
  await expect(panel).toContainText('måndag 14 december 2026')
  await expect(panel).toContainText('kl. 13.15–ca 17.15')
  await expect(panel.getByTestId('webbsandning')).toHaveText('Webb-tv')
  await expect(panel.getByTestId('ladda-ner-ics')).toHaveText('Lägg till i kalendern (.ics)')
  // Popover bredvid sammanträdet, inte ett blad nerifrån.
  const [p, c] = [(await panel.boundingBox())!, (await dec.boundingBox())!]
  expect(Math.abs(p.y - c.y)).toBeLessThan(400)
  expect(p.x >= c.x + c.width || p.x + p.width <= c.x).toBeTruthy()
  // Fokus stannar i panelen.
  for (let i = 0; i < 8; i++) await page.keyboard.press('Tab')
  expect(await page.evaluate(() => !!document.activeElement?.closest('[role="dialog"]'))).toBe(true)
  // Esc stänger, och fokus går tillbaka till chippet.
  await page.keyboard.press('Escape')
  await expect(panel).toHaveCount(0)
  await expect(page).not.toHaveURL(/sammantrade=/)
  await expect(dec).toBeFocused()

  // Länken till panelen: månaden med sammanträdet och panelen öppen. Stäng-knappen lämnar fokus vid chippet.
  const id = await dec.getAttribute('data-sammantrade-id')
  await page.goto(`/kalender?sammantrade=${id}`)
  await expect(titel(page)).toHaveText('December 2026')
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByTestId('stang-panel').click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page).toHaveURL(/datum=2026-12-14/)
  await expect(chip(page, '2026-12-14')).toBeFocused()

  // Ett hållet sammanträde länkar till sin sida med protokollet. Ett klick utanför stänger panelen.
  await page.goto('/politik/kalender?vy=manad&organ=KF&datum=2026-03-01')
  await chip(page, '2026-03-23').click()
  await expect(page.getByRole('dialog').getByTestId('sammantradets-sida')).toHaveAttribute('href', /\/politik\/sammantraden\/\d+$/)
  await page.mouse.click(5, 5)
  await expect(page.getByRole('dialog')).toHaveCount(0)

  // I veckovyn öppnar blocket samma panel.
  await page.goto('/politik/kalender?vy=vecka&organ=KF&datum=2026-12-14')
  await page.getByTestId('block').first().click()
  await expect(page.getByRole('dialog', { name: 'Kommunfullmäktige' })).toBeVisible()
})

test('på mobil är Lista standard, månaden har prickar och panelen är ett blad nerifrån (#269)', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/politik/kalender?organ=KF')
  await expect(page.getByTestId('vy-lista')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByTestId('kommande').getByTestId('kalenderhandelse')).toHaveCount(2)

  await page.getByTestId('vy-manad').click()
  await expect(titel(page)).toHaveText('November 2026')
  await expect(page.getByTestId('chip')).toHaveCount(0)
  await expect(page.locator('td[data-dag="2026-11-23"]').getByTestId('prick')).toHaveCount(1)
  // Ett tryck på en dag visar dagens sammanträden under rutnätet.
  await page.locator('td[data-dag="2026-11-23"] button').click()
  await expect(page).toHaveURL(/datum=2026-11-23/)
  await expect(page.locator('td[data-dag="2026-11-23"] button')).toHaveAttribute('aria-pressed', 'true')
  const dagens = page.getByTestId('dagens-sammantraden')
  await expect(dagens.getByRole('heading', { level: 3 }).first()).toHaveText('Måndag 23 november 2026')
  await expect(dagens.getByTestId('sammantradesdetaljer')).toHaveCount(1)
  // Hoppknapparna finns även här.
  await page.getByTestId('nasta-sammantrade').click()
  await expect(titel(page)).toHaveText('December 2026')
  await expect(dagens.getByTestId('sammantradesdetaljer')).toHaveAttribute('data-datum', '2026-12-14')

  // Panelen från en länk: ett blad längst ner.
  const k = await kalendern(page)
  const id = k.handelser.find((h) => h.organ.id === 'KF' && h.datum === '2026-12-14')!.id
  await page.goto(`/politik/kalender?vy=vecka&sammantrade=${id}`)
  const panel = page.getByRole('dialog')
  await expect(panel).toBeVisible()
  const ruta = (await panel.boundingBox())!
  expect(Math.round(ruta.y + ruta.height)).toBe(812)
  expect(Math.round(ruta.width)).toBe(375)
})

test('kalenderflödet är öppet och ges som text/calendar', async ({ request }) => {
  const svar = await request.get('/kalender/alla.ics')
  expect(svar.ok()).toBeTruthy()
  expect(svar.headers()['content-type']).toContain('text/calendar')
  const text = await svar.text()
  expect(text.startsWith('BEGIN:VCALENDAR\r\n')).toBeTruthy()
  expect(text).toContain('STATUS:CANCELLED')
  expect(text).toContain('TZID:Europe/Stockholm')
})

test('teckenförklaringen filtrerar och speglar organ i URL:en (#166)', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/kalender?vy=manad&datum=2026-11-01')
  const forklaring = page.getByTestId('teckenforklaring')
  await expect(forklaring.getByRole('button')).toHaveText([
    'KF Kommunfullmäktige',
    'KS Kommunstyrelsen',
    'SAM Samhällsnämnden',
    'SOC Socialnämnden',
    'SKOL Skolnämnden',
    'VAL Valnämnden',
    'OFN Överförmyndarnämnden',
  ])
  const organ = new Set(await page.getByTestId('chip').evaluateAll((l) => l.map((e) => e.dataset.organ)))
  expect(organ.size).toBeGreaterThan(1)

  const ks = forklaring.getByRole('button', { name: 'KS Kommunstyrelsen' })
  await ks.click()
  await expect(page).toHaveURL(/organ=KS/)
  await expect(ks).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByTestId('organfilter')).toHaveValue('KS')
  await expect(page.getByTestId('chip').first()).toBeVisible()
  expect(new Set(await page.getByTestId('chip').evaluateAll((l) => l.map((e) => e.dataset.organ)))).toEqual(new Set(['KS']))

  // Ett nytt klick på samma organ tar bort filtret.
  await ks.click()
  await expect(page).not.toHaveURL(/organ=/)
  await expect(ks).toHaveAttribute('aria-pressed', 'false')
  await expect(page.getByTestId('organfilter')).toHaveValue('')
  expect(new Set(await page.getByTestId('chip').evaluateAll((l) => l.map((e) => e.dataset.organ))).size).toBe(organ.size)
})

test('ett okänt organ får neutral markering och sitt id i versaler (#166)', async ({ page }) => {
  await andraKalendern(page, (k) => {
    const h = k.handelser.find((x) => x.datum.startsWith('2026-11')) as Kalenderhandelse
    k.handelser.push({ ...h, id: 999_999, organ: { ...h.organ, id: 'krf', namn: 'Krisledningsnämnden' } })
  })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/kalender?vy=manad&datum=2026-11-01')
  const okand = page.locator('[data-testid="chip"][data-organ="krf"]')
  await expect(okand.locator('[aria-hidden="true"]').first()).toHaveText(/KRF$/)
  const [kant, muted] = await okand.evaluate((el) => {
    const prov = document.createElement('span')
    document.body.append(prov)
    prov.style.color = 'var(--ink-muted)'
    const svar = [getComputedStyle(el).borderLeftColor, getComputedStyle(prov).color]
    prov.remove()
    return svar
  })
  expect(kant).toBe(muted)
})

// Sluten testlansering (#220): med ANONYM_LASNING=false kräver allt inloggning. Backend i e2e har öppen läsning,
// så svaret från /api/auth/metod byts ut.
async function stangdLasning(page: Page) {
  await page.route('**/api/auth/metod', (route) =>
    route.fulfill({ json: { google: true, test: true, anonym_lasning: false } }),
  )
}

test('inloggningssidan säger att det är en testversion när läsningen är stängd (#220)', async ({ page }) => {
  await stangdLasning(page)
  await page.goto('/politik/kalender')
  await expect(page.getByTestId('inloggningstext')).toHaveText(
    'Testversion för inbjudna. Vi sparar din e-postadress och ditt namn från Google för inloggningen.',
  )
  await expect(page.getByRole('link', { name: 'Logga in med Google' })).toBeVisible()
})

test('prenumerationen visas och fungerar även när läsningen är stängd (#291)', async ({ page }) => {
  await stangdLasning(page)
  expect((await page.request.post('/api/auth/test/lasare')).ok()).toBeTruthy()
  await page.goto('/politik/kalender?organ=KF&vy=lista')
  await expect(page.getByRole('heading', { name: 'Kalender', level: 1 })).toBeVisible()
  await expect(page.locator('[data-testid="kalenderhandelse"][data-datum="2026-12-14"]').getByTestId('ladda-ner-ics')).toBeVisible()

  const knapp = page.getByTestId('prenumerera-knapp')
  await expect(knapp).toBeVisible()
  await knapp.click()
  const pren = page.getByTestId('prenumerera')
  await expect(pren).toHaveAttribute('data-flode', 'kommunfullmaktige')
  await expect(pren.getByTestId('webcal')).toHaveAttribute('href', /^webcal:\/\/.+\/kalender\/kommunfullmaktige\.ics$/)
  await pren.getByTestId('kopiera').click()
  await expect(pren.getByTestId('kopierad')).toBeVisible()
  const lank = await page.evaluate(() => navigator.clipboard.readText())
  expect(lank).toMatch(/^http:\/\/.+\/kalender\/kommunfullmaktige\.ics$/)
  // Länken ger kalenderflödet. Att den fungerar utan inloggning testas i backend (test_oppna_routes.py).
  const flodet = await page.request.get(lank)
  expect(flodet.status()).toBe(200)
  expect(flodet.headers()['content-type']).toContain('text/calendar')
  expect(await flodet.text()).toContain('BEGIN:VCALENDAR')
})
