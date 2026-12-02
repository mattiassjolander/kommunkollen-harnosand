import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import {
  filtrera,
  gruppera,
  matchaDiarienummer,
  matchaRubrik,
  MAX_FORSLAG,
  type Sokforslag,
  type Textdel,
} from '../src/sokforslag'

// Sökförslag (#246): genvägar till sidor medan man skriver i sökrutorna, filtrerade i webbläsaren.

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
// Den markerade delen inom hakparenteser.
const visa = (d: Textdel[] | null) => d && d.map((x) => (x.markerad ? `[${x.text}]` : x.text)).join('')

test.describe('matchningen', () => {
  test('matchar början av varje ord, utan hänsyn till versaler', () => {
    expect(visa(matchaRubrik('Skolnämnden', 'skol'))).toBe('[Skol]nämnden')
    expect(visa(matchaRubrik('Svar på motion om ny skola', 'SKOLA'))).toBe('Svar på motion om ny [skola]')
    expect(matchaRubrik('Skolnämnden', 'nämnden')).toBeNull() // inte mitt i ett ord
    // Varje ord i frågan ska börja ett ord i rubriken, i vilken ordning som helst.
    expect(visa(matchaRubrik('Mattias Sjölander', 'sjö matt'))).toBe('[Matt]ias [Sjö]lander')
    expect(matchaRubrik('Mattias Sjölander', 'matt berg')).toBeNull()
    // Bindestreck och snedstreck skiljer ord.
    expect(visa(matchaRubrik('Budget- och verksamhetsplan', 'verk'))).toBe('Budget- och [verk]samhetsplan')
  })

  test('å, ä och ö är egna bokstäver', () => {
    expect(matchaRubrik('Alnö skola', 'ål')).toBeNull()
    expect(matchaRubrik('Ålsta förskola', 'al')).toBeNull()
    expect(matchaRubrik('Ostbanan', 'öst')).toBeNull()
    expect(matchaRubrik('Ärende om ängen', 'arende')).toBeNull()
    expect(visa(matchaRubrik('Ålsta förskola', 'ÅL'))).toBe('[Ål]sta förskola')
    expect(visa(matchaRubrik('Östra kyrkogården', 'östra'))).toBe('[Östra] kyrkogården')
  })

  test('diarienummer matchas från början', () => {
    expect(visa(matchaDiarienummer('KS 2025/12', 'KS 2025/1'))).toBe('[KS 2025/1]2')
    expect(visa(matchaDiarienummer('KS/2026-386', 'ks/2026-3'))).toBe('[KS/2026-3]86')
    // Mellanslag kring / och - spelar ingen roll, som i den fulla sökningen.
    expect(visa(matchaDiarienummer('KS/2026-386', 'ks / 2026 - 38'))).toBe('[KS/2026-38]6')
    expect(matchaDiarienummer('KS/2026-386', '2026-386')).toBeNull()
    expect(matchaDiarienummer('SKN/2026-717', 'ks/2026')).toBeNull()
  })

  const lista: Sokforslag[] = [
    { typ: 'arende', rubrik: 'Skolskjuts, äldre', lank: '/a/1', datum: '2025-03-01', diarienummer: ['SKN/2025-10'] },
    { typ: 'arende', rubrik: 'Skolans lokaler', lank: '/a/2', datum: '2026-10-01', diarienummer: ['SKN/2026-717'] },
    { typ: 'styrande_dokument', rubrik: 'Skolplan', lank: '/d/1' },
    { typ: 'organ', rubrik: 'Skolnämnden', lank: '/politik?organ=SKOL' },
    { typ: 'ledamot', rubrik: 'Anna Skoglund', lank: '/l/2' },
    { typ: 'ledamot', rubrik: 'Skott Berg', lank: '/l/1' },
    { typ: 'ledamot', rubrik: 'Bo Ek', lank: '/l/3' },
  ]

  test('grupperade som ledamöter, organ, styrande dokument och ärenden, nyaste ärendet först', () => {
    const t = filtrera(lista, 'sko')
    expect(t.map((x) => x.forslag.lank)).toEqual(['/l/1', '/l/2', '/politik?organ=SKOL', '/d/1', '/a/2', '/a/1'])
    expect(gruppera(t).map((g) => [g.namn, g.traffar.length])).toEqual([
      ['Ledamöter', 2],
      ['Organ', 1],
      ['Styrande dokument', 1],
      ['Ärenden', 2],
    ])
    // Ett ärende hittas på diarienumret, med den delen markerad.
    const [dnr] = filtrera(lista, 'skn/2026')
    expect(dnr.forslag.lank).toBe('/a/2')
    expect(visa(dnr.diarienummer)).toBe('[SKN/2026]-717')
    // Minst två tecken.
    expect(filtrera(lista, 's')).toEqual([])
  })

  test('högst 8 förslag', () => {
    const manga: Sokforslag[] = Array.from({ length: 20 }, (_, i) => ({
      typ: 'arende',
      rubrik: `Budget ${i}`,
      lank: `/a/${i}`,
      datum: `2026-01-${String(i + 1).padStart(2, '0')}`,
    }))
    const t = filtrera([...manga, { typ: 'ledamot', rubrik: 'Bo Budgetsson', lank: '/l/1' }], 'budget')
    expect(t).toHaveLength(MAX_FORSLAG)
    expect(t[0].forslag.lank).toBe('/l/1')
    expect(t[1].forslag.datum).toBe('2026-01-20')
  })
})

test.describe('sökrutorna', () => {
  let forslag: Sokforslag[] = []

  test.beforeAll(async ({ request }) => {
    test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll och bygger sökindexet
    expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
    expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()
    forslag = (await (await request.get(`${api}/api/sok/forslag`)).json()).forslag
  })

  test('förslag medan man skriver, med tangenterna och utan sökanrop', async ({ page }) => {
    const anrop: string[] = []
    page.on('request', (r) => {
      if (new URL(r.url()).pathname.startsWith('/api/sok')) anrop.push(new URL(r.url()).pathname)
    })
    await page.goto('/')
    const falt = page.getByTestId('sokruta')
    await falt.focus()
    await falt.pressSequentially('lennart mo')

    const lista = page.getByRole('listbox', { name: 'Sökförslag' })
    await expect(lista).toBeVisible()
    await expect(falt).toHaveAttribute('aria-expanded', 'true')
    const rad = lista.getByRole('option', { name: /Lennart Molin/ })
    await expect(rad).toBeVisible()
    await expect(rad.locator('mark')).toHaveText(['Lennart', 'Mo'])
    await expect(lista.getByRole('group', { name: 'Ledamöter' })).toBeVisible()
    await expect(page.getByTestId('sokforslag-antal')).toHaveText(/\d+ sökförslag/)
    await expect(lista.getByTestId('sokforslag-alla')).toHaveText('Sök på ”lennart mo” i allt')

    // Listan hämtades en gång, och skrivandet gav inga sökningar.
    expect(anrop).toEqual(['/api/sok/forslag'])

    // Pil ned markerar första förslaget, Esc stänger listan.
    await falt.press('ArrowDown')
    const forsta = lista.getByRole('option').first()
    await expect(forsta).toHaveAttribute('aria-selected', 'true')
    await expect(falt).toHaveAttribute('aria-activedescendant', (await forsta.getAttribute('id'))!)
    await falt.press('Escape')
    await expect(lista).toBeHidden()
    await expect(falt).toHaveAttribute('aria-expanded', 'false')
    await expect(falt).toHaveValue('lennart mo')

    // Pil ned öppnar igen med första förslaget markerat, och Enter öppnar det.
    await falt.press('ArrowDown')
    await expect(lista).toBeVisible()
    await expect(forsta).toHaveAttribute('aria-selected', 'true')
    const namn = (await forsta.locator('.rubrik').textContent())!.trim()
    await falt.press('Enter')
    await expect(page).toHaveURL(/\/politik\/ledamoter\/\d+$/)
    await expect(page.getByRole('heading', { level: 1 })).toContainText(namn)
    expect(anrop).toEqual(['/api/sok/forslag'])
  })

  test('Enter utan markering och raden "Sök på" kör den vanliga sökningen', async ({ page }) => {
    await page.goto('/')
    const falt = page.getByTestId('sokruta')
    await falt.fill('budget')
    await expect(page.getByTestId('sokforslag')).toBeVisible()
    await falt.press('Enter')
    await expect(page).toHaveURL(/\/sok\?q=budget$/)
    // Bara sidans egen ruta: sidhuvudets visas inte på sidan Sök (#251).
    await expect(page.getByTestId('sokforslag')).toHaveCount(1)
    await expect(page.getByTestId('sokforslag')).toBeHidden()

    // Rutan på sidan Sök har samma förslag. Pil upp går till sista raden, "Sök på … i allt".
    const sokfalt = page.getByTestId('sokfalt')
    await sokfalt.fill('förskola')
    await sokfalt.press('ArrowUp')
    const alla = page.getByTestId('sokforslag-alla').last()
    await expect(alla).toHaveAttribute('aria-selected', 'true')
    await sokfalt.press('Enter')
    await expect(page).toHaveURL(/\/sok\?q=f%C3%B6rskola$/)
  })

  test('ett diarienummer ger ärendet, och klick öppnar sidan', async ({ page }) => {
    const arende = forslag.find((f) => f.typ === 'arende' && f.diarienummer?.length)
    expect(arende).toBeTruthy()
    const dnr = arende!.diarienummer![0]
    await page.goto('/sok')
    const falt = page.getByTestId('sokfalt')
    await falt.fill(dnr.slice(0, dnr.length - 1))
    const rad = page.getByRole('option', { name: new RegExp(dnr.slice(0, 4)) }).first()
    await expect(rad).toHaveAttribute('data-typ', 'arende')
    await expect(rad.locator('mark').first()).toHaveText(dnr.slice(0, dnr.length - 1))
    await rad.click()
    await expect(page).toHaveURL(/\/politik\/arenden\/\d+$/)
  })

  test('axe utan fel med listan öppen, i ljust och mörkt läge', async ({ page }) => {
    for (const tema of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme: tema })
      await page.goto('/')
      await page.getByTestId('sokruta').fill('skol')
      await page.getByTestId('sokruta').press('ArrowDown')
      await expect(page.getByTestId('sokforslag').first()).toBeVisible()
      const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
      expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
    }
  })
})
