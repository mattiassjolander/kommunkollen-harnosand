import AxeBuilder from '@axe-core/playwright'
import { WCAG } from './wcag'
import { execFileSync } from 'node:child_process'
import { cpSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test } from '@playwright/test'
import { API_PORT } from '../playwright.config'
import { steg } from './steg'

// Läser in en mapp som servern gör vid start, med `python -m app.budgetforslag`, mot samma databas som servern:
// DATABASE_URL i CI, annars den inbäddade Postgres som servern startade i backend/.e2e-db.
function lasIn(mapp: string) {
  const backend = join(process.cwd(), '..', 'backend')
  const url =
    process.env.DATABASE_URL ??
    execFileSync('uv', ['run', 'python', '-c', "import pgserver; print(pgserver.get_server('.e2e-db', cleanup_mode=None).get_uri())"], {
      cwd: backend,
      encoding: 'utf8',
    }).trim()
  execFileSync('uv', ['run', 'python', '-m', 'app.budgetforslag', mapp, '--redaktor', 'import@kommunkollen.test'], {
    cwd: backend,
    env: { ...process.env, DATABASE_URL: url },
  })
}

// Söm 2 (#48, #58): planförutsättningarna och budgetförslagen för 2027 är inlästa som utkast när
// servern startar (`--budgetforslag tests/fixtures/budgetforslag`). Utgivaren granskar och publicerar
// dem, och läsaren jämför förslagen mot planförutsättningarna och den antagna budgeten. En redaktör lägger
// till en åtgärd i Moderaternas förslag, och läsaren öppnar en nämnd och ser åtgärderna (#57).
// Förslagen hänvisar till behandlingen i fullmäktige 2026-06-15 § 108, och redaktören skriver
// Liberalernas summering med samma frågor som Moderaternas (#48). Protokollet 2026-06-15 ingår inte i
// e2e-urvalet, så hänvisningen visas utan yrkande; kopplingen till yrkandet prövas i söm 1.

test('läsaren jämför budgetförslagen mot planförutsättningarna', async ({ page }) => {
  // Redaktören lägger till en åtgärd för en ram som förslaget ändrar utan att ange åtgärder.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/budgetutkast')
  await expect(page.getByTestId('budgetutkast').or(page.getByTestId('inga-utkast')).first()).toBeVisible()
  const mUtkast = page.locator('[data-testid="budgetutkast"][data-nyckel="M"]')
  const rattad = (await mUtkast.count()) > 0
  if (rattad) {
    // Utgivaren ser åtgärderna med belopp, sida och täckning redan i utkastet.
    const ks = mUtkast.getByTestId('uppgifter')
    await expect(ks.getByTestId('atgard').first()).toContainText('Budgetminskning med 20 % Kommunstyrelseförvaltningen')
    await expect(ks.getByTestId('atgard').first().getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /#page=1$/)
    await expect(ks.locator('tr', { hasText: 'Kommungemensam verksamhet' }).getByTestId('tackning')).toHaveText('Inga åtgärder anges')

    await mUtkast.getByRole('button', { name: 'Rätta' }).click()
    await mUtkast.locator('tr[data-ram="Kommungemensam verksamhet"]').getByTestId('lagg-till-atgard').click()
    const falt = mUtkast.locator('tr[data-ram-atgard="Kommungemensam verksamhet"]').last()
    await falt.getByRole('textbox', { name: 'Åtgärd', exact: true }).fill('Minskade kostnader för kommungemensam verksamhet')
    await falt.getByRole('textbox', { name: 'Åtgärdens belopp, mnkr' }).fill('-4')
    await falt.getByRole('textbox', { name: 'Åtgärdens sida' }).fill('1')
    await mUtkast.getByTestId('spara').click()
    await expect(mUtkast.getByRole('status')).toHaveText('Sparat som utkast.')
    await mUtkast.getByRole('button', { name: 'Avbryt' }).click()
    const kg = mUtkast.getByTestId('uppgifter').locator('tr', { has: page.getByRole('rowheader', { name: 'Kommungemensam verksamhet' }) })
    await expect(kg.getByTestId('tackning')).toHaveText('åtgärder för −4 mnkr')
  }

  // Redaktören skriver Liberalernas summering: samma frågor, ett svar per fråga.
  const lUtkast = page.locator('[data-testid="budgetutkast"][data-nyckel="L"]')
  const summerad = (await lUtkast.count()) > 0
  if (summerad) {
    await expect(lUtkast.getByTestId('behandling')).toContainText('KF 2026-06-15 § 108 (finns inte i plattformen)')
    await lUtkast.getByRole('button', { name: 'Rätta' }).click()
    const fragor = lUtkast.locator('.svar')
    await expect(fragor).toHaveCount(6)
    for (let i = 0; i < 6; i++) {
      const q = fragor.nth(i)
      if (i === 4) {
        await q.getByRole('checkbox', { name: 'Förslaget tar inte upp frågan' }).check()
      } else {
        await q.getByRole('textbox').first().fill('Besparingar om minst 30 mnkr i lägre kostnader läggs till resultatet.')
        await q.getByRole('textbox', { name: 'Sidor' }).fill('1')
      }
    }
    await lUtkast.getByTestId('spara').click()
    await expect(lUtkast.getByRole('status')).toHaveText('Sparat som utkast.')
    await lUtkast.getByRole('button', { name: 'Avbryt' }).click()
    await expect(lUtkast.getByTestId('summering')).toContainText('Analys')
    await expect(lUtkast.getByTestId('summering')).toContainText('Förslaget tar inte upp frågan')
  }

  // Utgivaren granskar och publicerar utkasten (de som inte redan publicerats i en tidigare körning).
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Redaktion' }).click()
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Budgetutkast' }).click()
  await expect(page.getByTestId('budgetutkast').or(page.getByTestId('inga-utkast')).first()).toBeVisible()

  // Planförutsättningarna granskas med källa, sidlänk och kontrollsummor.
  const plan = page.locator('[data-testid="planutkast"][data-budgetar="2027"]')
  if ((await plan.count()) > 0) {
    const ks = plan.locator('[data-tabell="namnder"] tr', { hasText: 'Kommunstyrelsen' })
    await expect(ks).toContainText('187')
    await expect(ks.getByRole('link', { name: 'L s. 8' })).toHaveAttribute('href', /\/api\/budgetforslag\/\d+\/original#page=8$/)
    await expect(plan.locator('[data-tabell="namnder"]').getByTestId('kontroll')).toContainText('summa 2 144, angivet 2 145')
  }
  // Förslagets ram med förändringen mot planförutsättningarna och sidan i originalet.
  const l = page.locator('[data-testid="budgetutkast"][data-nyckel="L"]')
  if ((await l.count()) > 0) {
    const ks = l.getByTestId('uppgifter').locator('tr', { hasText: 'Kommunstyrelsen' })
    await expect(ks).toContainText('150 (−37)')
    await expect(ks.getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /\/original#page=1$/)
    await expect(l.getByTestId('beraknat')).toContainText('60 mnkr · differens +20 mnkr')
  }
  for (const steg of ['granska', 'publicera'] as const) {
    while ((await page.getByTestId(steg).count()) > 0) {
      const antal = await page.getByTestId(steg).count()
      await page.getByTestId(steg).first().click()
      await expect(page.getByTestId(steg)).toHaveCount(antal - 1)
    }
  }
  await expect(page.getByTestId('inga-utkast')).toBeVisible()

  // Läsaren, utan inloggning.
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Budgetförslag' }).click()
  await expect(page).toHaveURL(/\/politik\/budget/)
  await expect(page.getByTestId('filter-budgetar')).toHaveValue('2027')

  const tabell = page.getByTestId('budgetjamforelse')
  const kolumner = tabell.locator('thead th[data-nyckel]')
  // Planförutsättningarna först, sedan den antagna budgeten och förslagen i alfabetisk ordning.
  await expect(tabell.getByTestId('plankolumn')).toBeVisible()
  await expect(kolumner).toHaveCount(4)
  await expect(kolumner.nth(0)).toHaveAttribute('data-nyckel', 'majoritet')
  await expect(kolumner.nth(0).getByTestId('antagen')).toHaveText('Antagen budget')
  await expect(kolumner.nth(1)).toHaveAttribute('data-nyckel', 'L')

  // Ram och förändring per nämnd. Cell 0 är planförutsättningen.
  const ks = tabell.locator('tr[data-organ="Kommunstyrelsen"] td')
  await expect(ks.nth(0)).toHaveText('187,0 mnkr')
  await expect(ks.nth(1)).toContainText('191,3 mnkr')
  await expect(ks.nth(2)).toContainText('150,0 mnkr')
  await expect(ks.nth(2).getByTestId('forandring')).toHaveText('−37,0 mnkr')
  await expect(ks.nth(2).getByTestId('differens')).toHaveText('mot antagen −41,3 mnkr (−21,6 %)')
  // Moderaterna angav bara förändringen; ramen räknas fram.
  await expect(ks.nth(3)).toContainText('150,0 mnkr')
  // Siffran länkar till sidan i originalet.
  await expect(ks.nth(1).getByRole('link')).toHaveAttribute('href', /\/api\/budgetforslag\/\d+\/original#page=4$/)

  // Skattesatsen: planförutsättningen ± förändringen.
  const skatt = tabell.locator('tr[data-rad="skattesats"] td')
  await expect(skatt.nth(0)).toHaveText('23,34 %')
  await expect(skatt.nth(3)).toContainText('23,24 %')
  await expect(skatt.nth(3)).toContainText('−10 öre')

  // Beräknat resultat och differens: L saknar finansiering för cirka 20 mnkr, SD cirka 22, M går ihop.
  const diff = tabell.getByTestId('resultatdifferens')
  await expect(diff.nth(1)).toHaveText('+20,0 mnkr')
  await expect(diff.nth(2)).toHaveText('−0,4 mnkr')
  await expect(diff.nth(3)).toHaveText('+23,1 mnkr')
  await expect(tabell.locator('tr[data-rad="beraknat"] td').nth(2)).toHaveText('60,0 mnkr')

  // Läsaren öppnar en nämnd och ser åtgärderna per förslag med belopp, sidlänk och täckning.
  const visa = tabell.locator('tr[data-organ="Kommunstyrelsen"]').getByTestId('visa-atgarder')
  await expect(visa).toHaveAttribute('aria-expanded', 'false')
  await visa.click()
  await expect(visa).toHaveAttribute('aria-expanded', 'true')
  const atg = tabell.locator('tr[data-atgarder="Kommunstyrelsen"] [data-testid="atgarder"]')
  await expect(atg).toHaveCount(4)
  await expect(atg.nth(2).getByTestId('atgardsgrupp')).toHaveText(['Besparingar'])
  await expect(atg.nth(2)).toContainText('Budgetminskning med 20 % Kommunstyrelseförvaltningen')
  await expect(atg.nth(2)).toContainText('−37,0 mnkr')
  await expect(atg.nth(2).getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /\/api\/budgetforslag\/\d+\/original#page=1$/)
  await expect(atg.nth(2).getByTestId('tackning')).toHaveText('åtgärder för −37,0 av −37,0 mnkr')
  // Liberalernas åtgärder är inte avlästa, och det står i stället för att ramen saknar åtgärder.
  await expect(atg.nth(1).getByTestId('atgardsstatus')).toHaveText('Åtgärderna är inte avlästa')
  await expect(atg.nth(1).getByTestId('tackning')).toHaveCount(0)
  if (rattad) {
    await tabell.locator('tr[data-organ="Kommungemensam verksamhet"]').getByTestId('visa-atgarder').click()
    await expect(tabell.locator('tr[data-atgarder="Kommungemensam verksamhet"] [data-testid="atgarder"]').nth(2))
      .toContainText('åtgärder för −4,0 av −4,0 mnkr')
  }
  // Socialnämnden: Moderaternas åtgärd har inget belopp.
  await tabell.locator('tr[data-organ="Socialnämnden"]').getByTestId('visa-atgarder').click()
  const soc = tabell.locator('tr[data-atgarder="Socialnämnden"] [data-testid="atgarder"]').nth(2)
  await expect(soc.getByTestId('atgardsgrupp')).toHaveText(['Utan belopp'])
  await expect(soc.getByTestId('tackning')).toHaveText('1 åtgärd utan belopp')
  await visa.click()
  await expect(tabell.locator('tr[data-atgarder="Kommunstyrelsen"]')).toHaveCount(0)

  // Alla nämnder kan öppnas på en gång. Moderaterna ändrar inte Kommunfullmäktiges ram och anger inga
  // åtgärder för den, och SD tar upp alla nämnder men har inga avlästa åtgärder.
  await page.getByTestId('visa-alla-atgarder').click()
  await expect(tabell.locator('tr.atgarder')).toHaveCount(await tabell.locator('tr[data-organ]').count())
  const kf = tabell.locator('tr[data-atgarder="Kommunfullmäktige"] [data-testid="atgarder"]')
  await expect(kf.nth(2).getByTestId('atgardsstatus')).toHaveText('Inga besparingar eller satsningar anges')
  await expect(kf.nth(3).getByTestId('atgardsstatus')).toHaveText('Åtgärderna är inte avlästa')
  await page.getByTestId('visa-alla-atgarder').click()
  await expect(tabell.locator('tr.atgarder')).toHaveCount(0)

  // Behandlingen där förslagen ställdes. Protokollet är inte insamlat här, så hänvisningen står utan länk.
  const beh = tabell.locator('tr[data-rad="behandling"] [data-testid="behandling"]')
  await expect(beh).toHaveCount(4)
  await expect(beh.nth(2)).toContainText('KF 2026-06-15 § 108')
  await expect(beh.nth(2)).toContainText('Protokollet finns inte här än')

  // Summeringarna med samma frågor, märkta Analys, med sidlänkar.
  const sum = page.getByTestId('summering')
  await expect(sum.getByRole('heading')).toContainText('Analys')
  await expect(sum.locator('tbody tr')).toHaveCount(6)
  const inv = sum.locator('tr[data-fraga="investeringar"] td')
  const kolM = await sum.locator('thead th[data-nyckel]').evaluateAll((th) => th.findIndex((t) => t.getAttribute('data-nyckel') === 'M'))
  await expect(inv.nth(kolM)).toContainText('Investeringsnivån sänks med 16 mnkr')
  await expect(inv.nth(kolM).getByRole('link', { name: 's. 2' })).toHaveAttribute('href', /\/original#page=2$/)
  if (summerad) {
    const kolL = await sum.locator('thead th[data-nyckel]').evaluateAll((th) => th.findIndex((t) => t.getAttribute('data-nyckel') === 'L'))
    await expect(inv.nth(kolL)).toHaveText('Förslaget tar inte upp frågan')
  }

  // Resultat-, investerings-, balans- och kassaflödesbudget visas en gång för budgetåret.
  const pf = page.getByTestId('planforutsattningar')
  await expect(pf.locator('table')).toHaveCount(4)
  await expect(pf.locator('[data-tabell="investeringar"] tr', { hasText: 'Totalt' })).toContainText('147,0 mnkr')
  await expect(pf.locator('[data-tabell="kassaflode"] tr', { hasText: 'Totalt kassaflöde' })).toContainText('47,0 mnkr')
})

test('planförutsättningarna jämförs med SKR:s skatteunderlagsprognoser (#62)', async ({ page, request }) => {
  test.setTimeout(300_000) // LibreOffice räknar om prognosfilerna om de inte redan är insamlade
  const api = `http://127.0.0.1:${API_PORT}`
  expect((await request.post(`${api}/api/auth/test/redaktor`)).ok()).toBeTruthy()
  expect((await request.post(`${api}/api/insamlingar?kalla=skr-skatteunderlagsprognos`, { timeout: 300_000 })).ok()).toBeTruthy()

  // Planförutsättningarna publicerades i testet ovan.
  await page.goto('/politik/budget')
  const skr = page.getByTestId('skr-jamforelse')
  await expect(skr.getByRole('heading', { name: 'Jämfört med SKR:s prognoser' })).toBeVisible()
  // 1 483 + 734 mnkr.
  await expect(skr.getByTestId('skr-plan')).toContainText(/2\s217,0 mnkr/)

  const rader = skr.getByTestId('skr-tabell').locator('tbody tr')
  await expect(rader).toHaveCount(5)
  // Sorterade efter publiceringsdatum, senaste cirkuläret sist.
  await expect(rader.first()).toHaveAttribute('data-cirkular', '26:12')
  const c28 = skr.locator('tr[data-cirkular="26:28"]')
  await expect(c28).toContainText('6 okt 2026')
  await expect(c28).toContainText(/2\s222,1 mnkr/)
  await expect(c28).toContainText('+5,1 mnkr')
  await expect(c28).toContainText('+0,2 %')
  await expect(c28.getByRole('link', { name: '26:28' })).toHaveAttribute('href', /26028\.xlsm$/)
  await expect(skr.getByTestId('skr-forklaring')).toContainText('En differens behöver därför inte vara ett fel')
})

// Ett budgetförslag för sig (#147): läsaren öppnar Moderaternas förslag från jämförelsen och ser nyckeltalen,
// summeringen och graferna mot planförutsättningarna. Förslagen publicerades i det första testet.
test('läsaren öppnar ett budgetförslag och ser graferna mot planförutsättningarna (#147)', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik/budget')
  await page.getByTestId('budgetjamforelse').locator('thead th[data-nyckel="M"]').getByTestId('forslagslank').click()
  await expect(page).toHaveURL(/\/politik\/budget\/2027\/M$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Moderaternas budgetförslag för Härnösands kommun 2027')
  await expect(page.getByTestId('brodsmula')).toContainText('Budgetförslag')
  await expect(page.getByTestId('originalet')).toHaveAttribute('href', /\/api\/budgetforslag\/\d+\/original$/)

  // Nyckeltalen: −37 − 4 + 0 + 1 + 15 + 13 = −12 mnkr, och skatten sänks med 10 öre.
  const nyckeltal = page.getByTestId('nyckeltal')
  await expect(nyckeltal.locator('[data-nyckeltal="forandring"]')).toContainText('−12,0 mnkr')
  await expect(nyckeltal.locator('[data-nyckeltal="skattesats"]')).toContainText('−10 öre')
  await expect(nyckeltal.locator('[data-nyckeltal="resultat"]')).toContainText('2,5 % av skatter och bidrag')
  await expect(nyckeltal.locator('[data-nyckeltal="differens"]')).toContainText('beräknat resultat')
  // Redaktionens summering, märkt Analys och med sidhänvisningar.
  const summering = page.getByTestId('summering')
  await expect(summering.getByRole('heading')).toContainText('Analys')
  await expect(summering.locator('[data-fraga="besparingar"]')).toContainText('Budgetminskning med 20 %')
  await expect(summering.locator('[data-fraga="besparingar"]').getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /#page=1$/)

  // A: från största ökning till största minskning, med ett streck för den antagna budgetens förändring.
  const a = page.getByTestId('graf-forandring')
  const staplar = a.getByTestId('forandringsstapel')
  await expect(staplar.first()).toHaveAttribute('data-organ', 'Skolnämnden')
  await expect(staplar.first().getByTestId('forandringsvarde')).toHaveText('+15,0 mnkr')
  await expect(a.locator('[data-organ="Kommunstyrelsen"]').getByTestId('forandringsvarde')).toHaveText('−37,0 mnkr')
  await expect(a.getByTestId('antagenstreck').first()).toBeAttached()
  await expect(a.getByRole('list', { name: /Förändring mot planförutsättningarna/ })).toBeVisible()
  // Tabellvyn för skärmläsare och utskrift.
  await a.getByRole('button', { name: 'Tabell' }).click()
  await expect(a.getByTestId('tabell-forandring').locator('tr', { hasText: 'Kommunstyrelsen' })).toContainText('−37,0 mnkr')
  await expect(a.getByTestId('tabell-forandring').getByRole('columnheader', { name: 'Antagen budget' })).toBeVisible()

  // B: planförutsättningarnas resultat, ramförändringarna i samma ordning som A, skatten, det beräknade resultatet,
  // det som inte redovisas och sist det budgeterade resultatet.
  const b = page.getByTestId('graf-resultat')
  const steg = b.getByTestId('brosteg')
  const ordning = await steg.evaluateAll((s) => s.map((x) => x.getAttribute('data-steg')))
  expect(ordning).toEqual([
    'plan',
    'ram-Skolnämnden',
    'ram-Socialnämnden',
    'ram-Samhällsnämnden',
    'ram-Kommunfullmäktige',
    'ram-Kommungemensam verksamhet',
    'ram-Kommunstyrelsen',
    'skatt',
    'beraknat',
    'ej-redovisat',
    'budgeterat',
  ])
  // En högre ram ger ett lägre resultat.
  await expect(b.locator('[data-steg="ram-Skolnämnden"]').getByTestId('brovarde')).toHaveText('−15,0 mnkr')
  await expect(b.locator('[data-steg="ram-Kommunstyrelsen"]').getByTestId('brovarde')).toHaveText('+37,0 mnkr')
  await expect(b.locator('[data-steg="ej-redovisat"]')).toContainText('Ej redovisat')
  await expect(b.getByTestId('brotext')).toContainText('ger det beräknade resultatet')
  // Stående kolumner på bred skärm, en rad per steg på smal.
  const y = async () => Promise.all([steg.nth(0), steg.nth(1)].map(async (s) => (await s.boundingBox())!.y))
  const [y0, y1] = await y()
  expect(Math.abs(y0 - y1)).toBeLessThan(2)
  await page.setViewportSize({ width: 390, height: 844 })
  const [m0, m1] = await y()
  expect(m1).toBeGreaterThan(m0 + 10)
  await page.setViewportSize({ width: 1280, height: 720 })

  // D: åtgärderna per nämnd efter förändringens storlek, med täckning.
  const d = page.getByTestId('atgarder-per-namnd')
  await expect(d.getByTestId('namndatgarder').first()).toHaveAttribute('data-organ', 'Kommunstyrelsen')
  const ks = d.locator('[data-organ="Kommunstyrelsen"]')
  await expect(ks.getByTestId('atgard')).toContainText('Budgetminskning med 20 % Kommunstyrelseförvaltningen')
  await expect(ks.getByTestId('atgard').getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /#page=1$/)
  await expect(ks.getByTestId('tackning')).toHaveText('åtgärderna förklarar −37,0 av −37,0 mnkr')
  await expect(d.locator('[data-organ="Socialnämnden"]').getByTestId('tackning')).toHaveText('inga belopp angivna')
  await expect(d.locator('[data-organ="Kommunfullmäktige"]').getByTestId('tackning')).toHaveText('Inga åtgärder anges')

  // Byta förslag: de andra förslagen för året och länken till jämförelsen.
  const byt = page.getByTestId('byt-forslag')
  await expect(byt.locator('[data-nyckel="M"]')).toHaveCount(0)
  await byt.locator('[data-nyckel="L"]').click()
  await expect(page).toHaveURL(/\/politik\/budget\/2027\/L$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Liberalernas budgetförslag 2027')

  // Den antagna budgeten har en egen sida, utan streck för sig själv.
  await page.getByTestId('byt-forslag').getByRole('link', { name: /Antagen budget/ }).click()
  await expect(page.getByTestId('antagen')).toHaveText('Antagen budget')
  // Vyvalet följer med när läsaren byter förslag, och tabellen valdes ovan.
  await page.getByTestId('graf-forandring').getByRole('button', { name: 'Diagram' }).click()
  await expect(page.getByTestId('graf-forandring').getByTestId('forandringsstapel').first()).toBeVisible()
  await expect(page.getByTestId('antagenstreck')).toHaveCount(0)
  await page.getByTestId('graf-forandring').getByRole('button', { name: 'Tabell' }).click()
  await expect(page.getByTestId('tabell-forandring').getByRole('columnheader', { name: 'Antagen budget' })).toHaveCount(0)

  await page.getByTestId('alla-budgetforslag').click()
  await expect(page).toHaveURL(/\/politik\/budget\?ar=2027$/)

  // Ett förslag som inte är publicerat finns inte för läsaren.
  await page.goto('/politik/budget/2027/KD')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Sidan finns inte')
  await expect(page.getByTestId('graf-forandring')).toHaveCount(0)
})

// En nämnd som förslaget inte anger visas som "Anges inte", aldrig som noll, och räknas inte i brodiagrammet (#147).
// Inget förslag i testdatan utelämnar en nämnd, så svaret ändras på vägen.
test('en nämnd som förslaget inte anger visas som Anges inte (#147)', async ({ page }) => {
  // Förslagssidan frågar efter förslagets budgetbehandling (`?budgetbehandling=`, #247).
  await page.route('**/api/budget/2027?*', async (route) => {
    const svar = await route.fetch()
    const j = await svar.json()
    const l = j.forslag.find((f: { nyckel: string }) => f.nyckel === 'L')
    const utan = (r: { organ: string }) => r.organ !== 'Samhällsnämnden'
    l.uppgifter.ramar = l.uppgifter.ramar.filter(utan)
    l.berakning.ramar = l.berakning.ramar.filter(utan)
    await route.fulfill({ response: svar, json: j })
  })
  await page.goto('/politik/budget/2027/L')
  const rad = page.getByTestId('graf-forandring').locator('[data-organ="Samhällsnämnden"]')
  await expect(rad.getByTestId('anges-inte')).toHaveText('Anges inte')
  await expect(rad.getByTestId('forandringsvarde')).toHaveCount(0)
  await expect(page.getByTestId('graf-forandring').getByTestId('forandringsstapel').last()).toHaveAttribute('data-organ', 'Samhällsnämnden')
  await expect(page.getByTestId('graf-resultat').locator('[data-steg="ram-Samhällsnämnden"]')).toHaveCount(0)
  await expect(page.getByTestId('graf-resultat').locator('[data-steg="ram-Skolnämnden"]')).toHaveCount(1)
  await expect(page.getByTestId('atgarder-per-namnd').locator('[data-organ="Samhällsnämnden"]').getByTestId('tackning')).toHaveText('Anges inte')
})

// Majoritetens yrkande i KF 2026-12-14 § 229 har en person från varje parti, och båda ska synas (#366). Protokollet
// ingår inte i e2e-urvalet, så svaret ändras på vägen.
test('budgetförslagets yrkande visar alla som ställde det (#366)', async ({ page }) => {
  await page.route(/\/api\/budget\/2027(\?|$)/, async (route) => {
    const svar = await route.fetch()
    const j = await svar.json()
    const yrkande = (...personer: [string, string][]) => ({
      text: 'yrkar bifall till majoritetens Årsplan 2027.',
      personer: personer.map(([namn, parti]) => ({ namn, parti, ledamot_id: null })),
    })
    const satt = (nyckel: string, yrkanden: ReturnType<typeof yrkande>[]) => {
      j.forslag.find((f: { nyckel: string }) => f.nyckel === nyckel).behandling = {
        organ: 'KF', datum: '2026-12-14', paragraf: 229, hittad: true, sammantrade_id: 1, rubrik: 'Mål och budget 2027', yrkanden, voteringar: [],
      }
    }
    satt('majoritet', [yrkande(['Jonas Bergström', 'S'], ['Eva-Clara Viklund', 'M']), yrkande(['Olle Löfgren', 'L'])])
    satt('L', [yrkande(['Olle Löfgren', 'L'])])
    await route.fulfill({ response: svar, json: j })
  })
  await page.goto('/politik/budget?ar=2027')
  const yrkanden = page.locator('[data-rad="behandling"]').getByTestId('yrkande')
  await expect(yrkanden.filter({ hasText: 'Jonas' })).toContainText('Yrkande: Jonas Bergström (S) och Eva-Clara Viklund (M), med fler')
  await expect(yrkanden.filter({ hasText: 'Yrkande: Olle' })).toContainText('Yrkande: Olle Löfgren (L)')
  await expect(yrkanden.filter({ hasText: 'Yrkande: Olle' })).not.toContainText('med fler')
})

// Söm 1 (#76): en utgivare återkallar planförutsättningarna för 2027 och Sverigedemokraternas förslag. Läsaren ser
// förslagen utan förändringar och notiser i stället för det återkallade. Testet körs sist i filen, eftersom de
// återkallade uppgifterna inte kommer tillbaka förrän en rättad version läses in och publiceras.
test('utgivaren återkallar planförutsättningarna och ett förslag (#76)', async ({ page }) => {
  const motivering = 'Kommunstyrelsens ram är fel avläst. Påpekat av en läsare 2026-11-20.'
  const planPubl = page.locator('[data-testid="publicerad"][data-slag="planforutsattningar"][data-budgetar="2027"]')
  const sdPubl = page.locator('[data-testid="publicerad"][data-nyckel="SD"]')
  const laddad = () => expect(page.getByTestId('publicerad').or(page.getByTestId('aterkallad')).first()).toBeVisible()

  // En redaktör kan inte återkalla.
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/budgetutkast')
  await laddad()
  await expect(page.getByTestId('aterkalla')).toHaveCount(0)

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  await laddad()
  for (const publ of [planPubl, sdPubl]) {
    if ((await publ.count()) === 0) continue // återkallad i en tidigare körning
    await publ.getByTestId('aterkalla').click()
    await expect(publ.getByTestId('spara-aterkallelse')).toBeDisabled()
    await publ.getByTestId('aterkalla-motivering').fill(motivering)
    await publ.getByTestId('spara-aterkallelse').click()
    await expect(publ).toHaveCount(0)
  }
  const planAter = page.locator('[data-testid="aterkallad"][data-budgetar="2027"]:not([data-nyckel])')
  await expect(planAter.getByTestId('aterkallelse')).toHaveText(motivering)
  await expect(planAter).toContainText('test-utgivare@kommunkollen.test')
  await expect(page.locator('[data-testid="aterkallad"][data-nyckel="SD"]').getByTestId('aterkallelse')).toHaveText(motivering)

  // Läsaren ser året utan planförutsättningar och utan Sverigedemokraternas förslag, med notiser.
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik/budget')
  await expect(page.getByTestId('aterkallat-planforutsattningar')).toContainText(
    'Planförutsättningarna för 2027 är tillbakadragna för rättning.',
  )
  await expect(page.locator('[data-testid="aterkallat-forslag"][data-nyckel="SD"]')).toHaveText(
    'Förslaget från SD är tillbakadraget för rättning.',
  )
  const tabell = page.getByTestId('budgetjamforelse')
  await expect(tabell.locator('thead th[data-nyckel]')).toHaveCount(3)
  await expect(tabell.locator('thead th[data-nyckel="SD"]')).toHaveCount(0)
  await expect(tabell.getByTestId('plankolumn')).toHaveCount(0)
  await expect(tabell.getByTestId('forandring')).toHaveCount(0)
  await expect(tabell.getByTestId('resultatdifferens')).toHaveCount(0)
  await expect(page.getByTestId('planforutsattningar')).toHaveCount(0)
  // Ramarna står kvar som förslagen anger dem.
  await expect(tabell.locator('tr[data-organ="Kommunstyrelsen"] td').nth(1)).toContainText('150,0 mnkr')

  // Det återkallade förslagets egen sida visar samma notis och inga grafer (#147).
  await page.goto('/politik/budget/2027/SD')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Sverigedemokraternas budgetförslag 2027')
  await expect(page.getByTestId('aterkallat-forslag')).toHaveText('Förslaget från SD är tillbakadraget för rättning.')
  await expect(page.getByTestId('graf-forandring')).toHaveCount(0)
  await expect(page.getByTestId('graf-resultat')).toHaveCount(0)
  await expect(page.getByTestId('atgarder-per-namnd')).toHaveCount(0)
  await expect(page.getByTestId('byt-forslag').getByTestId('alla-budgetforslag')).toHaveText('Alla budgetförslag 2027')
})

// Söm 2 (#76, del 2): redaktören skapar nya versioner av de återkallade uppgifterna och rättar dem i gränssnittet,
// utgivaren granskar och publicerar, och läsaren ser markeringen Ändrad efter publicering och den förra versionen.
// Bygger på testet ovan. Rättningarna ändrar inga belopp, så att jämförelsen i det första testet står sig.
test('återkallade uppgifter rättas i en ny version och publiceras igen (#76)', async ({ page }) => {
  const andring = 'Anmärkningen om finansieringen saknades. Påpekat av en läsare 2026-11-21.'
  const planandring = 'Källan för Kommunstyrelsen var fel angiven.'
  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/budgetutkast')
  await expect(page.getByTestId('aterkallad').first()).toBeVisible()

  // Förslaget: en ny version från den återkallade, med motivering. Utkastet öppnas för rättning.
  const sdAter = page.locator('[data-testid="aterkallad"][data-nyckel="SD"]').first()
  await sdAter.getByTestId('ny-version').click()
  await expect(sdAter.getByTestId('spara-ny-version')).toBeDisabled()
  await sdAter.getByTestId('ny-version-motivering').fill(andring)
  await sdAter.getByTestId('spara-ny-version').click()
  const sd = page.locator('[data-testid="budgetutkast"][data-nyckel="SD"]')
  await expect(sd.getByTestId('utkast-andring')).toContainText(andring)
  await sd.getByRole('textbox', { name: 'Anmärkning' }).fill('Rättad efter påpekande.')
  await sd.getByTestId('spara').click()
  await expect(sd.getByRole('status')).toHaveText('Sparat som utkast.')

  // Planförutsättningarna rättas här, inte bara i Excelfilen.
  const planAter = page.locator('[data-testid="aterkallad"][data-budgetar="2027"]:not([data-nyckel])').first()
  await planAter.getByTestId('ny-version').click()
  await planAter.getByTestId('ny-version-motivering').fill(planandring)
  await planAter.getByTestId('spara-ny-version').click()
  const plan = page.locator('[data-testid="planutkast"][data-budgetar="2027"]')
  const form = plan.getByTestId('planformular')
  await form.locator('[data-tabell="namnder"] tr[data-post="Kommunstyrelsen"]').getByRole('textbox', { name: 'Källa' }).fill('L s. 8, M s. 1')
  await form.getByTestId('spara-plan').click()
  await expect(plan.getByRole('status')).toHaveText('Sparat som utkast.')
  await expect(plan.locator('[data-tabell="namnder"] tr', { hasText: 'Kommunstyrelsen' })).toContainText('L s. 8, M s. 1')

  // Utgivaren granskar och publicerar.
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  await expect(page.getByTestId('budgetutkast').first()).toBeVisible()
  for (const steg of ['granska', 'publicera'] as const) {
    while ((await page.getByTestId(steg).count()) > 0) {
      const antal = await page.getByTestId(steg).count()
      await page.getByTestId(steg).first().click()
      await expect(page.getByTestId(steg)).toHaveCount(antal - 1)
    }
  }
  await expect(page.getByTestId('inga-utkast')).toBeVisible()

  // Läsaren ser förslaget och planförutsättningarna igen, märkta Ändrad efter publicering.
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik/budget')
  const tabell = page.getByTestId('budgetjamforelse')
  await expect(tabell.locator('thead th[data-nyckel]')).toHaveCount(4)
  await expect(page.getByTestId('aterkallat-forslag')).toHaveCount(0)
  await expect(page.getByTestId('aterkallat-planforutsattningar')).toHaveCount(0)
  await expect(tabell.locator('thead th[data-nyckel="SD"]').getByTestId('andrad-efter-publicering')).toHaveText('Ändrad efter publicering')
  await expect(page.getByTestId('plan-andrad')).toContainText(planandring)
  const sdAndring = page.locator('[data-testid="andringar"] li[data-nyckel="SD"]')
  await expect(sdAndring).toContainText(andring)

  // Den förra versionen går att öppna.
  await sdAndring.getByTestId('forra-versionen').click()
  await expect(page).toHaveURL(/\/politik\/budget\/tidigare\/forslag\/\d+$/)
  await expect(page.getByTestId('tidigare-notis')).toContainText('Den drogs tillbaka för rättning och har ersatts av en rättad version.')
  await expect(page.getByTestId('tidigare-ramar')).toContainText('Kommunstyrelsen')
  await page.getByRole('link', { name: 'Till den gällande versionen' }).click()
  await expect(page).toHaveURL(/\/politik\/budget\?ar=2027$/)
  await page.getByTestId('plan-andrad').getByTestId('forra-versionen').click()
  await expect(page.getByTestId('tidigare-version').locator('[data-tabell="namnder"] tr', { hasText: 'Kommunstyrelsen' })).toContainText('L s. 8')
})

// Budget jämfört med utfall (#83): uppföljningen för 2027 läses in som utkast med förslagen. Utgivaren
// kontrollerar den räknade avvikelsen mot dokumentets och publicerar, och läsaren ser antagen och reviderad
// budget, prognos och utfall per nämnd under Ekonomi, med sidlänkar och den antagna budgeten ur årsplanen.
test('läsaren jämför budget och utfall per nämnd (#83)', async ({ page }) => {
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  await expect(page.getByTestId('budgetutkast').or(page.getByTestId('inga-utkast')).first()).toBeVisible()
  // Uppföljningen hämtas för sig och har ingen markering för att den har laddat, så vänta in anropen innan utkasten
  // räknas.
  await page.waitForLoadState('networkidle')
  const utkast = page.locator('[data-testid="uppfoljningsutkast"][data-budgetar="2027"]')
  if ((await utkast.count()) > 0) {
    const soc = utkast.locator('tr[data-organ="Socialnämnden"]')
    await expect(soc.getByTestId('uppfoljning-raknad')).toHaveText('-10,2')
    await expect(soc.getByRole('link', { name: '905,2' })).toHaveAttribute('href', /arsredovisning-2027\.pdf#page=81$/)
    await utkast.getByTestId('granska-uppfoljning').click()
    await utkast.getByTestId('publicera-uppfoljning').click()
    await expect(utkast).toHaveCount(0)
  }

  // Läsaren hittar fliken under Ekonomi. Brodiagrammets länk prövas i ekonomi.spec.ts.
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/ekonomi')
  await page.getByRole('navigation', { name: 'Huvudvyer' }).getByRole('link', { name: 'Budget och utfall' }).click()
  await expect(page).toHaveURL(/\/ekonomi\/budget-och-utfall/)
  await expect(page.getByTestId('uppfoljning-ar')).toHaveValue('2027')

  const soc = page.getByTestId('namndtabell').locator('tr[data-organ="Socialnämnden"]')
  await expect(soc).toContainText('893,1 mnkr')
  await expect(soc).toContainText('905,2 mnkr')
  await expect(soc).toContainText('915,4 mnkr')
  await expect(soc.locator('[data-kolumn="avvikelse"]')).toContainText('−10,2 mnkr')
  await expect(soc.locator('[data-kolumn="avvikelse-antagen"]')).toContainText('mot antagen −22,3 mnkr')
  await expect(soc.locator('[data-kolumn="prognos"]')).toContainText('−12,5 mnkr')
  // Den antagna ramen länkar till sidan i årsplanen, utfallet till sidan i årsredovisningen.
  await expect(soc.getByRole('link', { name: '893,1 mnkr' })).toHaveAttribute('href', /\/api\/budgetforslag\/\d+\/original#page=4$/)
  await expect(soc.getByRole('link', { name: '915,4 mnkr' })).toHaveAttribute('href', /#page=81$/)
  await expect(page.getByTestId('uppfoljning-kontroll')).toBeVisible()
  await expect(page.getByTestId('utan-uppfoljning')).toContainText('Kommungemensam verksamhet')
  await expect(page.getByTestId('avvikelse-resultat')).toHaveText('−12,2 mnkr')
  await expect(page.getByTestId('uppfoljning-kallor')).toContainText('antagen av KF')

  // Diagrammen ovanför tabellerna. Resultatet: antagen, reviderad, prognos och utfall, och den antagna budgeten
  // som streckad linje.
  const resultat = page.getByTestId('resultatdiagram')
  await expect(resultat.getByTestId('resultatstapel')).toHaveCount(4)
  await expect(resultat.getByTestId('resultatvarde')).toHaveText(['51,0 mnkr', '50,3 mnkr', '31,0 mnkr', '38,1 mnkr'])
  await expect(resultat.getByTestId('referenslinje')).toBeVisible()
  await resultat.locator('[data-stapel="utfall"]').hover()
  await expect(resultat.getByRole('tooltip')).toContainText('Årsredovisning 2027, s. 46')

  // Nämnderna sorteras efter avvikelsen. Arbetslivsnämnden har reviderad budget 0 och utelämnas med en mening.
  const avvikelse = page.getByTestId('avvikelsediagram')
  const staplar = avvikelse.getByTestId('avvikelsestapel')
  await expect(staplar).toHaveCount(6)
  await expect(staplar.first()).toHaveAttribute('data-organ', 'Kommunövergripande verksamhet')
  await expect(staplar.last()).toHaveAttribute('data-organ', 'Socialnämnden')
  await expect(avvikelse.locator('[data-organ="Arbetslivsnämnden"]')).toHaveCount(0)
  await expect(page.getByTestId('nollbudget')).toContainText('Arbetslivsnämnden visas inte i diagrammet')
  await expect(page.getByTestId('namndtabell').locator('tr[data-organ="Arbetslivsnämnden"]')).toBeVisible()
  // Prognosstreck för de fem nämnder som har en prognos.
  await expect(avvikelse.getByTestId('prognosstreck')).toHaveCount(5)
  const socStapel = avvikelse.locator('[data-organ="Socialnämnden"]')
  await expect(socStapel.getByTestId('avvikelsevarde')).toHaveText('−10,2 mnkr')
  await socStapel.hover()
  const tips = avvikelse.getByRole('tooltip')
  await expect(tips).toContainText('−10,2 mnkr (−1 %) mot reviderad budget')
  await expect(tips).toContainText('−22,3 mnkr mot antagen budget')
  await expect(tips).toContainText('−12,5 mnkr enligt prognosen i delårsrapporten')
  await expect(tips).toContainText('Årsredovisning 2027, s. 81')
  await expect(tips).toContainText('Delårsrapport augusti 2027, s. 25')

  // #134: ändringarna av budgeten under året, kopplade till beslutet. Socialnämndens och skolnämndens ändring
  // hänvisar till KF 2026-06-15 § 108. Protokollet ingår inte i e2e-urvalet, så beslutet visas som hänvisning;
  // länken till behandlingen prövas i söm 1. Kommunstyrelsens belopp står inte i beslutet utan i
  // årsredovisningen. Samhällsnämndens ändring saknar beslut.
  const rev = page.getByTestId('revideringstabell')
  const socRev = rev.locator('tr[data-organ="Socialnämnden"]')
  await expect(socRev).toContainText('+12,1 mnkr')
  await expect(rev.locator('[data-beslut="KF 2026-06-15 108"]').first()).toContainText('§ 108')
  await expect(rev.locator('[data-beslut="KF 2026-06-15 108"]').first()).toContainText('Protokollet finns inte i Kommunkollen')
  await expect(rev.locator('tr[data-organ="Skolnämnden"]')).toContainText('+5,6 mnkr')
  const ksRev = rev.locator('tr[data-organ="Kommunstyrelsen"]')
  await expect(ksRev).toContainText('Protokollet finns inte i Kommunkollen')
  await expect(ksRev.getByTestId('belopp-ur-dokument').getByRole('link')).toHaveAttribute('href', /arsredovisning-2027\.pdf#page=82$/)
  const rest = rev.locator('tr[data-rest="ja"]')
  await expect(rest).toHaveCount(1)
  await expect(rest).toContainText('Ej kopplat till beslut')
  await expect(rest).toContainText('Samhällsnämnden')
  await expect(rest).toContainText('+1,6 mnkr')

  // Orsakerna till avvikelserna som citat vid nämnden, med sidan i dokumentet.
  const socOrsak = page.getByTestId('namndtabell').locator('tr[data-orsak="Socialnämnden"]')
  await expect(socOrsak.locator('blockquote')).toHaveText([
    'Socialnämndens underskott beror främst på högre kostnader för placeringar än budgeterat.',
    'Socialnämnden prognostiserar ett underskott inom äldreomsorgen.',
  ])
  await expect(socOrsak.getByRole('link', { name: 'Årsredovisning 2027, s. 81' })).toHaveAttribute('href', /arsredovisning-2027\.pdf#page=81$/)
  await expect(socOrsak.getByRole('link', { name: 'Delårsrapport augusti 2027, s. 25' })).toBeVisible()
  await expect(page.getByTestId('namndtabell').locator('tr[data-orsak="Kommunstyrelsen"]')).toHaveCount(0)
  await expect(page.getByTestId('allmanna-orsaker')).toContainText('återfinns i respektive nämndsrapport')
})

// Söm 2 (#206): en granskad inläsning som inte ska publiceras kasseras av en utgivare med motivering. Här är det en
// ny version av Liberalernas publicerade förslag. Den syns under Återkallade och kasserade, men läsaren ser varken
// den eller någon notis, och det publicerade förslaget gäller som förut.
test('en utgivare kasserar ett granskat budgetförslag (#206)', async ({ page, request }) => {
  const api = `http://127.0.0.1:${API_PORT}`
  await request.post(`${api}/api/auth/test/redaktor`)
  const publicerade = await (await request.get(`${api}/api/budgetforslag?status=publicerad`)).json()
  const l = publicerade.find((f: { nyckel: string; budgetar: number }) => f.nyckel === 'L' && f.budgetar === 2027)
  const ny = await request.post(`${api}/api/budgetforslag/${l.id}/versioner`, { data: { motivering: 'Prov.' } })
  expect(ny.status()).toBe(201)
  const id = (await ny.json()).id
  await request.post(`${api}/api/auth/test/utgivare`)
  await steg(request, 'budgetforslag', id, 'granskning')

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  const granskad = page.locator('[data-testid="budgetutkast"][data-nyckel="L"]')
  await expect(granskad.getByTestId('publicera')).toBeVisible()
  await granskad.getByTestId('kassera').click()
  // Motiveringen krävs.
  await granskad.getByTestId('spara-kassering').click()
  await expect(granskad.getByTestId('kassera-formular')).toBeVisible()
  await granskad.getByTestId('kassera-motivering').fill('Fel fil inläst.')
  await granskad.getByTestId('spara-kassering').click()

  await expect(granskad).toHaveCount(0)
  const kasserad = page.locator('[data-testid="aterkallad"][data-nyckel="L"][data-kasserad]').first()
  await expect(kasserad).toContainText('Kasserad')
  await expect(kasserad.getByTestId('aterkallelse')).toHaveText('Fel fil inläst.')
  await expect(kasserad).toContainText('test-utgivare@kommunkollen.test')
  await expect(kasserad.getByTestId('ny-version')).toHaveCount(0)

  // Läsaren ser det publicerade förslaget som förut, utan notis.
  await page.request.post('/api/auth/logga-ut')
  const budget = await (await page.request.get('/api/budget/2027')).json()
  expect(budget.forslag.find((f: { nyckel: string }) => f.nyckel === 'L').id).toBe(l.id)
  expect(budget.aterkallat.forslag).toEqual([])
})

// Söm 2 (#207): en ny inläsning av uppföljningen, här med fel titel på delårsrapporten, granskas men ska inte
// publiceras. En utgivare kasserar den med motivering. Den syns som historik, och läsaren ser den publicerade
// uppföljningen som förut, utan notis. Bygger på testet av budget och utfall ovan.
test('en utgivare kasserar en granskad uppföljning (#207)', async ({ page, request }) => {
  const api = `http://127.0.0.1:${API_PORT}`
  const fore = await (await request.get(`${api}/api/budget-och-utfall/2027`)).json()
  expect(fore.aterkallad).toBe(false)

  // Bara årsmappen: planförutsättningarna har rättats i ett tidigare test och ska inte läsas in igen.
  const mapp = mkdtempSync(join(tmpdir(), 'budgetforslag-'))
  cpSync(join(process.cwd(), '..', 'backend', 'tests', 'fixtures', 'budgetforslag', '2027'), join(mapp, '2027'), {
    recursive: true,
  })
  const fil = join(mapp, '2027', 'uppfoljning.json')
  const data = JSON.parse(readFileSync(fil, 'utf8'))
  data.delarsrapport.titel = 'Delårsrapport april 2027'
  writeFileSync(fil, JSON.stringify(data))
  lasIn(mapp)

  await request.post(`${api}/api/auth/test/utgivare`)
  const [ny] = await (await request.get(`${api}/api/uppfoljning?status=utkast`)).json()
  await steg(request, 'uppfoljning', ny.id, 'granskning')

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  const granskad = page.locator('[data-testid="uppfoljningsutkast"][data-budgetar="2027"]')
  await expect(granskad.getByTestId('publicera-uppfoljning')).toBeVisible()
  await expect(granskad).toContainText('Delårsrapport april 2027')
  await granskad.getByTestId('kassera').click()
  // Motiveringen krävs.
  await granskad.getByTestId('spara-kassering').click()
  await expect(granskad.getByTestId('kassera-formular')).toBeVisible()
  await granskad.getByTestId('kassera-motivering').fill('Fel delårsrapport.')
  await granskad.getByTestId('spara-kassering').click()

  await expect(granskad).toHaveCount(0)
  const kasserad = page.locator(`[data-testid="aterkallad-uppfoljning"][data-id="${ny.id}"]`)
  await expect(kasserad).toHaveAttribute('data-kasserad', '')
  await expect(kasserad).toContainText('Kasserad')
  await expect(kasserad.getByTestId('aterkallelse')).toHaveText('Fel delårsrapport.')
  await expect(kasserad).toContainText('test-utgivare@kommunkollen.test')

  // Läsaren ser den publicerade uppföljningen som förut, utan notis.
  await page.request.post('/api/auth/logga-ut')
  const efter = await (await page.request.get('/api/budget-och-utfall/2027')).json()
  expect(efter.aterkallad).toBe(false)
  expect(efter.id).toBe(fore.id)
})

// Söm 2 (#208): en ny version av de publicerade planförutsättningarna granskas men ska inte publiceras. En utgivare
// kasserar den med motivering. Den syns som historik, och läsaren ser de publicerade planförutsättningarna som förut.
test('en utgivare kasserar granskade planförutsättningar (#208)', async ({ page, request }) => {
  const api = `http://127.0.0.1:${API_PORT}`
  const fore = (await (await request.get(`${api}/api/budget/2027`)).json()).planforutsattningar
  await request.post(`${api}/api/auth/test/redaktor`)
  const ny = await request.post(`${api}/api/planforutsattningar/${fore.id}/versioner`, { data: { motivering: 'Prov.' } })
  expect(ny.status()).toBe(201)
  const id = (await ny.json()).id
  await request.post(`${api}/api/auth/test/utgivare`)
  await steg(request, 'planforutsattningar', id, 'granskning')

  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  const granskad = page.locator('[data-testid="planutkast"][data-budgetar="2027"]')
  await expect(granskad.getByTestId('publicera')).toBeVisible()
  await granskad.getByTestId('kassera').click()
  // Motiveringen krävs.
  await granskad.getByTestId('spara-kassering').click()
  await expect(granskad.getByTestId('kassera-formular')).toBeVisible()
  await granskad.getByTestId('kassera-motivering').fill('Fel version.')
  await granskad.getByTestId('spara-kassering').click()

  await expect(granskad).toHaveCount(0)
  const kasserad = page.locator('[data-testid="aterkallad"][data-budgetar="2027"][data-kasserad]:not([data-nyckel])').first()
  await expect(kasserad).toContainText('Kasserad')
  await expect(kasserad.getByTestId('aterkallelse')).toHaveText('Fel version.')
  await expect(kasserad.getByTestId('ny-version')).toHaveCount(0)

  // Läsaren ser de publicerade planförutsättningarna som förut, utan notis.
  await page.request.post('/api/auth/logga-ut')
  const efter = await (await page.request.get('/api/budget/2027')).json()
  expect(efter.planforutsattningar.id).toBe(fore.id)
  expect(efter.aterkallat.planforutsattningar).toBe(false)
})

// Söm 2 (#247): ett budgetår med två budgetbehandlingar. Årsmappen är juni, med den antagna årsplanen och ett
// förslag, och undermappen `november/` har en ny årsplan från en ny majoritet, antagen i december. Läsaren ser som
// standard budgetbehandlingen med den gällande årsplanen, väljer mellan behandlingarna, ser ändringarna mot den
// tidigare årsplanen och att den tidigare är märkt med länk till den som ersatte den. Budgetåret 2021 ligger före
// de andra testernas år, så standardåret i jämförelsen påverkas inte. Dokumenten är tomma Word-filer.
test('ett budgetår med två budgetbehandlingar: tidigare och gällande årsplan (#247)', async ({ page, request }) => {
  const api = `http://127.0.0.1:${API_PORT}`
  const mapp = mkdtempSync(join(tmpdir(), 'budgetforslag-'))
  mkdirSync(join(mapp, '2021', 'november'), { recursive: true })
  for (const fil of ['2021/majoritet.docx', '2021/L.docx', '2021/november/M+S.docx']) writeFileSync(join(mapp, fil), 'PK')
  writeFileSync(
    join(mapp, '2021', 'budget.json'),
    JSON.stringify({
      behandling: { organ: 'KF', datum: '2020-06-15', paragraf: 90 },
      forslag: {
        'majoritet.docx': {
          partier: ['KD', 'MP', 'S'], titel: 'Årsplan 2021', antagen: true, skattesats: { procent: 23.34 },
          resultat: { procent: 2.3 }, ramar: [{ organ: 'Skolnämnden', mnkr: 640 }, { organ: 'Socialnämnden', mnkr: 880 }],
        },
        'L.docx': { titel: 'Budgetförslag 2021', skattesats: { procent: 23.24 }, resultat: { procent: 2.5 },
          ramar: [{ organ: 'Skolnämnden', mnkr: 650 }] },
      },
    }),
  )
  writeFileSync(
    join(mapp, '2021', 'november', 'budget.json'),
    JSON.stringify({
      behandling: { organ: 'KF', datum: '2020-12-14', paragraf: 200 },
      forslag: {
        'M+S.docx': {
          titel: 'Årsplan 2021 November', antagen: true, skattesats: { procent: 23.34 }, resultat: { procent: 2.0 },
          ramar: [{ organ: 'Skolnämnden', mnkr: 655 }, { organ: 'Kommunstyrelsen', mnkr: 180 }],
        },
      },
    }),
  )
  lasIn(mapp)

  // Utgivaren granskar och publicerar förslagen. Den som läste in godkänner inte sitt eget.
  await request.post(`${api}/api/auth/test/utgivare`)
  const utkast = (await (await request.get(`${api}/api/budgetforslag?status=utkast`)).json()).filter(
    (f: { budgetar: number }) => f.budgetar === 2021,
  )
  // Vid en ny körning mot samma databas är förslagen redan publicerade och inläsningen ändrar inget.
  for (const f of utkast) {
    await steg(request, 'budgetforslag', f.id, 'granskning')
    await steg(request, 'budgetforslag', f.id, 'publicering')
  }
  const publicerade = await (await request.get(`${api}/api/budget/2021`)).json()
  expect(publicerade.budgetbehandlingar.map((b: { budgetbehandling: string; forslag: number }) => [b.budgetbehandling, b.forslag]))
    .toEqual([['', 2], ['november', 1]])

  // Ett år med en budgetbehandling ser ut som förut: inget val.
  await page.goto('/politik/budget?ar=2027')
  await expect(page.getByTestId('budgetjamforelse')).toBeVisible()
  await expect(page.getByTestId('filter-budgetbehandling')).toHaveCount(0)
  await expect(page.getByTestId('andringar-mot-tidigare')).toHaveCount(0)

  // Som standard visas budgetbehandlingen med den gällande årsplanen.
  await page.goto('/politik/budget?ar=2021')
  const val = page.getByTestId('filter-budgetbehandling')
  await expect(val).toHaveValue('november')
  await expect(val.locator('option')).toHaveText(['Juni 2020', 'December 2020 (gällande årsplan)'])
  await expect(page.getByRole('heading', { name: 'Budgetförslag 2021, December 2020' })).toBeVisible()
  await expect(page.locator('th.forslag[data-nyckel]')).toHaveCount(1)
  await expect(page.getByTestId('tidigare-arsplan')).toHaveCount(0)

  // Ändringar mot tidigare årsplan: tidigare → gällande med skillnaden, och en nämnd som en av dem inte anger.
  const andr = page.getByTestId('andringar-mot-tidigare')
  await expect(andr.getByRole('heading', { name: 'Ändringar mot tidigare årsplan' })).toBeVisible()
  await expect(andr.locator('tr[data-organ="Skolnämnden"] td')).toHaveText(['640,0 mnkr', '655,0 mnkr', '+15,0 mnkr'])
  await expect(andr.locator('tr[data-organ="Socialnämnden"] td')).toHaveText(['880,0 mnkr', 'Anges inte', '–'])
  await expect(andr.locator('tr[data-organ="Kommunstyrelsen"] td')).toHaveText(['Anges inte', '180,0 mnkr', '–'])
  await expect(andr.locator('tr[data-rad="skattesats"] td').last()).toHaveText('oförändrad')
  await expect(andr.locator('tr[data-rad="resultat"]')).toContainText('2,3 % av skatter och bidrag')
  await expect(andr.locator('tr[data-rad="resultat"]')).toContainText('2,0 % av skatter och bidrag')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Läsaren väljer juni. Valet speglas i URL:en, och den tidigare årsplanen är märkt och länkar till den nya.
  await val.selectOption({ label: 'Juni 2020' })
  await expect(page).toHaveURL(/ar=2021&behandling=($|&)/)
  await expect(page.getByRole('heading', { name: 'Budgetförslag 2021, Juni 2020' })).toBeVisible()
  await expect(page.locator('th.forslag[data-nyckel]')).toHaveCount(2)
  await expect(page.locator('th.forslag[data-nyckel="majoritet"]').getByTestId('tidigare-arsplan-etikett')).toHaveText('Tidigare årsplan')
  const notis = page.getByTestId('tidigare-arsplan')
  await expect(notis).toHaveText(
    'Årsplan 2021 är en tidigare årsplan. Ersattes av Årsplan 2021 November (M+S), antagen i KF 14 dec 2020.',
  )
  // Varje budgetbehandling jämförs mot sin egen årsplan.
  await expect(page.locator('tr[data-organ="Skolnämnden"]').getByTestId('differens')).toHaveText('mot antagen +10,0 mnkr (+1,6 %)')
  await expect(page.getByTestId('andringar-mot-tidigare')).toHaveCount(0)
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Den tidigare årsplanen för sig är också märkt.
  await page.locator('th.forslag[data-nyckel="majoritet"]').getByTestId('forslagslank').click()
  await expect(page).toHaveURL(/\/politik\/budget\/2021\/majoritet$/)
  await expect(page.getByTestId('tidigare-arsplan')).toContainText('Tidigare årsplan. Ersattes av Årsplan 2021 November (M+S)')
  await page.getByTestId('tidigare-arsplan').getByRole('link', { name: 'Årsplan 2021 November (M+S)' }).click()
  await expect(page.getByTestId('filter-budgetbehandling')).toHaveValue('november')

  // Den nya årsplanen för sig, med undermappen i adressen.
  await page.locator('th.forslag[data-nyckel="november/M+S"]').getByTestId('forslagslank').click()
  await expect(page).toHaveURL(/\/politik\/budget\/2021\/november\/M\+S$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Årsplan 2021 November' })).toBeVisible()
  await expect(page.getByTestId('tidigare-arsplan')).toHaveCount(0)
  await page.getByTestId('alla-budgetforslag').click()
  await expect(page).toHaveURL(/ar=2021&behandling=november/)
})

// #266: investeringsbudget per nämnd i förslagen mot planförutsättningarna, och jämförelse av två förslag. I fixturen
// minskar Moderaterna Samhällsnämndens investeringar med 16 mnkr (s. 2), Sverigedemokraternas investeringar är avlästa
// utan ändringar och de övrigas är inte avlästa.

test('redaktören läser av investeringarna och utgivaren publicerar dem (#266)', async ({ page, request }) => {
  const api = `http://127.0.0.1:${API_PORT}`
  // En ny version av Liberalernas publicerade förslag, som redaktören läser av investeringarna i.
  await request.post(`${api}/api/auth/test/redaktor`)
  const publicerade = await (await request.get(`${api}/api/budgetforslag?status=publicerad`)).json()
  const l = publicerade.find((f: { budgetar: number; nyckel: string }) => f.budgetar === 2027 && f.nyckel === 'L')
  expect((await request.post(`${api}/api/budgetforslag/${l.id}/versioner`, { data: { motivering: 'Investeringarna läses av.' } })).ok()).toBeTruthy()

  await page.request.post('/api/auth/test/redaktor')
  await page.goto('/redaktion/budgetutkast')
  const utkast = page.locator('[data-testid="budgetutkast"][data-nyckel="L"]')
  await expect(utkast.getByTestId('investeringar')).toContainText('Investeringarna är inte avlästa')
  await utkast.getByRole('button', { name: 'Rätta' }).click()
  await utkast.getByTestId('lagg-till-investering').click()
  const rad = utkast.getByTestId('investeringsformular').locator('tbody tr').first()
  await rad.getByRole('textbox', { name: 'Nämnd' }).fill('Kommunstyrelsen')
  await rad.getByRole('textbox', { name: 'Investeringarnas förändring, mnkr' }).fill('5')
  await rad.getByRole('textbox', { name: 'Sida' }).fill('1')
  // Avläst följer av att en nämnd är angiven.
  await expect(utkast.getByTestId('investeringar-avlasta')).toBeDisabled()
  await rad.getByTestId('lagg-till-projekt').click()
  const projekt = utkast.getByTestId('projektfalt').first()
  await projekt.getByRole('textbox', { name: 'Investeringsprojekt' }).fill('Upprustning av stadshuset')
  await projekt.getByRole('textbox', { name: 'Projektets belopp, mnkr' }).fill('4')
  await projekt.getByRole('textbox', { name: 'Projektets sida' }).fill('1')
  await utkast.getByTestId('investeringar-totalt-falt').fill('152')
  await utkast.getByRole('textbox', { name: 'Totalsummans sida' }).fill('1')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])
  await utkast.getByTestId('spara').click()
  await expect(utkast.getByRole('status')).toHaveText('Sparat som utkast.')
  await utkast.getByRole('button', { name: 'Avbryt' }).click()

  // Utgivaren ser investeringarna med belopp, sidlänk och täckning före granskningen.
  await page.request.post('/api/auth/test/utgivare')
  await page.goto('/redaktion/budgetutkast')
  const inv = utkast.getByTestId('investeringar')
  const ks = inv.locator('tr', { has: page.getByRole('rowheader', { name: 'Kommunstyrelsen' }) })
  await expect(ks).toContainText('30 (+5)')
  await expect(ks.getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /\/original#page=1$/)
  await expect(ks.getByTestId('projekttackning')).toHaveText('projekt för +4 mnkr')
  await expect(inv.getByTestId('investeringsprojekt')).toContainText('Upprustning av stadshuset')
  await expect(inv.getByTestId('investeringar-totalt')).toContainText('152 (+5)')
  await expect(inv.getByTestId('investeringar-totalt')).toContainText('förslaget anger 152')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])
  await utkast.getByTestId('granska').click()
  await expect(utkast.getByTestId('publicera')).toBeVisible()
  // Medan publiceringen pågår säger statusraden det, och knapparna är avstängda så att ett andra klick inte skickar
  // anropet igen. Svaret fördröjs här, så att läget syns.
  let anrop = 0
  let slapp = () => {}
  const fordrojd = new Promise<void>((r) => (slapp = r))
  await page.route('**/api/budgetforslag/*/publicering', async (route) => {
    anrop += 1
    await fordrojd
    await route.continue()
  })
  await utkast.getByTestId('publicera').click()
  await expect(utkast.getByRole('status')).toHaveText('Publicerar … Det kan ta en stund.')
  await expect(utkast.getByTestId('publicera')).toBeDisabled()
  await expect(utkast.getByTestId('kassera')).toBeDisabled()
  await utkast.getByTestId('publicera').click({ force: true })
  slapp()
  await expect(page.locator('[data-testid="budgetutkast"][data-nyckel="L"]')).toHaveCount(0)
  expect(anrop).toBe(1)
  await page.unroute('**/api/budgetforslag/*/publicering')
})

test('läsaren ser investeringarna i översikten och på förslagets sida (#266)', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik/budget?ar=2027')
  const tabell = page.getByTestId('budgetjamforelse')
  // Cell 0 är planförutsättningarna, sedan majoriteten, L, M och SD.
  const sam = tabell.locator('tr[data-investering="Samhällsnämnden"] td')
  await expect(sam.nth(0)).toHaveText('112,0 mnkr')
  await expect(sam.nth(1)).toHaveText('Inte avlästa')
  await expect(sam.nth(2)).toHaveText('Oförändrad')
  await expect(sam.nth(3)).toContainText('96,0 mnkr')
  await expect(sam.nth(3).getByTestId('forandring')).toHaveText('−16,0 mnkr')
  await expect(sam.nth(3).getByRole('link', { name: '96,0 mnkr' })).toHaveAttribute('href', /#page=2$/)
  await expect(sam.nth(4)).toHaveText('Oförändrad')
  await expect(tabell.locator('tr[data-investering="Kommunstyrelsen"] td').nth(2)).toContainText('30,0 mnkr')
  const totalt = tabell.locator('tr[data-rad="investeringar"] td')
  await expect(totalt.nth(0)).toHaveText('147,0 mnkr')
  await expect(totalt.nth(1)).toHaveText('Investeringarna är inte avlästa')
  await expect(totalt.nth(3)).toContainText('131,0 mnkr')
  await expect(totalt.nth(4)).toContainText('147,0 mnkr')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Från översikten till jämförelsen av två förslag, med de två första förvalda.
  await page.getByTestId('jamfor-tva').click()
  await expect(page).toHaveURL(/\/politik\/budget\/2027\/jamfor\?a=majoritet&b=L$/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Jämför två budgetförslag')

  // Förslagets egen sida: investeringstabell och stapeldiagram mot planförutsättningen.
  await page.goto('/politik/budget/2027/M')
  const sektion = page.getByTestId('investeringar')
  await expect(sektion.locator('[data-nyckeltal="investeringar"]')).toContainText('131,0 mnkr')
  await expect(sektion.locator('[data-nyckeltal="investeringar"]')).toContainText('−16,0 mnkr mot planförutsättningarna (147,0 mnkr)')
  await expect(sektion.getByRole('list', { name: /Investeringarnas förändring mot planförutsättningarna per nämnd 2027/ })).toBeVisible()
  await expect(sektion.getByTestId('forandringsstapel').last()).toHaveAttribute('data-organ', 'Samhällsnämnden')
  await expect(sektion.locator('[data-organ="Samhällsnämnden"]').getByTestId('forandringsvarde')).toHaveText('−16,0 mnkr')
  await expect(sektion.getByTestId('investeringsprojekt')).toContainText('Investeringsnivån sänks i samhällsnämnden.')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])
  await sektion.getByRole('button', { name: 'Tabell' }).click()
  const t = sektion.getByTestId('tabell-investeringar')
  await expect(t.locator('tr[data-organ="Samhällsnämnden"] td').nth(2)).toHaveText('−16,0 mnkr')
  await expect(t.locator('tr[data-organ="Kommunstyrelsen"] td').nth(2)).toHaveText('oförändrad')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Ett förslag vars investeringar inte är avlästa.
  await page.goto('/politik/budget/2027/majoritet')
  await expect(page.getByTestId('investeringar-inte-avlasta')).toHaveText('Investeringarna är inte avlästa.')

  // "Jämför med …" från förslagets sida.
  await page.goto('/politik/budget/2027/M')
  await page.getByTestId('jamfor-med').locator('summary').click()
  await page.getByTestId('jamfor-med').locator('a[data-jamfor="SD"]').click()
  await expect(page).toHaveURL(/\/politik\/budget\/2027\/jamfor\?a=M&b=SD$/)
})

test('läsaren jämför två förslag med delbar adress (#266)', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik/budget/2027/jamfor?a=M&b=SD')
  const tabell = page.getByTestId('tva-forslag')
  await expect(page.getByTestId('val-a')).toHaveValue('M')
  await expect(page.getByTestId('val-b')).toHaveValue('SD')
  // Planförutsättningarna först, sedan A och B, och sist B − A.
  await expect(tabell.getByTestId('plankolumn')).toHaveCount(1)
  await expect(tabell.locator('thead th').nth(2)).toHaveAttribute('data-nyckel', 'M')
  await expect(tabell.locator('thead th').nth(3)).toHaveAttribute('data-nyckel', 'SD')
  await expect(tabell.getByTestId('skillnadskolumn')).toHaveText('B − A')
  await expect(page.getByTestId('olika-planforutsattningar')).toHaveCount(0)

  const ks = tabell.locator('tr[data-organ="Kommunstyrelsen"] td')
  await expect(ks.nth(0)).toHaveText('187,0 mnkr')
  await expect(ks.nth(1)).toContainText('150,0 mnkr')
  await expect(ks.nth(1).getByTestId('forandring')).toHaveText('−37,0 mnkr')
  await expect(ks.nth(2)).toContainText('184,3 mnkr')
  await expect(ks.nth(3)).toHaveText('+34,3 mnkr')
  const sam = tabell.locator('tr[data-investering="Samhällsnämnden"] td')
  await expect(sam.nth(0)).toHaveText('112,0 mnkr')
  await expect(sam.nth(1)).toContainText('96,0 mnkr')
  await expect(sam.nth(2)).toHaveText('Oförändrad')
  await expect(sam.nth(3)).toHaveText('+16,0 mnkr')
  await expect(tabell.locator('tr[data-rad="investeringar-totalt"] td').nth(3)).toHaveText('+16,0 mnkr')
  await expect(tabell.locator('tr[data-rad="skattesats"] td').nth(3)).toHaveText('+10 öre')
  await expect(tabell.locator('tr[data-rad="resultat"] td').nth(3)).toContainText('−0,5 procentenheter')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Valet speglas i adressen, och A och B kan byta plats.
  await page.getByTestId('val-b').selectOption('majoritet')
  await expect(page).toHaveURL(/a=M&b=majoritet$/)
  await expect(tabell.locator('tr[data-investering="Samhällsnämnden"] td').nth(2)).toHaveText('Inte avlästa')
  await expect(tabell.locator('tr[data-investering="Samhällsnämnden"] td').nth(3)).toHaveText('–')
  await page.getByTestId('byt-plats').click()
  await expect(page).toHaveURL(/a=majoritet&b=M$/)

  // En nyckel som inte finns.
  await page.goto('/politik/budget/2027/jamfor?a=M&b=X')
  await expect(page.getByTestId('saknat-forslag')).toHaveText('Förslaget X finns inte bland de publicerade budgetförslagen för 2027.')
  await expect(page.getByTestId('valj-tva')).toBeVisible()
})

// #283: Jämför två förslag har två diagram med en stapel för A och en för B per nämnd, och avsnittet Åtgärder per
// nämnd med A och B i två kolumner. Granskas med axe i ljust och mörkt läge, brett och på 390 px.

test('läsaren jämför två förslag i diagram och ser åtgärderna per nämnd (#283)', async ({ page }) => {
  await page.request.post('/api/auth/logga-ut')
  await page.goto('/politik/budget/2027/jamfor?a=M&b=SD')
  const diagram = page.getByTestId('tva-diagram')
  await expect(diagram.getByTestId('serieforklaring')).toContainText('A = ')
  await expect(diagram.locator('.seriepost[data-slag="a"]')).toContainText('Moderat')

  // Ramförändringen: en stapel per förslag, med bokstaven och beloppet i etiketten.
  const ramar = diagram.getByTestId('ramdiagram')
  await expect(ramar.getByRole('list', { name: /Ramförändring mot planförutsättningarna per nämnd, A och B, 2027/ })).toBeVisible()
  const ks = ramar.locator('[data-testid="tvaseriestapel"][data-organ="Kommunstyrelsen"]')
  await expect(ks.locator('[data-slag="a"]').getByTestId('serievarde')).toHaveText('A −37,0 mnkr')
  await expect(ks.locator('[data-slag="a"] .stapel')).toHaveCount(1)
  await expect(ks.locator('[data-slag="b"]').getByTestId('serievarde')).toContainText('B')
  // Nämnderna står i tabellens ordning.
  const organ = await page.getByTestId('tva-forslag').locator('tr[data-organ]').evaluateAll((r) => r.map((x) => x.getAttribute('data-organ')))
  expect(await ramar.getByTestId('tvaseriestapel').evaluateAll((r) => r.map((x) => x.getAttribute('data-organ')))).toEqual(organ)

  // Investeringarna: SD:s är avlästa men oförändrade, och står som text i stället för en stapel.
  const sam = diagram.getByTestId('investeringsdiagram').locator('[data-organ="Samhällsnämnden"]')
  await expect(sam.locator('[data-slag="a"]').getByTestId('serievarde')).toHaveText('A −16,0 mnkr')
  await expect(sam.locator('[data-slag="b"]').getByTestId('serievarde')).toHaveText('B Oförändrad')
  await expect(sam.locator('[data-slag="b"] .stapel')).toHaveCount(0)

  // Tabellen finns kvar under diagrammen.
  await expect(page.getByTestId('tva-forslag')).toBeVisible()

  // Åtgärder per nämnd: rubriken med båda ramförändringarna, och A och B i var sin kolumn.
  const atgarder = page.getByTestId('tva-atgarder')
  const ksA = atgarder.locator('[data-testid="namndatgarder"][data-organ="Kommunstyrelsen"]')
  await expect(ksA.getByRole('heading', { level: 3 })).toContainText('A −37,0 mnkr')
  const kolA = ksA.locator('[data-testid="atgardskolumn"][data-slag="a"]')
  const kolB = ksA.locator('[data-testid="atgardskolumn"][data-slag="b"]')
  await expect(kolA.getByTestId('atgardsgrupp')).toHaveText(['Besparingar'])
  await expect(kolA.getByTestId('atgard').first()).toContainText('Budgetminskning med 20 % Kommunstyrelseförvaltningen')
  await expect(kolA.getByTestId('atgard').first().getByRole('link', { name: 's. 1' })).toHaveAttribute('href', /#page=1$/)
  await expect(kolA.getByTestId('tackning')).toHaveText('åtgärder för −37,0 av −37,0 mnkr')
  // SD:s åtgärder är inte avlästa, och det står i stället för att ramen saknar åtgärder.
  await expect(kolB.getByTestId('atgardsstatus')).toHaveText('Åtgärderna är inte avlästa')
  // Investeringsprojekten står på en egen rad.
  const samA = atgarder.locator('[data-testid="namndatgarder"][data-organ="Samhällsnämnden"]')
  await expect(samA.locator('[data-testid="projektkolumn"][data-slag="a"]').getByTestId('investeringsprojekt')).toContainText(
    'Investeringsnivån sänks i samhällsnämnden.',
  )
  await expect(atgarder.getByTestId('investeringar-inte-avlasta')).toHaveCount(0)

  for (const schema of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: schema })
    for (const bredd of [1280, 390]) {
      await page.setViewportSize({ width: bredd, height: 900 })
      expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])
    }
  }
  // På 390 px står kolumnerna under varandra och sidan rullar inte i sidled.
  const [a, b] = await Promise.all([kolA.boundingBox(), kolB.boundingBox()])
  expect(b!.y).toBeGreaterThan(a!.y + a!.height - 1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.emulateMedia({ colorScheme: 'light' })

  // Ett förslag utan avlästa investeringar: texten i diagrammet, och en rad i åtgärdsavsnittet.
  await page.goto('/politik/budget/2027/jamfor?a=M&b=majoritet')
  const samB = page.getByTestId('investeringsdiagram').locator('[data-organ="Samhällsnämnden"] [data-slag="b"]')
  await expect(samB.getByTestId('serievarde')).toHaveText('B Inte avlästa')
  await expect(page.getByTestId('investeringar-inte-avlasta')).toHaveText('B, Årsplan 2027: Investeringarna är inte avlästa.')
  await expect(
    page.locator('[data-testid="namndatgarder"][data-organ="Samhällsnämnden"] [data-testid="projektkolumn"][data-slag="b"]'),
  ).toContainText('Investeringarna är inte avlästa')
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])

  // Med bara ett valt förslag finns varken diagram eller åtgärdsavsnitt, bara tabellen.
  await page.goto('/politik/budget/2027/jamfor?a=M')
  await expect(page.getByTestId('tva-forslag')).toBeVisible()
  await expect(page.getByTestId('tva-diagram')).toHaveCount(0)
  await expect(page.getByTestId('tva-atgarder')).toHaveCount(0)
})

test('två förslag från budgetbehandlingar med olika planförutsättningar (#266)', async ({ page, request }) => {
  const api = `http://127.0.0.1:${API_PORT}`
  const backend = join(process.cwd(), '..', 'backend')
  const mapp = mkdtempSync(join(tmpdir(), 'budgetforslag-'))
  mkdirSync(join(mapp, '2020', 'november'), { recursive: true })
  // Budgetårets planförutsättningar är fixturens, med fliken 2020, och novembers har en högre investeringsbudget för
  // Samhällsnämnden.
  const fixtur = join(backend, 'tests', 'fixtures', 'budgetforslag', 'planforutsattningar.xlsx')
  const skript =
    'import openpyxl, sys\n' +
    'for mal, sam in ((sys.argv[2], None), (sys.argv[3], 120)):\n' +
    '    b = openpyxl.load_workbook(sys.argv[1])\n' +
    "    b['2027'].title = '2020'\n" +
    '    for r in b[\'2020\'].iter_rows():\n' +
    "        if sam and r[0].value == 'Investeringar' and r[1].value == 'Samhällsnämnden': r[2].value = sam\n" +
    '    b.save(mal)\n'
  execFileSync('uv', ['run', 'python', '-c', skript, fixtur, join(mapp, 'planforutsattningar.xlsx'), join(mapp, '2020', 'november', 'planforutsattningar.xlsx')], { cwd: backend })
  for (const fil of ['2020/majoritet.docx', '2020/november/M+S.docx']) writeFileSync(join(mapp, fil), 'PK')
  writeFileSync(join(mapp, '2020', 'budget.json'), JSON.stringify({
    behandling: { organ: 'KF', datum: '2019-06-17', paragraf: 80 },
    forslag: { 'majoritet.docx': { partier: ['KD', 'MP', 'S'], titel: 'Årsplan 2020', antagen: true, resultat: { procent: 2.0 },
      ramar: [{ organ: 'Skolnämnden', forandring: 0 }], investeringar: { namnder: [{ organ: 'Samhällsnämnden', forandring: -2 }] } } },
  }))
  writeFileSync(join(mapp, '2020', 'november', 'budget.json'), JSON.stringify({
    behandling: { organ: 'KF', datum: '2019-11-25', paragraf: 150 },
    forslag: { 'M+S.docx': { titel: 'Årsplan 2020 November', antagen: true, resultat: { procent: 2.1 },
      ramar: [{ organ: 'Skolnämnden', forandring: 3 }], investeringar: { namnder: [{ organ: 'Samhällsnämnden', forandring: 5 }] } } },
  }))
  lasIn(mapp)

  await request.post(`${api}/api/auth/test/utgivare`)
  for (const vag of ['planforutsattningar', 'budgetforslag']) {
    const utkast = (await (await request.get(`${api}/api/${vag}?status=utkast`)).json()).filter((x: { budgetar: number }) => x.budgetar === 2020)
    for (const x of utkast) {
      await steg(request, vag, x.id, 'granskning')
      await steg(request, vag, x.id, 'publicering')
    }
  }

  await page.request.post('/api/auth/logga-ut')
  await page.goto(`/politik/budget/2020/jamfor?a=majoritet&b=${encodeURIComponent('november/M+S')}`)
  await expect(page.getByTestId('olika-planforutsattningar')).toContainText('Förslagen utgår från olika planförutsättningar.')
  const tabell = page.getByTestId('tva-forslag')
  // En plankolumn per förslag, och varje förslag mot sina egna planförutsättningar.
  await expect(tabell.getByTestId('plankolumn')).toHaveCount(2)
  await expect(tabell.getByTestId('plankolumn').nth(1)).toContainText('Planförutsättningar för B (November 2019)')
  const sam = tabell.locator('tr[data-investering="Samhällsnämnden"] td')
  await expect(sam.nth(0)).toHaveText('112,0 mnkr')
  await expect(sam.nth(1)).toHaveText('120,0 mnkr')
  await expect(sam.nth(2)).toContainText('110,0 mnkr')
  await expect(sam.nth(2).getByTestId('forandring')).toHaveText('−2,0 mnkr')
  await expect(sam.nth(3)).toContainText('125,0 mnkr')
  await expect(sam.nth(3).getByTestId('forandring')).toHaveText('+5,0 mnkr')
  await expect(sam.nth(4)).toHaveText('+15,0 mnkr')
  // Valet grupperar förslagen per budgetbehandling.
  await expect(page.getByTestId('val-b').locator('optgroup')).toHaveCount(2)
  expect((await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations).toEqual([])
})
