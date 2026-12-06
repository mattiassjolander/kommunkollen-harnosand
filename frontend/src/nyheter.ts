// Nyhetslistan (#271): avkortning av kommunens beskrivning, datumblocket och månadsrubrikerna.
// Alla datum visas i svensk tid, som i övrigt (format.ts).

const TZ = 'Europe/Stockholm'
const fmt = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('sv-SE', { ...o, timeZone: TZ })
const DAG = fmt({ day: 'numeric' })
const KORT_MANAD = fmt({ month: 'short' })
const LANGT = fmt({ day: 'numeric', month: 'long', year: 'numeric' })
const MANAD = fmt({ month: 'long', year: 'numeric' })
const AR_MANAD = fmt({ year: 'numeric', month: '2-digit' })

/** Gränsen för beskrivningen på nyhetssidan. Översikten har en lägre gräns. */
export const GRANS = 280

/**
 * Beskrivningen avkortad efter högst `grans` tecken, vid ett ordslut och med "…". En text som ryms ges oförändrad.
 * Ett ord längre än gränsen kapas vid gränsen.
 */
export function avkorta(text: string, grans: number): { text: string; avkortad: boolean } {
  if (text.length <= grans) return { text, avkortad: false }
  const borjan = text.slice(0, grans + 1)
  const slut = borjan.search(/\s\S*$/)
  const kapad = text.slice(0, slut > 0 ? slut : grans).replace(/[\s,;:.–-]+$/u, '')
  return { text: `${kapad}…`, avkortad: true }
}

/** Datumblocket: "3" */
export const dag = (iso: string) => DAG.format(new Date(iso))

/** Datumblocket: "dec" */
export const kortManad = (iso: string) => KORT_MANAD.format(new Date(iso)).replace('.', '')

/** För skärmläsare och `title`: "3 december 2026" */
export const langtDatum = (iso: string) => LANGT.format(new Date(iso))

/** Månadsrubriken: "December 2026" */
export function manadsrubrik(iso: string): string {
  const s = MANAD.format(new Date(iso))
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/** Nyheterna i ordning, grupperade per månad i svensk tid. */
export function perManad<T extends { publicerad: string }>(lista: T[]): { nyckel: string; rubrik: string; nyheter: T[] }[] {
  const grupper: { nyckel: string; rubrik: string; nyheter: T[] }[] = []
  for (const n of lista) {
    const nyckel = AR_MANAD.format(new Date(n.publicerad))
    const sista = grupper.at(-1)
    if (sista?.nyckel === nyckel) sista.nyheter.push(n)
    else grupper.push({ nyckel, rubrik: manadsrubrik(n.publicerad), nyheter: [n] })
  }
  return grupper
}
