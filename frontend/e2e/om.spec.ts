import { expect, test } from '@playwright/test'
import { REDAKTIONSUPPGIFTER as u } from '../src/redaktionsuppgifter'
import { forstaPlatshallare, visarEpost, visarUppgift } from './redaktionsuppgifter'

// Om Kommunkollen (#197): en egen sida med avsnitten i beslutad ordning, platshållare för det redaktionen fyller i,
// undervyerna i gruppen Om Kommunkollen och länkraden längst ner i sidomenyn.

const AVSNITT = [
  'Vem står bakom',
  'Syfte',
  'Oberoende',
  'Jävsdeklaration',
  'Finansiering',
  'Metod',
  'AI-användning',
  'Så läser du sidan',
  'Rättelsepolicy',
  'Kontakt',
  'Öppen källkod och licens',
]

test('Om-sidan har avsnitten i ordning och visar platshållarna tydligt', async ({ page }) => {
  await page.goto('/om')
  await expect(page.getByRole('heading', { name: 'Om Kommunkollen', level: 1 })).toBeVisible()
  await expect(page).toHaveTitle('Om Kommunkollen · Kommunkollen Härnösand')
  await expect(page.getByTestId('brodsmula')).toHaveText('Om Kommunkollen ›')
  await expect(page.getByTestId('om-avsnitt').getByRole('heading', { level: 2 })).toHaveText(AVSNITT)

  // Ingenting om personer, kontakt eller pengar är gissat: varje uppgift ur redaktionsuppgifter.ts syns, som
  // platshållare tills redaktionen har fyllt i den.
  const vem = page.getByRole('region', { name: 'Vem står bakom' })
  await visarUppgift(vem, u.ansvarigUtgivare)
  await visarUppgift(vem, u.organisation)
  await expect(vem).toContainText(u.uppdrag)
  await expect(vem.getByRole('link', { name: u.webbplats.namn })).toHaveAttribute('href', u.webbplats.url)
  // Jävsdeklarationen läses från API:t (#270) och testas med konton i redaktionen.spec.ts. Utan redaktörer och
  // utgivare säger sidan det.
  const redaktion = await (await page.request.get('/api/redaktionen')).json()
  if (redaktion.length) await expect(page.getByTestId('redaktionsmedlem')).toHaveCount(redaktion.length)
  else await expect(page.getByTestId('javsdeklaration-tom')).toBeVisible()
  // Oberoende hänvisar till jävsdeklarationen, där redaktionens partitillhörighet redovisas, i stället för att
  // påstå att redaktionen saknar en.
  const oberoende = page.getByRole('region', { name: 'Oberoende' })
  await expect(oberoende).not.toContainText('obunden')
  await expect(oberoende.getByRole('link', { name: 'jävsdeklarationen' })).toHaveAttribute('href', '#om-jav')
  await expect(page.getByTestId('samma-metod')).toContainText('Samma metod gäller för alla partier')
  const finansiering = page.getByRole('region', { name: 'Finansiering' })
  for (const varde of Object.values(u.finansiering)) await visarUppgift(finansiering, varde)
  await visarEpost(page.getByRole('region', { name: 'Kontakt' }), u.epost)
  await expect(page.getByRole('region', { name: 'Finansiering' })).toContainText(
    'inga annonser och får inga bidrag från partier eller från Härnösands kommun',
  )

  // Så läser du sidan förklarar markeringarna med samma utseende som på resten av sidan.
  const markeringar = page.getByTestId('markeringar')
  for (const text of ['Automatiskt tolkad, ej granskad', 'Granskad av redaktionen', 'Innehåller felaktigheter', 'Analys']) {
    await expect(markeringar).toContainText(text)
  }

  // Licenserna: AGPL-3.0 för koden, CC0 för plattformens egna sammanställningar.
  const licens = page.getByRole('region', { name: 'Öppen källkod och licens' })
  await expect(page.getByTestId('repo')).toHaveAttribute('href', 'https://github.com/mattiassjolander/kommunkollen-harnosand')
  await expect(licens.getByRole('link', { name: 'GNU Affero General Public License 3.0' })).toHaveAttribute(
    'href',
    /\/blob\/main\/LICENSE$/,
  )
  await expect(licens.getByRole('link', { name: 'CC0 1.0' })).toHaveAttribute('href', /publicdomain\/zero\/1\.0/)
  await expect(licens).toContainText('allmänna handlingar och omfattas inte av licensen')

  // Rättelsepolicyn länkar till de publicerade rättelserna, och Metod till Datakällor.
  await page.getByTestId('publicerade-rattelser').click()
  await expect(page).toHaveURL(/\/politik\/avvikelser$/)
  await page.goBack()
  await page.getByRole('region', { name: 'Metod' }).getByRole('link', { name: 'Datakällor' }).click()
  await expect(page).toHaveURL(/\/datakallor$/)
})

test('gruppen Om Kommunkollen har fyra undervyer och sidomenyn en länkrad', async ({ page }) => {
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Huvudvyer' })
  await nav.getByRole('link', { name: 'Om Kommunkollen' }).click()
  await expect(page).toHaveURL(/\/om$/)
  await expect(nav.getByRole('list', { name: 'Om Kommunkollen' }).getByRole('link')).toHaveText([
    'Om',
    'Datakällor',
    'Integritet',
    'Tillgänglighet',
  ])
  await expect(nav.getByRole('link', { name: 'Om', exact: true })).toHaveAttribute('aria-current', 'page')

  // Länkraden Om · Integritet · Tillgänglighet längst ner i sidomenyn, under avsändartexten.
  const lankrad = page.getByRole('navigation', { name: 'Om webbplatsen' })
  await expect(lankrad).toHaveText('Om · Integritet · Tillgänglighet')
  for (const [namn, adress] of [
    ['Integritet', '/integritet'],
    ['Tillgänglighet', '/tillganglighet'],
    ['Om', '/om'],
  ]) {
    await lankrad.getByRole('link', { name: namn, exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`${adress}$`))
    await expect(page.getByRole('heading', { name: namn === 'Om' ? 'Om Kommunkollen' : namn, level: 1 })).toBeVisible()
    await expect(page.getByTestId('brodsmula')).toHaveText('Om Kommunkollen ›')
  }
})

test('Om-sidan fungerar i mörkt läge och på mobil', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/om')
  await expect(page.getByRole('heading', { name: 'Om Kommunkollen', level: 1 })).toBeVisible()

  // Sidan skrollar inte i sidled, och platshållarna bryts i stället för att sticka ut.
  const bredd = await page.evaluate(() => document.documentElement.scrollWidth)
  expect(bredd).toBeLessThanOrEqual(375)
  const platshallare = await forstaPlatshallare(page.locator('main'))
  if (platshallare) {
    expect(await platshallare.evaluate((e) => getComputedStyle(e).borderTopStyle)).toBe('dashed')
    const text = await platshallare.evaluate((e) => getComputedStyle(e).color)
    const kort = await page
      .getByRole('region', { name: 'Vem står bakom' })
      .evaluate((e) => getComputedStyle(e).backgroundColor)
    expect(text).not.toBe(kort)
  }

  // Länkraden nås genom menyn.
  await page.getByTestId('menyknapp').click()
  const lankrad = page.getByRole('navigation', { name: 'Om webbplatsen' })
  await expect(lankrad).toBeVisible()
  await lankrad.getByRole('link', { name: 'Integritet' }).click()
  await expect(page).toHaveURL(/\/integritet$/)
  await expect(lankrad).toBeHidden()
})
