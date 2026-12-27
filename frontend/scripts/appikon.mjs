// Gör appikonerna (#375) i public/ikoner: en lupp över raderna i ett protokoll, godkänd av beställaren 2026-12-27.
// Ikonen ritas som SVG i Chromium (Playwright, som redan finns för e2e-testerna) och fotograferas. Inget hämtas utifrån.
//
// Kör från frontend/:  npm ci && npx playwright install chromium && node scripts/appikon.mjs
//
// Färgerna följer docs/design.md: sidhuvudets djupblå (--sidhuvud), vitt (--sidhuvud-ink) och mörka lägets --accent för
// raderna. Allt som bär information ligger inom Androids säkra yta, en cirkel med 40 procent av bredden som radie. Därför
// duger samma bild till alla former: telefonen rundar själv hörnen.

import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const BLA = '#0c3a5e'
const VIT = '#ffffff'
const LJUSBLA = '#6cb6ea'

const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" style="display:block;width:100vw;height:100vh">
  <rect width="512" height="512" fill="${BLA}"/>
  <circle cx="232" cy="232" r="116" fill="none" stroke="${VIT}" stroke-width="34"/>
  <path d="M322 322L384 384" stroke="${VIT}" stroke-width="46" stroke-linecap="round"/>
  <path d="M184 196H280M184 234H280M184 272H244" stroke="${LJUSBLA}" stroke-width="22" stroke-linecap="round"/>
</svg>`

const IKONER = { 'ikon-192.png': 192, 'ikon-512.png': 512, 'apple-touch-icon.png': 180 }

const webblasare = await chromium.launch()
try {
  for (const [namn, storlek] of Object.entries(IKONER)) {
    const sida = await webblasare.newPage({ viewport: { width: storlek, height: storlek }, deviceScaleFactor: 1 })
    await sida.setContent(`<body style="margin:0">${svg}</body>`)
    const mal = fileURLToPath(new URL(`../public/ikoner/${namn}`, import.meta.url))
    await sida.screenshot({ path: mal, type: 'png' })
    console.log(`Skrev ${mal}`)
  }
} finally {
  await webblasare.close()
}
