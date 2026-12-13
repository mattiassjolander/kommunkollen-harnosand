import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { WCAG } from './wcag'

// Högtidsteman i gränssnittet (issue #70). Datumet styrs med Playwrights klocka.

async function oppnaDen(page: Page, iso: string, sokvag = '/') {
  await page.clock.setFixedTime(new Date(iso))
  await page.goto(sokvag)
  await expect(page.getByTestId('statusindikator')).toBeVisible()
}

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

/** Färger som temat aldrig får ändra (accent, navigering, partier, diagram, status). */
async function skyddadeFarger(page: Page) {
  return page.evaluate(() => {
    const s = getComputedStyle(document.documentElement)
    const namn = [
      '--accent',
      '--accent-wash',
      '--nav',
      '--sidhuvud',
      '--sidhuvud-ink',
      '--parti-s',
      '--parti-m',
      '--parti-sd',
      '--parti-c',
      '--parti-v',
      '--parti-kd',
      '--parti-l',
      '--parti-mp',
      '--series-1',
      '--series-8',
      '--status-good',
      '--status-warning',
      '--status-critical',
    ]
    return {
      tokens: Object.fromEntries(namn.map((n) => [n, s.getPropertyValue(n).trim()])),
      nav: getComputedStyle(document.querySelector('.nav')!).backgroundColor,
    }
  })
}

for (const lage of ['light', 'dark'] as const) {
  test(`jul: stjärnan vid logotypen och "God jul" i sidhuvudet, ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: lage, reducedMotion: 'reduce' })
    await oppnaDen(page, '2026-11-24T12:00:00+01:00')
    await expect(page.getByTestId('hogtidsrad')).toHaveCount(0)
    await expect(page.getByTestId('hogtidssymbol')).toHaveCount(0)
    const fore = await skyddadeFarger(page)

    await oppnaDen(page, '2026-12-25T08:00:00+01:00')
    const rad = page.getByTestId('hogtidsrad')
    await expect(rad).toHaveText('God jul')
    await expect(rad).toHaveAttribute('data-tema', 'jul')
    const symbol = page.getByTestId('hogtidssymbol')
    await expect(symbol).toHaveAttribute('data-symbol', 'stjarnan')
    await expect(symbol).toHaveAttribute('aria-hidden', 'true')

    // Symbolen är högst 24 px.
    const ruta = (await symbol.boundingBox())!
    expect(ruta.width).toBeLessThanOrEqual(24)
    expect(ruta.height).toBeLessThanOrEqual(24)

    // Inget annat ändras av temat.
    expect(await skyddadeFarger(page)).toEqual(fore)

    // Kontrast: raden mot sidhuvudet (text, 4,5:1) och symbolen mot navigeringen (grafik, 3:1).
    const farger = await page.evaluate(() => {
      const rad = document.querySelector('[data-testid="hogtidsrad"]')!
      const ikon = document.querySelector('[data-testid="hogtidssymbol"] .ikon')!
      return {
        text: getComputedStyle(rad).color,
        sidhuvud: getComputedStyle(document.querySelector('.sidhuvud')!).backgroundColor,
        ikon: getComputedStyle(ikon).backgroundColor,
        nav: getComputedStyle(document.querySelector('.nav')!).backgroundColor,
        animationer: document.getAnimations().length,
      }
    })
    expect(kontrast(farger.text, farger.sidhuvud)).toBeGreaterThanOrEqual(4.5)
    expect(kontrast(farger.ikon, farger.nav)).toBeGreaterThanOrEqual(3)
    expect(farger.animationer).toBe(0)

    await page.screenshot({ path: `test-results/hogtid-jul-${lage}.png` })

    // Annandag jul är sista dagen.
    await oppnaDen(page, '2026-12-27T08:00:00+01:00')
    await expect(page.getByTestId('hogtidsrad')).toHaveCount(0)
  })
}

test('Härnösands dag: antal år och källan i en tooltip', async ({ page }) => {
  await oppnaDen(page, '2026-03-11T09:00:00+01:00')
  const text = page.getByTestId('hogtidsrad-text')
  await expect(text).toContainText('Härnösand fick sina stadsprivilegier i dag för 441 år sedan (1585)')
  await expect(page.getByTestId('hogtidssymbol')).toHaveAttribute('data-symbol', 'vagen')
  const kalla = page.getByTestId('hogtidsrad-kalla')
  await expect(kalla).toBeHidden()
  await text.focus()
  await expect(kalla).toBeVisible()
  await expect(kalla).toHaveText(
    'Den 11 mars 1585 fick Härnösand sina stadsprivilegier av Johan III. Det är den dag som brukar firas.',
  )
  await expect(text).toHaveAccessibleDescription(/Johan III/)
})

test('nedräkningen till Härnösands dag visas utan symbol', async ({ page }) => {
  await oppnaDen(page, '2026-03-01T09:00:00+01:00')
  await expect(page.getByTestId('hogtidsrad')).toHaveText(
    '10 dagar kvar till Härnösands dag – 441 år sedan stadsprivilegierna',
  )
  await expect(page.getByTestId('hogtidssymbol')).toHaveCount(0)
})

test('valdagen länkar till val.se', async ({ page }) => {
  await oppnaDen(page, '2026-09-13T09:00:00+02:00')
  const rad = page.getByTestId('hogtidsrad')
  await expect(rad).toContainText('I dag är det val')
  await expect(rad.getByRole('link', { name: 'val.se' })).toHaveAttribute('href', 'https://www.val.se/')
  await expect(page.getByTestId('hogtidssymbol')).toHaveAttribute('data-symbol', 'valsedel')
})

test('"Visa inte teman" stänger av temat och valet sparas', async ({ page }) => {
  await oppnaDen(page, '2026-12-25T10:00:00+01:00')
  await expect(page.getByTestId('hogtidsrad')).toHaveText('God jul')
  const knapp = page.getByTestId('visa-teman')
  await expect(knapp).toHaveText('Visa inte teman')
  await knapp.click()
  await expect(page.getByTestId('hogtidsrad')).toHaveCount(0)
  await expect(page.getByTestId('hogtidssymbol')).toHaveCount(0)
  await expect(knapp).toHaveText('Visa teman')

  await page.reload()
  await expect(page.getByTestId('statusindikator')).toBeVisible()
  await expect(page.getByTestId('visa-teman')).toHaveText('Visa teman')
  await expect(page.getByTestId('hogtidsrad')).toHaveCount(0)

  // Förhandsvisning gäller ändå.
  await page.goto('/?tema=lucia')
  await expect(page.getByTestId('hogtidsrad')).toHaveText('Glad lucia')

  await page.goto('/')
  await page.getByTestId('visa-teman').click()
  await expect(page.getByTestId('hogtidsrad')).toHaveText('God jul')
})

test('?tema= förhandsvisar ett tema oavsett datum och ?tema=inget stänger av', async ({ page }) => {
  await oppnaDen(page, '2026-11-24T12:00:00+01:00', '/?tema=jul')
  await expect(page.getByTestId('hogtidsrad')).toHaveText('God jul')
  await expect(page.getByTestId('hogtidssymbol')).toHaveAttribute('data-symbol', 'stjarnan')

  const forvantat: Record<string, [string, string | null]> = {
    nyar: ['Gott nytt år', 'gnistor'],
    pask: ['Glad påsk', 'agg'],
    nationaldagen: ['Sveriges nationaldag', 'flagga'],
    midsommar: ['Glad midsommar', 'blomkrans'],
    lucia: ['Glad lucia', 'ljus'],
  }
  for (const [namn, [text, symbol]] of Object.entries(forvantat)) {
    await page.goto(`/?tema=${namn}`)
    await expect(page.getByTestId('hogtidsrad')).toHaveText(text)
    await expect(page.getByTestId('hogtidssymbol')).toHaveAttribute('data-symbol', symbol!)
  }

  await page.goto('/?tema=nedrakning&datum=2026-03-01')
  await expect(page.getByTestId('hogtidsrad')).toHaveText(
    '10 dagar kvar till Härnösands dag – 441 år sedan stadsprivilegierna',
  )

  await page.clock.setFixedTime(new Date('2026-12-24T10:00:00+01:00'))
  await page.goto('/?tema=inget')
  await expect(page.getByTestId('statusindikator')).toBeVisible()
  await expect(page.getByTestId('hogtidsrad')).toHaveCount(0)
  await expect(page.getByTestId('hogtidssymbol')).toHaveCount(0)
})

test('symbolerna i mörkt läge håller kontrasten mot navigeringen', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  for (const namn of ['nyar', 'pask', 'midsommar', 'valdagen', 'lucia', 'harnosandsdag']) {
    await page.goto(`/?tema=${namn}`)
    await expect(page.getByTestId('hogtidssymbol')).toBeVisible()
    const [linje, nav] = await page.evaluate(() => {
      const el = document.querySelector('[data-testid="hogtidssymbol"] .linje, [data-testid="hogtidssymbol"] .ikon')!
      const s = getComputedStyle(el)
      return [
        el.classList.contains('ikon') ? s.backgroundColor : s.stroke,
        getComputedStyle(document.querySelector('.nav')!).backgroundColor,
      ]
    })
    expect(kontrast(linje, nav), namn).toBeGreaterThanOrEqual(3)
  }
})

// Advent och jul (#332): tomteluvan på H i logotypen, ljusstaken vid Kommunkollen och paketen på julafton.
test.describe('advent och jul', () => {
  const MOBIL = { width: 375, height: 812 }
  const luva = (page: Page) => page.getByTestId('tomteluva')
  const stake = (page: Page) => page.getByTestId('hogtidssymbol').getByTestId('adventsljusstake')
  const radstake = (page: Page) => page.getByTestId('hogtidsrad').getByTestId('adventsljusstake')

  async function forhandsvisa(page: Page, datum: string, sokvag = '/ekonomi') {
    await page.goto(`${sokvag}?tema=advent&datum=${datum}`)
    await expect(page.getByTestId('statusindikator')).toBeVisible()
  }

  test('2026 dag för dag: luvan, antalet ljus, raden och paketen', async ({ page }) => {
    // datum, luva, tända ljus, rad, paket
    const dagar: [string, boolean, number, string | null, boolean][] = [
      ['2026-11-28', false, 0, null, false],
      ['2026-11-29', false, 1, 'Första advent', false],
      ['2026-11-30', false, 1, null, false],
      ['2026-12-01', true, 1, null, false],
      ['2026-12-12', true, 2, null, false],
      ['2026-12-13', true, 3, 'Glad lucia och tredje advent', false],
      ['2026-12-20', true, 4, 'Fjärde advent', false],
      ['2026-12-24', true, 4, 'God jul', true],
      ['2028-12-01', true, 0, null, false],
      ['2028-12-24', true, 4, 'God jul', true],
    ]
    for (const [datum, medLuva, ljus, text, paket] of dagar) {
      // Samma med dagens datum som med förhandsvisningen.
      for (const visa of [() => oppnaDen(page, `${datum}T12:00:00+01:00`), () => forhandsvisa(page, datum)]) {
        await visa()
        await expect(luva(page), datum).toHaveCount(medLuva ? 1 : 0)
        await expect(page.getByTestId('hogtidssymbol'), datum).toHaveCount(ljus ? 1 : 0)
        if (ljus) await expect(stake(page), datum).toHaveAttribute('data-ljus', String(ljus))
        await expect(page.getByTestId('hogtidsrad'), datum).toHaveCount(text ? 1 : 0)
        if (text) await expect(page.getByTestId('hogtidsrad'), datum).toHaveText(text)
        await expect(page.getByTestId('julpaket'), datum).toHaveCount(paket ? 1 : 0)
      }
    }
  })

  test('25 december har stjärnan och raden som förut, utan luva, ljusstake och paket', async ({ page }) => {
    await oppnaDen(page, '2026-12-25T12:00:00+01:00')
    await expect(page.getByTestId('hogtidsrad')).toHaveText('God jul')
    await expect(page.getByTestId('hogtidssymbol')).toHaveAttribute('data-symbol', 'stjarnan')
    for (const id of ['tomteluva', 'adventsljusstake', 'julpaket']) await expect(page.getByTestId(id)).toHaveCount(0)
  })

  for (const bredd of [1000, 1280, 375]) {
    test(`luvan och ljusstaken ryms och flyttar ingenting, ${bredd} px`, async ({ page }) => {
      await page.setViewportSize({ width: bredd, height: 812 })
      const oppnaMeny = async () => {
        if (bredd > 900) return
        await page.getByTestId('menyknapp').click()
        await expect(page.locator('#navigering')).toBeVisible()
      }
      // Överkanten och vänsterkanten på logotypen, Kommunkollen och menyn, när typsnittet är laddat.
      const platser = () =>
        page.evaluate(async () => {
          await document.fonts.ready
          return ['[data-testid="platslogotyp"]', '.namn', '.lista'].map((v) => {
            const r = document.querySelector(v)!.getBoundingClientRect()
            return [r.x, r.y]
          })
        })
      await page.goto('/ekonomi?tema=inget')
      await expect(page.getByTestId('statusindikator')).toBeVisible()
      await oppnaMeny()
      const utan = await platser()
      await forhandsvisa(page, '2026-12-20')
      await oppnaMeny()
      expect(await platser()).toEqual(utan)

      const nav = (await page.locator('#navigering').boundingBox())!
      const logotyp = (await page.getByTestId('platslogotyp').boundingBox())!
      const namn = (await page.locator('.namn').boundingBox())!
      const s = (await stake(page).boundingBox())!
      const l = (await luva(page).boundingBox())!
      expect(logotyp.width).toBe(bredd > 900 ? 160 : 120)
      // Ljusstaken är 40 × 32 px, till höger om Kommunkollen och innanför navigeringens marginal.
      expect([Math.round(s.width), Math.round(s.height)]).toEqual([40, 32])
      expect(s.x).toBeGreaterThanOrEqual(namn.x + namn.width)
      expect(s.x + s.width).toBeLessThanOrEqual(nav.x + nav.width - 16)
      expect(s.y).toBeGreaterThanOrEqual(logotyp.y + logotyp.height)
      // Luvan följer logotypens storlek och når strax utanför dess övre vänstra hörn.
      expect(await luva(page).evaluate((el) => parseFloat(getComputedStyle(el).width))).toBeCloseTo(logotyp.width * 0.15, 1)
      expect(l.x).toBeLessThan(logotyp.x)
      expect(l.y).toBeLessThan(logotyp.y)
      expect(l.x).toBeGreaterThan(nav.x)
      expect(l.y).toBeGreaterThan(nav.y)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(bredd)
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0)
    })
  }

  test('mobil: ljusstaken står i raden, och dagar utan rad visas inget i sidhuvudet', async ({ page }) => {
    await page.setViewportSize(MOBIL)
    for (const datum of ['2026-11-29', '2026-12-13', '2026-12-24', '2027-12-13']) {
      await forhandsvisa(page, datum)
      await expect(radstake(page), datum).toBeVisible()
      // Raden är en enda textrad och sidan skrollar inte i sidled.
      const rad = page.getByTestId('hogtidsrad-text')
      expect((await rad.boundingBox())!.height, datum).toBeLessThan(30)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
    }
    await forhandsvisa(page, '2026-12-12')
    await expect(page.getByTestId('hogtidsrad')).toHaveCount(0)
    await expect(page.getByTestId('sidhuvud').getByTestId('adventsljusstake')).toHaveCount(0)

    // På bred skärm syns ljusstaken vid ordmärket, så raden har bara texten.
    await page.setViewportSize({ width: 1280, height: 812 })
    await forhandsvisa(page, '2026-12-13')
    await expect(radstake(page)).toBeHidden()
    await expect(stake(page)).toBeVisible()
  })

  test('ljusens höjd skiljer sig synligt i navigeringen och i raden', async ({ page }) => {
    const hojder = (rot: string) =>
      page
        .locator(`[data-testid="${rot}"] rect.ljus`)
        .evaluateAll((r) => r.map((e) => e.getBoundingClientRect().height))
    for (const [bredd, rot] of [
      [1280, 'hogtidssymbol'],
      [375, 'hogtidsrad'],
    ] as const) {
      await page.setViewportSize({ width: bredd, height: 812 })
      await forhandsvisa(page, '2026-11-29')
      expect(new Set((await hojder(rot)).map((h) => h.toFixed(1))).size).toBe(1)
      await forhandsvisa(page, '2026-12-20')
      const h = await hojder(rot)
      expect(h).toHaveLength(4)
      for (let i = 1; i < 4; i++) expect(h[i] - h[i - 1], `${rot} ljus ${i + 1}`).toBeGreaterThanOrEqual(2)
    }
  })

  test('"Visa inte teman" och ?tema=inget döljer luvan, ljusstaken, paketen och raden', async ({ page }) => {
    const ids = ['tomteluva', 'adventsljusstake', 'julpaket', 'hogtidsrad', 'hogtidssymbol']
    await oppnaDen(page, '2026-12-24T10:00:00+01:00')
    await expect(page.getByTestId('julpaket')).toBeVisible()
    await page.getByTestId('visa-teman').click()
    for (const id of ids) await expect(page.getByTestId(id)).toHaveCount(0)
    await page.getByTestId('visa-teman').click()
    await expect(luva(page)).toBeVisible()
    await page.goto('/?tema=inget')
    await expect(page.getByTestId('statusindikator')).toBeVisible()
    for (const id of ids) await expect(page.getByTestId(id)).toHaveCount(0)
  })

  for (const lage of ['light', 'dark'] as const) {
    test(`axe utan fel och symbolerna dolda för skärmläsare, ${lage === 'light' ? 'ljust' : 'mörkt'} läge`, async ({
      page,
    }) => {
      await page.emulateMedia({ colorScheme: lage, reducedMotion: 'reduce' })
      for (const datum of ['2026-12-12', '2026-12-13', '2026-12-24']) {
        for (const bredd of [1280, 375]) {
          await page.setViewportSize({ width: bredd, height: 812 })
          await forhandsvisa(page, datum)
          if (bredd === 375) {
            await page.screenshot({ path: `test-results/advent-${datum}-${lage}-${bredd}-stangd.png` })
            await page.getByTestId('menyknapp').click()
            await expect(luva(page)).toBeVisible()
          }
          for (const id of ['tomteluva', 'adventsljusstake', 'julpaket']) {
            for (const el of await page.getByTestId(id).all()) await expect(el).toHaveAttribute('aria-hidden', 'true')
          }
          await expect(page.getByTestId('platslogotyp')).toMatchAriaSnapshot('- img "Härnösand Höga Kusten"')
          const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze()
          expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
          await page.screenshot({ path: `test-results/advent-${datum}-${lage}-${bredd}.png` })
        }
      }
    })
  }
})
