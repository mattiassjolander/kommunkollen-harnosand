// Sökförslag (#246): genvägar till sidor medan man skriver i sökrutan. Listan över namn och titlar hämtas en gång
// när en sökruta får fokus (`/api/sok/forslag`, cachad i en timme) och filtreras här vid varje tangenttryckning,
// så att skrivandet inte ger några förfrågningar till servern och inga sökfrågor lämnar webbläsaren.

export type Forslagstyp = 'ledamot' | 'organ' | 'styrande_dokument' | 'arende'

export interface Sokforslag {
  typ: Forslagstyp
  rubrik: string
  lank: string
  diarienummer?: string[]
  datum?: string
}

/** En del av en text, där de markerade delarna är det som matchade. */
export interface Textdel {
  text: string
  markerad: boolean
}

export interface Traff {
  forslag: Sokforslag
  rubrik: Textdel[]
  /** Diarienumret som matchade, med den matchade delen markerad. */
  diarienummer: Textdel[] | null
}

export const TYPORDNING: Forslagstyp[] = ['ledamot', 'organ', 'styrande_dokument', 'arende']
export const GRUPPNAMN: Record<Forslagstyp, string> = {
  ledamot: 'Ledamöter',
  organ: 'Organ',
  styrande_dokument: 'Styrande dokument',
  arende: 'Ärenden',
}
export const MAX_FORSLAG = 8
export const MINSTA_LANGD = 2

// Ord är följder av bokstäver och siffror. å, ä och ö är egna bokstäver: de jämförs aldrig som a och o.
const ORD = /[\p{L}\p{N}]+/gu

const gemener = (text: string) => text.toLocaleLowerCase('sv')

/**
 * Diarienumrets form för jämförelse: gemener, ett mellanslag och inga mellanslag kring / och - (som `normalisera`
 * i backend). `karta` ger för varje tecken i den normaliserade formen dess plats i originalet.
 */
function normaliseraMedKarta(text: string): { norm: string; karta: number[] } {
  const tecken: { c: string; i: number }[] = []
  for (let i = 0; i < text.length; i++) {
    const c = gemener(text[i])
    if (/\s/.test(c)) {
      if (tecken.length && tecken[tecken.length - 1].c !== ' ') tecken.push({ c: ' ', i })
    } else tecken.push({ c, i })
  }
  if (tecken.length && tecken[tecken.length - 1].c === ' ') tecken.pop()
  const kvar = tecken.filter(
    (t, n) => t.c !== ' ' || !(/[/-]/.test(tecken[n - 1]?.c ?? '') || /[/-]/.test(tecken[n + 1]?.c ?? '')),
  )
  return { norm: kvar.map((t) => t.c).join(''), karta: kvar.map((t) => t.i) }
}

export function normaliseraDiarienummer(text: string): string {
  return normaliseraMedKarta(text).norm
}

function ordborjan(text: string): { start: number; ord: string }[] {
  return [...text.matchAll(ORD)].map((m) => ({ start: m.index ?? 0, ord: gemener(m[0]) }))
}

/** Rubriken med markeringar, om varje ord i frågan är början på ett ord i rubriken. Annars null. */
export function matchaRubrik(rubrik: string, fraga: string): Textdel[] | null {
  const fragord = [...fraga.matchAll(ORD)].map((m) => gemener(m[0]))
  if (!fragord.length) return null
  const ord = ordborjan(rubrik)
  const markerat = new Array<boolean>(rubrik.length).fill(false)
  const anvanda = new Set<number>()
  for (const f of fragord) {
    // Varje ord i frågan matchar ett eget ord i rubriken, det första som börjar så.
    const i = ord.findIndex((o, n) => !anvanda.has(n) && o.ord.startsWith(f))
    if (i < 0) return null
    anvanda.add(i)
    markerat.fill(true, ord[i].start, ord[i].start + f.length)
  }
  return delar(rubrik, markerat)
}

/** Diarienumret med markering, om det börjar med frågan ("KS 2025/1", "ks/2025-1"). Annars null. */
export function matchaDiarienummer(diarienummer: string, fraga: string): Textdel[] | null {
  const f = normaliseraDiarienummer(fraga)
  const { norm, karta } = normaliseraMedKarta(diarienummer)
  if (!f || !norm.startsWith(f)) return null
  const slut = karta[f.length - 1] + 1
  return delar(diarienummer, new Array<boolean>(diarienummer.length).fill(false).fill(true, 0, slut))
}

function delar(text: string, markerat: boolean[]): Textdel[] {
  const ut: Textdel[] = []
  for (let i = 0; i < text.length; i++) {
    const sista = ut[ut.length - 1]
    if (sista && sista.markerad === markerat[i]) sista.text += text[i]
    else ut.push({ text: text[i], markerad: markerat[i] })
  }
  return ut
}

const sorterare = new Intl.Collator('sv')

/**
 * Högst `max` förslag för frågan, grupperade som ledamöter, organ, styrande dokument och ärenden.
 * Inom en grupp står en rubrik som börjar med frågan först, sedan i bokstavsordning. Ärendena står nyast först.
 */
export function filtrera(lista: Sokforslag[], fraga: string, max = MAX_FORSLAG): Traff[] {
  const q = fraga.trim()
  if (q.length < MINSTA_LANGD) return []
  const traffar: (Traff & { borjar: boolean })[] = []
  for (const forslag of lista) {
    const rubrik = matchaRubrik(forslag.rubrik, q)
    let diarienummer: Textdel[] | null = null
    for (const d of forslag.diarienummer ?? []) {
      diarienummer = matchaDiarienummer(d, q)
      if (diarienummer) break
    }
    if (!rubrik && !diarienummer) continue
    traffar.push({
      forslag,
      rubrik: rubrik ?? [{ text: forslag.rubrik, markerad: false }],
      diarienummer,
      borjar: !!rubrik && gemener(forslag.rubrik).startsWith(gemener(q)),
    })
  }
  traffar.sort((a, b) => {
    const typ = TYPORDNING.indexOf(a.forslag.typ) - TYPORDNING.indexOf(b.forslag.typ)
    if (typ) return typ
    if (a.forslag.typ === 'arende') return (b.forslag.datum ?? '').localeCompare(a.forslag.datum ?? '')
    if (a.borjar !== b.borjar) return a.borjar ? -1 : 1
    return sorterare.compare(a.forslag.rubrik, b.forslag.rubrik)
  })
  return traffar.slice(0, max).map(({ forslag, rubrik, diarienummer }) => ({ forslag, rubrik, diarienummer }))
}

/** Förslagen i grupper, i den ordning de visas. */
export function gruppera(traffar: Traff[]): { typ: Forslagstyp; namn: string; traffar: Traff[] }[] {
  return TYPORDNING.map((typ) => ({ typ, namn: GRUPPNAMN[typ], traffar: traffar.filter((t) => t.forslag.typ === typ) }))
    .filter((g) => g.traffar.length)
}

let hamtning: Promise<Sokforslag[]> | null = null

/** Förslagslistan, hämtad en gång per sidvisning. Webbläsarens cache sparar den i en timme. */
export function hamtaForslag(): Promise<Sokforslag[]> {
  if (!hamtning) {
    hamtning = fetch('/api/sok/forslag')
      .then((svar) => {
        if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
        return svar.json() as Promise<{ forslag: Sokforslag[] }>
      })
      .then((d) => d.forslag)
      .catch(() => {
        hamtning = null // till exempel innan inloggningen: försök igen nästa gång rutan får fokus
        return []
      })
  }
  return hamtning
}
