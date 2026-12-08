import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

// Delning i sociala medier (#305) mot nginx-containrarna. Tjänsterna som hämtar förhandsvisningar släpps in i
// robots.txt för startsidan och delningsbilden, och index.html har delningstaggarna med fullständig adress när
// PUBLIK_URL är en https-adress. Adresserna kommer från CI-jobbet nginx.

const STANGD = process.env.NGINX_STANGD // ANONYM_LASNING=false, ingen PUBLIK_URL
const OPPEN = process.env.NGINX_UTAN_TOKEN // ANONYM_LASNING=true, ingen PUBLIK_URL
const DELNING = process.env.NGINX_DELNING // ANONYM_LASNING=false, PUBLIK_URL=https://kommunkollen.example/
const DELNING_HTTP = process.env.NGINX_DELNING_HTTP // PUBLIK_URL med http
const DELNING_FEL = process.env.NGINX_DELNING_FEL // PUBLIK_URL med citattecken och skript
const BAS = 'https://kommunkollen.example'

const FORHANDSVISARE = [
  'facebookexternalhit',
  'Facebot',
  'LinkedInBot',
  'Twitterbot',
  'Slackbot',
  'Slackbot-LinkExpanding',
  'Discordbot',
  'TelegramBot',
  'WhatsApp',
]
const SOKROBOTAR = ['Googlebot', 'Bingbot', 'GPTBot', 'CCBot']
const BESKRIVNING =
  'Insyn i hur kommunpolitiken i Härnösand bedrivs: sammanträden, beslut, voteringar och budget. Oberoende av kommunen.'

/**
 * Avgör om `agent` får hämta `sokvag` enligt robots.txt, som RFC 9309: grupperna med agentens namn gäller, annars
 * gruppen *. Den längsta matchande regeln vinner, och vid lika längd vinner Allow. * och $ stöds i mönstren.
 */
function tillats(robots: string, agent: string, sokvag: string): boolean {
  type Grupp = { agenter: string[]; regler: { tillat: boolean; monster: string }[] }
  const grupper: Grupp[] = []
  let aktuell: Grupp | null = null
  for (const rad of robots.split('\n')) {
    const m = /^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$/.exec(rad.replace(/#.*/, ''))
    if (!m) continue
    const [falt, varde] = [m[1].toLowerCase(), m[2]]
    if (falt === 'user-agent') {
      if (!aktuell || aktuell.regler.length) grupper.push((aktuell = { agenter: [], regler: [] }))
      aktuell.agenter.push(varde.toLowerCase())
    } else if ((falt === 'allow' || falt === 'disallow') && aktuell) {
      aktuell.regler.push({ tillat: falt === 'allow', monster: varde })
    }
  }
  const egna = grupper.filter((g) => g.agenter.includes(agent.toLowerCase()))
  const regler = (egna.length ? egna : grupper.filter((g) => g.agenter.includes('*'))).flatMap((g) => g.regler)
  let basta: { tillat: boolean; langd: number } | null = null
  for (const { tillat, monster } of regler) {
    if (!monster) continue
    const ankrad = monster.endsWith('$')
    const kropp = (ankrad ? monster.slice(0, -1) : monster)
      .split('*')
      .map((d) => d.replace(/[.+?^${}()|[\]\\]/g, '\\$&'))
      .join('.*')
    if (!new RegExp(`^${kropp}${ankrad ? '$' : ''}`).test(sokvag)) continue
    if (!basta || monster.length > basta.langd || (monster.length === basta.langd && tillat)) {
      basta = { tillat, langd: monster.length }
    }
  }
  return basta ? basta.tillat : true
}

async function hamtaRobots(request: APIRequestContext, bas: string) {
  const svar = await request.get(`${bas}/robots.txt`)
  expect(svar.status()).toBe(200)
  expect(svar.headers()['content-type']).toContain('text/plain')
  return svar.text()
}

/** Metataggarna i sidans head, tolkade som en webbläsare gör, så att taggar i en kommentar inte räknas. */
async function metataggar(page: Page, request: APIRequestContext, adress: string) {
  const svar = await request.get(adress)
  expect(svar.status()).toBe(200)
  const html = await svar.text()
  return page.evaluate((html) => {
    const dok = new DOMParser().parseFromString(html, 'text/html')
    return [...dok.head.querySelectorAll('meta[property], meta[name]')].map((m) => [
      m.getAttribute('property') ?? m.getAttribute('name') ?? '',
      m.getAttribute('content') ?? '',
    ])
  }, html)
}

const delningstaggar = (taggar: string[][]) => taggar.filter(([namn]) => /^(og|twitter):/.test(namn))

test.describe('robots.txt', () => {
  test('stängd läsning: förhandsvisarna får sidorna och bilden men inte /api, övriga stoppas', async ({ request }) => {
    test.skip(!STANGD || !DELNING, 'NGINX_STANGD och NGINX_DELNING sätts av CI-jobbet nginx')
    for (const bas of [STANGD!, DELNING!]) {
      const robots = await hamtaRobots(request, bas)
      for (const agent of FORHANDSVISARE) {
        for (const sokvag of ['/', '/delning.png', '/sammantraden/123', '/arenden/1?flik=2']) {
          expect(tillats(robots, agent, sokvag), `${agent} ${sokvag}`).toBe(true)
        }
        for (const sokvag of ['/api/status', '/api/sammantraden/1']) {
          expect(tillats(robots, agent, sokvag), `${agent} ${sokvag}`).toBe(false)
        }
      }
      for (const agent of SOKROBOTAR) {
        for (const sokvag of ['/', '/delning.png', '/sammantraden']) {
          expect(tillats(robots, agent, sokvag), `${agent} ${sokvag}`).toBe(false)
        }
      }
      // X-Robots-Tag ligger kvar, också på bilden.
      for (const sokvag of ['/', '/delning.png']) {
        const svar = await request.get(`${bas}${sokvag}`)
        expect(svar.headers()['x-robots-tag'], sokvag).toBe('noindex, nofollow')
      }
    }
  })

  test('öppen läsning: alla får allt', async ({ request }) => {
    test.skip(!OPPEN, 'NGINX_UTAN_TOKEN sätts av CI-jobbet nginx')
    const robots = await hamtaRobots(request, OPPEN!)
    for (const agent of [...FORHANDSVISARE, ...SOKROBOTAR]) {
      for (const sokvag of ['/', '/delning.png', '/sammantraden']) {
        expect(tillats(robots, agent, sokvag), `${agent} ${sokvag}`).toBe(true)
      }
    }
  })

  test('tolken följer RFC 9309', () => {
    const robots = 'User-agent: a\nAllow: /$\nDisallow: /\n\nUser-agent: *\nDisallow: /x\n'
    expect(tillats(robots, 'A', '/')).toBe(true)
    expect(tillats(robots, 'a', '/b')).toBe(false)
    expect(tillats(robots, 'b', '/b')).toBe(true)
    expect(tillats(robots, 'b', '/xy')).toBe(false)
  })
})

test.describe('delningstaggar', () => {
  test('med PUBLIK_URL: taggarna med fullständig adress på alla sidor', async ({ page, request }) => {
    test.skip(!DELNING, 'NGINX_DELNING sätts av CI-jobbet nginx')
    for (const sokvag of ['/', '/sammantraden/1', '/redaktion']) {
      const taggar = await metataggar(page, request, `${DELNING}${sokvag}`)
      expect(delningstaggar(taggar), sokvag).toEqual([
        ['og:type', 'website'],
        ['og:locale', 'sv_SE'],
        ['og:site_name', 'Kommunkollen Härnösand'],
        ['og:title', 'Kommunkollen Härnösand'],
        ['og:description', BESKRIVNING],
        ['og:url', `${BAS}/`],
        ['og:image', `${BAS}/delning.png`],
        ['og:image:type', 'image/png'],
        ['og:image:width', '1200'],
        ['og:image:height', '630'],
        [
          'og:image:alt',
          'Kommunkollen. Insyn i kommunpolitiken i Härnösand. Oberoende granskning. Inte en kanal för Härnösands kommun.',
        ],
        ['twitter:card', 'summary_large_image'],
      ])
      expect(taggar).toContainEqual(['description', BESKRIVNING])
    }
    // CSP:n är oförändrad: inga externa resurser.
    const svar = await request.get(`${DELNING}/`)
    expect(svar.headers()['content-security-policy']).toContain("img-src 'self' data:;")
  })

  test('utan PUBLIK_URL, med http eller med ogiltig adress: inga delningstaggar', async ({ page, request }) => {
    test.skip(!STANGD || !DELNING_HTTP || !DELNING_FEL, 'Adresserna sätts av CI-jobbet nginx')
    for (const bas of [STANGD!, DELNING_HTTP!, DELNING_FEL!]) {
      const taggar = await metataggar(page, request, `${bas}/`)
      expect(delningstaggar(taggar), bas).toEqual([])
      expect(taggar).toContainEqual(['description', BESKRIVNING])
      const html = await (await request.get(`${bas}/`)).text()
      expect(html, bas).not.toContain('<script>alert')
    }
  })
})

test('/delning.png svarar 200 utan inloggning och är 1200 × 630 px', async ({ request }) => {
  test.skip(!STANGD || !DELNING, 'NGINX_STANGD och NGINX_DELNING sätts av CI-jobbet nginx')
  for (const bas of [STANGD!, DELNING!]) {
    const svar = await request.get(`${bas}/delning.png`)
    expect(svar.status()).toBe(200)
    expect(svar.headers()['content-type']).toBe('image/png')
    const png = await svar.body()
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630])
  }
})
