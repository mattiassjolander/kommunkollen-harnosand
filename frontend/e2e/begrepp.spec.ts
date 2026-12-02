import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { BEGREPP, delaText, iBokstavsordning } from '../src/begrepp'

// Begreppsförklaringar (#236): svåra ord i ekonomi, politik och planering förklaras vid hover och på /begrepp.

// Startlistan i issuen, och begrepp som tillkommit senare. Varje begrepp ska finnas med.
const STARTLISTA = [
  'likviditet',
  'soliditet',
  'soliditet inklusive pensionsförpliktelser',
  'balanskrav',
  'årets resultat',
  'resultatutjämningsreserv',
  'nettokostnad',
  'skatteintäkter och generella statsbidrag',
  'kommunalekonomisk utjämning',
  'skattesats',
  'investeringar',
  'självfinansieringsgrad',
  'avskrivningar',
  'pensionsskuld',
  'ansvarsförbindelse',
  'budget',
  'utfall',
  'prognos',
  'budgetavvikelse',
  'kommunfullmäktige',
  'kommunstyrelse',
  'nämnd',
  'presidium',
  'ledamot',
  'ersättare',
  'tjänstgörande ersättare',
  'motion',
  'medborgarförslag',
  'interpellation',
  'enkel fråga',
  'yrkande',
  'votering',
  'reservation',
  'protokollsanteckning',
  'återremiss',
  'bordläggning',
  'beredning',
  'justering',
  'direktjustering',
  'jäv',
  'delegationsbeslut',
  'revision',
  'ansvarsfrihet',
  'detaljplan',
  'planprogram',
  'samråd',
  'granskning (planering)',
  'laga kraft',
  // Skedena för detaljplaner (#237).
  'antagande (planering)',
  'överklagande',
]

test.describe('begrepp.ts', () => {
  test('varje begrepp har en förklaring och en källa', () => {
    expect(BEGREPP.length).toBeGreaterThan(0)
    for (const b of BEGREPP) {
      expect(b.forklaring.trim().length, b.ord).toBeGreaterThan(20)
      expect(b.forklaring.trim(), b.ord).toMatch(/\.$/)
      expect(b.kalla.namn.trim().length, b.ord).toBeGreaterThan(0)
      if (b.kalla.url) expect(b.kalla.url, b.ord).toMatch(/^https:\/\//)
    }
  })

  test('startlistan finns med, och id och ordformer är unika', () => {
    expect(BEGREPP.map((b) => b.ord).sort()).toEqual([...STARTLISTA].sort())
    const id = BEGREPP.map((b) => b.id)
    expect(new Set(id).size).toBe(id.length)
    for (const i of id) expect(i).toMatch(/^[a-z0-9-]+$/)
    // En ordform får bara höra till ett begrepp, annars blir det oklart vilken förklaring som visas.
    const former = BEGREPP.flatMap((b) => b.former.map((f) => f.toLocaleLowerCase('sv')))
    expect(former.filter((f, i) => former.indexOf(f) !== i)).toEqual([])
  })

  test('bokstavsordningen följer svenska alfabetet', () => {
    const ord = iBokstavsordning().map((b) => b.ord)
    expect(ord[0]).toBe('ansvarsfrihet')
    expect(ord.indexOf('återremiss')).toBeGreaterThan(ord.indexOf('votering'))
    expect(ord.indexOf('årets resultat')).toBeLessThan(ord.indexOf('återremiss'))
  })

  test('delaText hittar begreppen i en text och behåller texten som den står', () => {
    const delar = delaText('Soliditet kommun, (%)')
    expect(delar.map((d) => d.text).join('')).toBe('Soliditet kommun, (%)')
    expect(delar[0]).toMatchObject({ text: 'Soliditet', begrepp: { id: 'soliditet' } })
    expect(delar[1]).toEqual({ text: ' kommun, (%)' })

    // Den längsta formen vinner.
    const inkl = delaText('Soliditet inklusive pensionsförpliktelser, %')
    expect(inkl[0]).toMatchObject({ text: 'Soliditet inklusive pensionsförpliktelser', begrepp: { id: 'soliditet-inklusive-pensionsforpliktelser' } })

    // Böjda former, och flera begrepp i samma text.
    const flera = delaText('Årets resultat som andel av skatt och generella statsbidrag')
    expect(flera.filter((d) => d.begrepp).map((d) => d.begrepp!.id)).toEqual([
      'arets-resultat',
      'skatteintakter-och-generella-statsbidrag',
    ])

    // Bara hela ord: sammansättningar som nettokostnadsandel förklaras inte som nettokostnad.
    expect(delaText('Nettokostnadsandel')).toEqual([{ text: 'Nettokostnadsandel' }])
    expect(delaText('Budgetförslag')).toEqual([{ text: 'Budgetförslag' }])
    expect(delaText('')).toEqual([])
  })

  test('granskning i revisionens mening förklaras inte som planens granskning', () => {
    expect(delaText('Revisionens granskning').filter((d) => d.begrepp).map((d) => d.begrepp!.id)).toEqual(['revision'])
  })
})

// Söm 2: i webbläsaren.

const api = `http://127.0.0.1:${API_PORT}`
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test.describe('i webbläsaren', () => {
  test.beforeAll(async ({ request }) => {
    test.setTimeout(300_000) // insamlingen tolkar ett femtiotal protokoll
    expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
    expect((await request.post(`${api}/api/insamlingar`)).ok()).toBeTruthy()
  })

  async function axe(page: Page) {
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
  }

  const soliditetskort = (page: Page) => page.locator('[data-testid="statkort"][data-matt="kolada:N03106"]')

  test('översikten: soliditet är märkt och förklaras vid hover', async ({ page }) => {
    await page.goto('/')
    const ord = soliditetskort(page).getByTestId('begrepp')
    await expect(ord).toHaveText('Soliditet')
    await expect(ord).toHaveAttribute('data-begrepp', 'soliditet')
    const tips = page.getByRole('tooltip')
    await expect(tips).toHaveCount(0)

    await ord.hover()
    await expect(tips).toBeVisible()
    await expect(tips).toContainText('eget kapital')
    await expect(tips).toContainText('Källa: Kolada')

    // Esc stänger förklaringen.
    await page.keyboard.press('Escape')
    await expect(tips).toHaveCount(0)
  })

  test('översikten: förklaringen visas vid tangentbordsfokus och beskriver länken', async ({ page }) => {
    await page.goto('/')
    const lank = soliditetskort(page).getByRole('heading').getByRole('link')
    await expect(lank).toHaveAccessibleDescription(/eget kapital/)
    await lank.focus()
    await expect(page.getByRole('tooltip')).toBeVisible()
    await expect(page.getByRole('tooltip')).toContainText('eget kapital')
    await page.keyboard.press('Escape')
    await expect(page.getByRole('tooltip')).toHaveCount(0)
    await expect(lank).toBeFocused()
  })

  test('bara första förekomsten av ett begrepp i en vy är märkt', async ({ page }) => {
    await page.goto('/ekonomi')
    await expect(page.getByTestId('huvudtal').getByTestId('statkort')).toHaveCount(5)
    const markerade = await page.getByTestId('begrepp').evaluateAll((el) => el.map((e) => e.getAttribute('data-begrepp')))
    expect(markerade.length).toBeGreaterThan(0)
    expect(new Set(markerade).size).toBe(markerade.length)
  })

  test('ett begrepp utanför en länk är en knapp som visar förklaringen vid fokus och tryck', async ({ page }) => {
    await page.goto('/ekonomi')
    const knapp = page.getByRole('button').and(page.getByTestId('begrepp')).first()
    await expect(knapp).toBeVisible()
    await expect(knapp).toHaveAccessibleDescription(/\S/)
    await knapp.focus()
    await expect(page.getByRole('tooltip')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('tooltip')).toHaveCount(0)
    await knapp.click()
    await expect(page.getByRole('tooltip')).toBeVisible()
    await axe(page)
  })

  test('/begrepp listar alla begrepp i bokstavsordning och nås från sidfoten', async ({ page }) => {
    await page.goto('/')
    await page.getByRole('contentinfo').getByRole('link', { name: 'Begrepp' }).click()
    await expect(page).toHaveURL(/\/begrepp$/)
    await expect(page.getByRole('heading', { name: 'Begrepp', level: 1 })).toBeVisible()
    await expect(page).toHaveTitle('Begrepp · Kommunkollen Härnösand')
    const ord = page.getByTestId('begreppsord')
    await expect(ord).toHaveCount(BEGREPP.length)
    await expect(ord).toHaveText(iBokstavsordning().map((b) => b.ord.charAt(0).toLocaleUpperCase('sv') + b.ord.slice(1)))
    const soliditet = page.locator('[data-testid="begreppspost"][data-begrepp="soliditet"]')
    await expect(soliditet).toContainText('eget kapital')
    await expect(soliditet.getByRole('link', { name: 'Kolada' })).toHaveAttribute('href', /kolada\.se/)
    // Varje begrepp har ett ankare, så att en förklaring kan länkas.
    await page.goto('/begrepp#soliditet')
    await expect(page.locator('#soliditet')).toBeInViewport()
  })

  test('axe: översikten med en förklaring öppen', async ({ page }) => {
    await page.goto('/')
    await soliditetskort(page).getByTestId('begrepp').hover()
    await expect(page.getByRole('tooltip')).toBeVisible()
    await axe(page)
  })
})
