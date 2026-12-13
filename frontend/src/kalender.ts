// Datum och layout för kalendern (#269). Datum är strängar ÅÅÅÅ-MM-DD och räknas i UTC, så att sommartid inte
// flyttar någon dag. Veckan börjar på måndag och veckonumren följer ISO 8601, som i Sverige.
import type { Kalenderhandelse } from './api'

export type Kalendervy = 'manad' | 'vecka' | 'dag' | 'lista'
export const VYER: { id: Kalendervy; namn: string }[] = [
  { id: 'manad', namn: 'Månad' },
  { id: 'vecka', namn: 'Vecka' },
  { id: 'dag', namn: 'Dag' },
  { id: 'lista', namn: 'Lista' },
]

/** Första och sista timmen i vecko- och dagvyns tidsrutnät. */
export const FORSTA_TIMME = 7
export const SISTA_TIMME = 21
/** Längden på ett block när sluttiden saknas, i minuter. */
export const STANDARDLANGD = 180

const utc = (datum: string) => new Date(`${datum}T12:00:00Z`)
const iso = (d: Date) => d.toISOString().slice(0, 10)

export function giltigtDatum(s: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(utc(s).getTime()) && iso(utc(s)) === s
}

export function plusDagar(datum: string, dagar: number): string {
  const d = utc(datum)
  d.setUTCDate(d.getUTCDate() + dagar)
  return iso(d)
}

/** Samma dag i månaden `steg` månader bort, eller månadens sista dag om den är kortare. */
export function plusManader(datum: string, steg: number): string {
  const [a, m, d] = datum.split('-').map(Number)
  const sista = new Date(Date.UTC(a, m - 1 + steg + 1, 0)).getUTCDate()
  return iso(new Date(Date.UTC(a, m - 1 + steg, Math.min(d, sista), 12)))
}

/** Måndagen i datumets vecka. */
export function veckostart(datum: string): string {
  return plusDagar(datum, -((utc(datum).getUTCDay() + 6) % 7))
}

export function manadsstart(datum: string): string {
  return `${datum.slice(0, 7)}-01`
}

export function manadsslut(datum: string): string {
  const [a, m] = datum.split('-').map(Number)
  return iso(new Date(Date.UTC(a, m, 0, 12)))
}

/** Månadens rutnät: alltid 6 veckor à 7 dagar från måndagen i veckan med den första dagen. */
export function manadsrutnat(datum: string): string[][] {
  const start = veckostart(manadsstart(datum))
  return Array.from({ length: 6 }, (_, v) => Array.from({ length: 7 }, (_, d) => plusDagar(start, v * 7 + d)))
}

export function veckodagar(datum: string): string[] {
  const start = veckostart(datum)
  return Array.from({ length: 7 }, (_, d) => plusDagar(start, d))
}

/** Veckonummer enligt ISO 8601. */
export function veckonummer(datum: string): number {
  const torsdag = utc(plusDagar(veckostart(datum), 3))
  const forsta = new Date(Date.UTC(torsdag.getUTCFullYear(), 0, 1, 12))
  return 1 + Math.floor(Math.round((torsdag.getTime() - forsta.getTime()) / 86_400_000) / 7)
}

const fmt = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('sv-SE', { ...o, timeZone: 'UTC' })
const MANAD = fmt({ month: 'long', year: 'numeric' })
const DAG_MANAD = fmt({ day: 'numeric', month: 'long' })
const LANG = fmt({ weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
const KORT_VECKODAG = fmt({ weekday: 'short' })
const stor = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

/** "December 2026" */
export function manadsnamn(datum: string): string {
  return stor(MANAD.format(utc(datum)))
}

/** "9 december" */
export function dagOchManad(datum: string): string {
  return DAG_MANAD.format(utc(datum))
}

/** "Onsdag 9 december 2026" */
export function langtDatum(datum: string): string {
  return stor(LANG.format(utc(datum)))
}

/** "Ons" */
export function kortVeckodag(datum: string): string {
  return stor(KORT_VECKODAG.format(utc(datum)).replace('.', ''))
}

/** "Vecka 50 · 7–13 december 2026", med båda månaderna eller åren när veckan går över en gräns. */
export function veckotitel(datum: string): string {
  const [start, slut] = [veckostart(datum), plusDagar(veckostart(datum), 6)]
  const ar = (d: string) => d.slice(0, 4)
  let span: string
  if (ar(start) !== ar(slut)) span = `${dagOchManad(start)} ${ar(start)} – ${dagOchManad(slut)} ${ar(slut)}`
  else if (start.slice(5, 7) !== slut.slice(5, 7)) span = `${dagOchManad(start)} – ${dagOchManad(slut)} ${ar(slut)}`
  else span = `${Number(start.slice(8))}–${dagOchManad(slut)} ${ar(slut)}`
  return `Vecka ${veckonummer(datum)} · ${span}`
}

/** Perioden som vyn visar: första och sista dagen. Månaden räknas utan de grå dagarna runt om. */
export function period(vy: Kalendervy, datum: string): [string, string] {
  if (vy === 'vecka') return [veckostart(datum), plusDagar(veckostart(datum), 6)]
  if (vy === 'dag') return [datum, datum]
  return [manadsstart(datum), manadsslut(datum)]
}

/** Datumet ett steg framåt eller bakåt i vyn. */
export function steg(vy: Kalendervy, datum: string, riktning: 1 | -1): string {
  if (vy === 'vecka') return plusDagar(datum, 7 * riktning)
  if (vy === 'dag') return plusDagar(datum, riktning)
  return plusManader(datum, riktning)
}

export function periodtitel(vy: Kalendervy, datum: string): string {
  if (vy === 'vecka') return veckotitel(datum)
  if (vy === 'dag') return langtDatum(datum)
  return manadsnamn(datum)
}

export const installt = (h: Kalenderhandelse) => h.status === 'installt' || h.status === 'borttaget'

/**
 * Dokumenten med sammanträdets handlingar (#331): handlingarna, annars nämndens kallelse, som har bilagorna i samma
 * fil. Fullmäktiges kungörelse är inte handlingar. Ett inställt sammanträde har inga.
 */
export function handlingsdokument(h: Kalenderhandelse): { titel: string; url: string; storlek: number | null }[] {
  if (installt(h)) return []
  if (h.handlingar.length) return h.handlingar
  const namnd = h.organ.id !== 'KF' && h.organ.id !== 'KS'
  return namnd && h.kallelse?.typ === 'kallelse' ? [h.kallelse] : []
}

/** "13:00" */
export function klockslag(t: string): string {
  return t.slice(0, 5)
}

/** Texten för skärmläsare och i `title`: "Kommunfullmäktige 23 november kl. 13.15–ca 17.00, inställt". */
export function handelsebeskrivning(h: Kalenderhandelse): string {
  const delar = [`${h.organ.namn} ${dagOchManad(h.datum)}`]
  if (h.starttid) delar[0] += ` ${tidstext(h)}`
  if (installt(h)) delar.push(h.status === 'borttaget' ? 'borttaget ur planen' : 'inställt')
  else if (h.protokoll) delar.push('protokollet är publicerat')
  return delar.join(', ')
}

/** "kl. 13.15–ca 17.00", "kl. 13.15" eller "Tid ej angiven". */
export function tidstext(h: Kalenderhandelse): string {
  if (!h.starttid) return 'Tid ej angiven'
  const start = `kl. ${klockslag(h.starttid).replace(':', '.')}`
  if (!h.sluttid) return start
  return `${start}–${h.sluttid_ungefarlig ? 'ca ' : ''}${klockslag(h.sluttid).replace(':', '.')}`
}

const minuter = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5))

export interface Block {
  h: Kalenderhandelse
  /** Start och slut i minuter från midnatt. */
  start: number
  slut: number
  /** Sluttiden är ungefärlig eller saknas: blocket får ett streckat slut. */
  osakertSlut: boolean
  kolumn: number
  kolumner: number
}

/**
 * Tidsrutnätets block för en dag. Sammanträden som krockar läggs bredvid varandra: varje grupp av överlappande
 * block delar bredden lika, och varje block får den första lediga kolumnen. Sammanträden utan starttid är inte med.
 */
export function block(lista: Kalenderhandelse[]): Block[] {
  const b = lista
    .filter((h) => h.starttid)
    .map((h) => {
      const start = minuter(h.starttid!)
      const slut = h.sluttid && minuter(h.sluttid) > start ? minuter(h.sluttid) : start + STANDARDLANGD
      return { h, start, slut, osakertSlut: !h.sluttid || h.sluttid_ungefarlig, kolumn: 0, kolumner: 1 }
    })
    .sort((x, y) => x.start - y.start || y.slut - x.slut)
  let grupp: Block[] = []
  let gruppslut = -1
  const avsluta = () => {
    const antal = Math.max(1, ...grupp.map((x) => x.kolumn + 1))
    for (const x of grupp) x.kolumner = antal
    grupp = []
  }
  for (const x of b) {
    if (x.start >= gruppslut) avsluta()
    const upptagna = new Set(grupp.filter((y) => y.slut > x.start).map((y) => y.kolumn))
    while (upptagna.has(x.kolumn)) x.kolumn++
    grupp.push(x)
    gruppslut = Math.max(gruppslut, x.slut)
  }
  avsluta()
  return b
}
