// Gör bilden som visas när en länk till Kommunkollen delas i sociala medier (#305): public/delning.png, 1200 × 630 px.
// Bilden ritas som en HTML-sida i Chromium (Playwright, som redan finns för e2e-testerna) och fotograferas. Typsnittet
// är Inter 600 från @fontsource och logotypen platsvarumärkets vita, båda lokala filer. Inget hämtas utifrån.
//
// Kör från frontend/:  npm ci && npx playwright install chromium && node scripts/delningsbild.mjs
//
// Färgerna följer docs/design.md: sidhuvudets djupblå (--sidhuvud) och vit text (--sidhuvud-ink). Inga partifärger,
// inget foto. Logotypen används som den är, i sin egen storlek (platsvarumärkets regler).

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const fil = (sokvag) => fileURLToPath(new URL(sokvag, import.meta.url))
const dataUrl = (sokvag, typ) => `data:${typ};base64,${readFileSync(fil(sokvag)).toString('base64')}`

const BREDD = 1200
const HOJD = 630
const SIDHUVUD = '#0c3a5e'
const SIDHUVUD_INK = '#ffffff'

const inter = (delmangd) =>
  dataUrl(`../node_modules/@fontsource/inter/files/inter-${delmangd}-600-normal.woff2`, 'font/woff2')
const logotyp = dataUrl('../public/platsvarumarke/logotyp-vit.png', 'image/png')

const html = `<!doctype html>
<html lang="sv">
<head>
<meta charset="utf-8">
<style>
  @font-face { font-family: 'Inter'; font-weight: 600; src: url(${inter('latin')}) format('woff2'); unicode-range: U+0000-00FF; }
  @font-face { font-family: 'Inter'; font-weight: 600; src: url(${inter('latin-ext')}) format('woff2'); unicode-range: U+0100-024F; }
  * { margin: 0; box-sizing: border-box; }
  html, body { width: ${BREDD}px; height: ${HOJD}px; }
  body {
    background: ${SIDHUVUD};
    color: ${SIDHUVUD_INK};
    font-family: 'Inter', sans-serif;
    font-weight: 600;
    display: grid;
    grid-template-rows: auto 1fr auto;
    padding: 64px 72px 56px;
  }
  .logotyp { display: block; width: 360px; height: 85px; }
  .mitt { align-self: center; text-align: center; padding-bottom: 8px; }
  .ordmarke { font-size: 104px; line-height: 1.1; letter-spacing: -0.02em; }
  .undertext { font-size: 36px; line-height: 1.3; margin-top: 20px; }
  .avsandare { font-size: 24px; line-height: 1.4; text-align: center; border-top: 1px solid rgba(255, 255, 255, 0.35); padding-top: 24px; }
</style>
</head>
<body>
  <img class="logotyp" src="${logotyp}" alt="Härnösand Höga Kusten">
  <div class="mitt">
    <div class="ordmarke">Kommunkollen</div>
    <div class="undertext">Insyn i kommunpolitiken i Härnösand</div>
  </div>
  <div class="avsandare">Oberoende granskning. Inte en kanal för Härnösands kommun.</div>
</body>
</html>`

const webblasare = await chromium.launch()
try {
  const sida = await webblasare.newPage({ viewport: { width: BREDD, height: HOJD }, deviceScaleFactor: 1 })
  await sida.setContent(html, { waitUntil: 'load' })
  await sida.evaluate(() => document.fonts.ready)
  const inlasta = await sida.evaluate(() => [...document.fonts].filter((f) => f.status === 'loaded').length)
  if (inlasta === 0) throw new Error('Inter laddades inte')
  const mal = fil('../public/delning.png')
  await sida.screenshot({ path: mal, type: 'png' })
  console.log(`Skrev ${mal}`)
} finally {
  await webblasare.close()
}
