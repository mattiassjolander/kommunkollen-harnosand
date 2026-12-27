export interface Datakalla {
  id: string
  titel: string
  url: string
}

export interface Matt {
  id: string
  titel: string
  beskrivning: string
  enhet: string
  kallans_publicering: string | null
  datakalla: Datakalla
}

export interface Version {
  varde: number | null
  kallans_publicering: string | null
  /** När plattformen hämtade den här versionen. */
  hamtad: string
  version: number
}

/** Ett värde för en period: aktuell version plus tidigare versioner (kravspec 11.5 och 12.3). */
export interface Punkt extends Version {
  period: string
  senast_hamtad: string
  senast_andrad: string
  reviderad: boolean
  /** Tidigare versioner, senaste först. */
  historik: Version[]
}

/** Det som visas vid ↻: föregående värde (i visningsenheten), när det ändrades och av vilken källa. */
export interface Revision {
  tidigare: number | null
  andrad: string
  kalla: string
}

export interface Serie {
  matt: Matt
  omrade: string
  punkter: Punkt[]
}

/** Kastas när API:t svarar 401. Appen visar då inloggningssidan. */
export class EjInloggad extends Error {}

/** Kastas när uppgiften har ändrats sedan den hämtades (#330). Vyn visar beskedet och hämtar den nya versionen. */
export class Andrad extends Error {}

/** Felet i ett svar som inte gick bra, med API:ts förklaring. */
async function svarsfel(svar: Response): Promise<Error> {
  const fel = await svar.json().catch(() => null)
  const text = fel?.detail ?? `API-fel ${svar.status}`
  return fel?.kod === 'andrad' ? new Andrad(text) : new Error(text)
}

/**
 * En uppgift med publiceringsflöde (#330). Markören anger vilken version som visas, och skickas med när uppgiften
 * godkänns, återkallas, kasseras eller sparas. Har uppgiften ändrats sedan dess nekar API:t.
 */
export interface Versionerad {
  id: number
  versionsmarkor: string
}
/** Uppgiften så som den visas. Några typer har markören bara i redaktionens listor; saknas den nekar API:t. */
type Visad = Pick<Versionerad, 'id'> & Partial<Versionerad>
const sedd = (u: Visad, motivering?: string) => ({ versionsmarkor: u.versionsmarkor, motivering })

export interface Jag {
  epost: string
  namn: string
  roller: string[]
}

export interface Inloggningsmetod {
  google: boolean
  test: boolean
  anonym_lasning: boolean
  /** Alla med ett Google-konto får ett läsarkonto vid första inloggningen (#306). */
  lasarkonton: boolean
}

export async function hamtaJag(): Promise<Jag | null> {
  const svar = await fetch('/api/auth/jag')
  if (svar.status === 401) return null
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

export async function hamtaInloggningsmetod(): Promise<Inloggningsmetod> {
  const svar = await fetch('/api/auth/metod')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

export async function testinloggning(roll: string): Promise<void> {
  const svar = await fetch(`/api/auth/test/${roll}`, { method: 'POST' })
  if (!svar.ok) throw new Error(`Testinloggning misslyckades (${svar.status})`)
}

/** `notisadress` är enhetens adress när den har notiser (#376). Servern raderar den. */
export async function loggaUt(notisadress: string | null = null): Promise<void> {
  await fetch('/api/auth/logga-ut', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ notisadress }),
  })
}

export async function hamtaSerie(mattId: string): Promise<Serie | null> {
  const svar = await fetch(`/api/matt/${encodeURIComponent(mattId)}/serie`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 404) return null
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Uppdateringsstatus (kravspec avsnitt 12)

export type Kallstatus = 'lyckad' | 'inga_nya' | 'delvis_fel' | 'misslyckad'
export type Korningsstatus = 'pagar' | 'avbruten' | 'lyckad' | 'delvis_fel' | 'misslyckad'

export interface Korning {
  id: number
  utlosare: 'manuell' | 'schema'
  startad: string
  avslutad: string | null
  status: Korningsstatus
}

export interface GlobalStatus {
  senaste_korning: Korning | null
  senaste_lyckade_korning: Korning | null
  kallor_kontrollerade: number
  kallor_utan_fel: number
  fullstandigt_uppdaterad: boolean
  /** null om schemat är avstängt. */
  nasta_korning: string | null
  /** Vektorsökningen (#69): hur många sökenheter som har vektorer och hur många som väntar. */
  sokvektorer?: {
    aktiv: boolean
    modell: string | null
    enheter: number
    med_vektorer: number
    vantar: number
  }
}

export interface Kallstatusrad {
  id: string
  titel: string
  url: string
  senaste_kontroll: string | null
  senaste_lyckade_hamtning: string | null
  senaste_publicering: string | null
  status: Kallstatus | null
  fel: string | null
}

export interface Kallkorning {
  datakalla_id: string
  titel: string
  status: Kallstatus
  antal_nya: number
  antal_andrade: number
  antal_oforandrade: number
  antal_ersatta: number // kallelser som bytt adress hos kommunen (#303)
  fel: string | null
  senaste_publicering: string | null
  startad: string
  avslutad: string | null
}

export interface Korningslogg extends Korning {
  kallor: Kallkorning[]
}

async function hamta<T>(url: string): Promise<T> {
  const svar = await fetch(url)
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Nytt sedan senast (#239): det som är nytt sedan föregående inloggning eller "Rensa alla", per typ.
export type Nyttyp =
  | 'bevakade'
  | 'protokoll'
  | 'kallelser'
  | 'beslut'
  | 'voteringar'
  | 'nyheter'
  | 'publicerat'
  | 'forslag'
  | 'lagvarningar'
export interface Nyttpost {
  text: string
  tid: string
  organ: { id: string; namn: string } | null
  datum: string | null
  /** Sida på plattformen. */
  till: string | null
  /** Kommunens sida, när posten inte har en egen sida här (kallelser och nyheter). */
  url: string | null
}
export interface Nyttgrupp {
  typ: Nyttyp
  antal: number
  poster: Nyttpost[]
}
export interface Nytt {
  sedan: string | null
  grupper: Nyttgrupp[]
  /** Grupperna som kontot har stängt av (#308). De räknas inte i notisikonen och visas bara i vyn /nytt. */
  dolda: Nyttgrupp[]
  /** Organen som visas (#307): de som kontot följer, eller null för alla. */
  organ: string[] | null
}
/** `poster` begränsar posterna per grupp (notispanelen ber om 3). Utan den kommer alla. `alla` = Visa allt (#307). */
export function hamtaNytt(poster?: number, alla = false): Promise<Nytt> {
  const q = new URLSearchParams()
  if (poster) q.set('poster', String(poster))
  if (alla) q.set('alla', 'true')
  const fraga = q.toString()
  return hamta<Nytt>(`/api/nytt${fraga ? `?${fraga}` : ''}`)
}
export async function rensaNytt(): Promise<void> {
  const svar = await fetch('/api/nytt/rensning', { method: 'POST' })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
}

export const hamtaStatus = () => hamta<GlobalStatus>('/api/status')
export const hamtaDatakallor = () => hamta<Kallstatusrad[]>('/api/datakallor')
export const hamtaKorningslogg = () => hamta<Korningslogg[]>('/api/insamlingar')

// Inloggningsloggen (#227): bara för utgivare. Ingen e-postadress, bara en pseudonym kod per konto.
export type Inloggningsmetodnamn = 'google' | 'test'

export interface Inloggningspost {
  tid: string
  kod: string
  namn: string
  roller: string[]
  metod: Inloggningsmetodnamn
}

export interface Inloggningskonto extends Omit<Inloggningspost, 'tid'> {
  senaste: string
  antal: number
  /** Senast aktiv (#270): när kontot senast anropade API:t, högst en gång per 5 minuter. */
  senast_aktiv: string | null
}

export interface NekadeForsok {
  dag: string
  ej_behorig: number
  misslyckad: number
}

export interface Inloggningslogg {
  sparas_manader: number
  konton: Inloggningskonto[]
  inloggningar: Inloggningspost[]
  nekade: NekadeForsok[]
}

/** 403 för den som inte är utgivare. */
export class EjBehorig extends Error {}

export async function hamtaInloggningslogg(): Promise<Inloggningslogg> {
  const svar = await fetch('/api/inloggningar')
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new EjBehorig()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Redaktionen (#270): kontona, med roller och jävsuppgifter. Utgivaren hanterar dem, och ändringar gäller direkt.
export type Kontoroll = 'lasare' | 'redaktor' | 'utgivare'

export interface Jav {
  partimedlemskap: string | null
  politiska_uppdrag: string | null
  anstallning_i_kommunen: string | null
}

/** En person i jävsdeklarationen på Om-sidan. Ett fält som inte är ifyllt är null. Ingen e-postadress. */
export interface Redaktionsmedlem extends Jav {
  namn: string | null
  roller: Kontoroll[]
  ansvarig_utgivare: boolean
}

export interface Konto extends Redaktionsmedlem {
  id: number
  epost: string
  kod: string
  senaste_inloggning: string | null
  senast_aktiv: string | null
}

export interface Kontohandelse {
  tid: string
  handelse: 'tillagd' | 'andrad' | 'borttagen'
  namn: string | null
  utford_av: string
  andringar: string[]
}

export interface Kontolista {
  konton: Konto[]
  historik: Kontohandelse[]
  partier: string[]
  /** Läsarkonton (#306): bara antalet. Med LASARKONTON=true är de dolda i `konton`. */
  antal_lasarkonton: number
  lasarkonton_dolda: boolean
}

export interface Kontouppgifter {
  epost: string
  namn: string
  roller: Kontoroll[]
  partimedlemskap: string
  politiska_uppdrag: string
  anstallning_i_kommunen: string
  ansvarig_utgivare: boolean
}

export const hamtaRedaktionen = () => hamta<Redaktionsmedlem[]>('/api/redaktionen')

export async function hamtaKonton(): Promise<Kontolista> {
  const svar = await fetch('/api/redaktion/konton')
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new EjBehorig()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

async function skickaKonto(url: string, metod: string, data?: Kontouppgifter): Promise<void> {
  const svar = await fetch(url, {
    method: metod,
    headers: data ? { 'Content-Type': 'application/json' } : undefined,
    body: data ? JSON.stringify(data) : undefined,
  })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
}

export const laggTillKonto = (data: Kontouppgifter) => skickaKonto('/api/redaktion/konton', 'POST', data)
export const andraKonto = (id: number, data: Kontouppgifter) => skickaKonto(`/api/redaktion/konton/${id}`, 'PUT', data)
export const taBortKonto = (id: number) => skickaKonto(`/api/redaktion/konton/${id}`, 'DELETE')

/** Mitt konto (#306): det som sparas om den inloggades konto. Datumen saknas för testanvändarna. */
export interface MittKonto {
  epost: string
  namn: string | null
  roller: string[]
  skapad: string | null
  senast_inloggad: string | null
  lasarkonto: boolean
}

export async function hamtaMittKonto(): Promise<MittKonto> {
  const svar = await fetch('/api/konto')
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

/** Tar bort läsarkontot och allt som hör till det. Sessionen avslutas. */
export async function taBortMittKonto(): Promise<void> {
  const svar = await fetch('/api/konto', { method: 'DELETE' })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
}

// Läsarens val (#307, #308): följda organ, bevakade ärenden och notisinställningar. Valen skickas i anropens
// innehåll, inte i adressen.
export interface Bevakning {
  /** Null när diarienumret inte längre finns i något ärende. */
  arende: { id: number; rubrik: string | null; senast: string | null } | null
  diarienummer: string[]
  nycklar: { serie: string; diarienummer: string }[]
}
/** Ett val i notisinställningarna (#308). Protokoll gäller både protokollen och besluten i Nytt. */
export type Notisval =
  | 'protokoll'
  | 'voteringar'
  | 'kallelser'
  | 'bevakade'
  | 'nyheter'
  | 'publicerat'
  | 'forslag'
  | 'lagvarningar'
export interface Lasarval {
  organ: string[]
  bevakningar: Bevakning[]
  /** De avstängda notisvalen. Tom = allt är påslaget. */
  avstangda: Notisval[]
}

async function skickaVal<T>(url: string, metod: string, data: unknown): Promise<T> {
  const svar = await fetch(url, {
    method: metod,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

export const hamtaLasarval = () => hamta<Lasarval>('/api/konto/val')
export const sparaFoljdaOrgan = (organ: string[]) =>
  skickaVal<{ organ: string[] }>('/api/konto/organ', 'PUT', { organ })
export const sparaNotisinstallningar = (avstangda: Notisval[]) =>
  skickaVal<{ avstangda: Notisval[] }>('/api/konto/notiser', 'PUT', { avstangda })

/** Sorterna av notiser till enheten (#377). Rättelsen hör till påminnelsen. */
export type Enhetsnotis = 'paminnelse' | 'kallelser' | 'bevakade'

// Notiser till enheten (#376). Enhetens adress står i anropens innehåll, aldrig i adressen.
export interface Enheter {
  /** Nyckeln som webbläsaren behöver. Null när notiser är avstängda på servern. */
  publik_nyckel: string | null
  /** Antalet enheter på kontot som har notiser. */
  antal: number
  /** Den här enheten är en av dem. */
  denna: boolean
  /** Sorterna som kontot har påslagna. De gäller alla kontots enheter. */
  val: Enhetsnotis[]
}
export const hamtaEnheter = (adress: string | null) => skickaVal<Enheter>('/api/konto/enheter/status', 'POST', { adress })
export const laggTillEnhet = (enhet: { adress: string; p256dh: string; auth: string; ersatter: string | null }) =>
  skickaVal<Enheter>('/api/konto/enheter', 'POST', enhet)
export const sparaEnhetsnotiser = (paslagna: Enhetsnotis[]) =>
  skickaVal<{ val: Enhetsnotis[] }>('/api/konto/enheter/val', 'PUT', { paslagna })
export const taBortEnheter = (val: { adress: string | null } | { alla: true }) =>
  skickaVal<Enheter>('/api/konto/enheter/borttagning', 'POST', val)

export const bevakaArende = (arende_id: number) => skickaVal<unknown>('/api/konto/bevakningar', 'POST', { arende_id })
export const slutaBevakaArende = (arende_id: number) =>
  skickaVal<unknown>('/api/konto/bevakningar/borttagning', 'POST', { arende_id })
export const slutaBevaka = (nycklar: Bevakning['nycklar']) =>
  skickaVal<unknown>('/api/konto/bevakningar/borttagning', 'POST', { nycklar })

/** Användarmanualen för redaktionen (#241): HTML och innehållsförteckning. 403 för läsare. */
export interface Hjalp {
  html: string
  innehall: { id: string; rubrik: string }[]
}

export async function hamtaHjalp(): Promise<Hjalp> {
  const svar = await fetch('/api/redaktion/hjalp')
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new EjBehorig()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

/** Kör om insamlingen för en enskild datakälla (redaktör). Returnerar körningens status. */
export async function korOmKalla(kalla: string): Promise<{ status: Korningsstatus }> {
  const svar = await fetch(`/api/insamlingar?kalla=${encodeURIComponent(kalla)}`, { method: 'POST' })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 409) throw new Error('En insamling pågår redan. Försök igen när den är klar.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Ekonomiska nyckeltal (kravspec 3.1 och 3.3)

export interface Nyckeltal {
  id: string
  prisniva: string | null
  /** null om ingen insamling har hämtat måttet än. */
  serie: Serie | null
  /** Genomsnittet för riket (Kolada, kommun-id 0000). null för SCB-mått och beräknade mått (#82). */
  riket: Serie | null
}

/** Ett kort per företeelse. Visas samma sak per invånare från en annan källa har kortet växeln
 * Totalt (mnkr) / Per invånare. Kortets id är id för varianten Totalt. */
export interface Nyckeltalskort extends Nyckeltal {
  per_invanare: Nyckeltal | null
  /** "Hänger ihop med": andra kort (id) eller skatteunderlagsprognosen, med en mening om sambandet. */
  samband: { till: string; text: string }[]
}

/** Länkmålet för skatteunderlagsprognosen i ett samband. */
export const SKATTEUNDERLAGSPROGNOS = 'skatteunderlagsprognos'

// Brodiagrammet för årets resultat (#81)

export interface Brosteg {
  id: string
  titel: string
  /** tkr */
  varde: number
  matt: string[]
  markering: string | null
}

export interface Resultatbro {
  enhet: 'tkr'
  ar: Record<
    string,
    {
      steg: Brosteg[]
      resultat: number
      kontroll: { summa_av_delar: number; avvikelse: number; restpost: boolean }
    }
  >
  standardar: string | null
  matt: Record<string, { titel: string; datakalla: Datakalla; kallans_publicering: string | null }>
  resultat_matt: string
}

export const hamtaResultatbro = () => hamta<Resultatbro>('/api/ekonomi/resultatbro')

export interface Nyckeltalsgrupp {
  id: string
  /** En fråga en invånare kan ställa, t.ex. "Går kommunen med överskott?". */
  titel: string
  ingress: string
  nyckeltal: Nyckeltalskort[]
}

/** Ett av de nyckeltal som sammanfattar ekonomin i översikten (GLOSSARY: Huvudtal). */
export interface Huvudtal {
  id: string
  /** Kortet huvudtalet länkar till. */
  kort: string
  /** Kortare än källans titel. */
  titel: string
  forklaring: string
}

export const hamtaEkonomi = () =>
  hamta<{ omrade: string; grupper: Nyckeltalsgrupp[]; huvudtal: Huvudtal[] }>('/api/ekonomi')

/** Kortets och huvudtalets variant (`nyckeltal.id` eller `per_invanare.id`), oavsett vilken som visas. */
export function varianter(kort: Nyckeltalskort): Nyckeltal[] {
  return kort.per_invanare ? [kort, kort.per_invanare] : [kort]
}

/** Elementets id för ett kort, så att länkar som /ekonomi#kort-kolada-N03102 hoppar dit. */
export const kortankare = (id: string) => `kort-${id.replace(/[^\w]+/g, '-')}`

// Undersökningar (#67): medborgarundersökningen, Insikt och anmälda brott från Kolada

/** Källan har ändrat hur nyckeltalet räknas. Serierna visas separat och slås aldrig ihop. */
export interface Metodbyte {
  ar: number
  text: string
  /** Den gamla definitionen först. */
  serier: { id: string; namn: string }[]
}

export interface Undersokningsgrupp {
  titel: string
  nyckeltal: Nyckeltal[]
  metodbyte: Metodbyte | null
}

export interface Undersokningsavsnitt {
  id: string
  titel: string
  /** Vem som tar fram uppgifterna och att de hämtas från Kolada, t.ex. "SCB/Kolada". */
  kalla: string
  ingress: string
  /** Fast text om vad uppgifterna mäter. */
  om_matningen: string | null
  grupper: Undersokningsgrupp[]
}

export interface Undersokningar {
  omrade: string
  avsnitt: Undersokningsavsnitt[]
  /** Alla frågor i medborgarundersökningen, för analysverktyget. */
  medborgarundersokningen: { id: string; titel: string }[]
}

export const hamtaUndersokningar = () => hamta<Undersokningar>('/api/undersokningar')
export const hamtaUndersokningsnyckeltal = (id: string) =>
  hamta<Nyckeltal>(`/api/undersokningar/nyckeltal/${encodeURIComponent(id)}`)

// Ekonomiska flöden – Sankey (kravspec 4)

export interface Kallhanvisning {
  titel: string
  url: string
}

export interface Flodesnod {
  id: string
  titel: string
  sida: 'in' | 'ut' | 'mitt'
  /** tkr */
  belopp: number
  forklaring: string
  kallor: Kallhanvisning[]
}

export interface Flode {
  fran: string
  till: string
  /** tkr */
  belopp: number
  andel: number
  kr_per_invanare: number | null
  kallor: Kallhanvisning[]
  /** Finns när ett jämförelseår är valt och båda åren har fullständigt underlag. */
  jamforelse?: Jamforelse
}

export interface Jamforelse {
  /** Beloppet jämförelseåret (tkr), null om flödet inte fanns då. */
  belopp: number | null
  titel: string | null
  /** tkr */
  forandring: number | null
  /** Andel, t.ex. 0.05 för 5 %. null när jämförelsebeloppet är noll eller saknas. */
  procent: number | null
}

export interface Verksamhet {
  kod: string
  id: string
  titel: string
}

export interface Flodesmodell {
  ar: string | null
  tillgangliga_ar: { ar: string; fullstandig: boolean }[]
  fullstandig: boolean
  saknas: string[]
  flodestyp: 'brutto' | 'netto'
  indelning: string
  prisniva: string
  noder: Flodesnod[]
  floden: Flode[]
  totalt: number | null
  invanare: number | null
  /** null på kommunnivån, annars det verksamhetsområde som fördjupas. */
  verksamhet: Verksamhet | null
  jamforelse_ar?: string
  jamforelse_fullstandig?: boolean
  jamforelse_totalt?: number | null
}

export interface Flodesval {
  ar?: string
  jamfor?: string
  verksamhet?: string
}

/** En rad i SKR:s prognosunderlag, i tkr per år. */
export interface Prognosrad {
  id: string
  etikett: string
  tkr: Record<string, number>
}
/** SKR:s skatteunderlagsprognos för kommunen, publicerad med ett cirkulär (#61). */
export interface Skatteunderlagsprognos {
  cirkular: string
  version: number
  publicerad: string
  /** Filen på SKR:s sida, källhänvisningen. */
  url: string
  filnamn: string
  /** Skattesatsen prognosen räknar med, i procent. */
  skattesats: number
  ar: number[]
  rader: Prognosrad[]
  /** Antal invånare i kommunen enligt riksprognosen. */
  invanare: Record<string, number>
  hamtad: string
}
export interface Skatteunderlagsprognoser {
  kommun: string
  senaste: Skatteunderlagsprognos | null
  /** Sorterade efter publiceringsdatum. */
  prognoser: Skatteunderlagsprognos[]
}
export const hamtaSkatteunderlagsprognoser = () => hamta<Skatteunderlagsprognoser>('/api/skatteunderlagsprognoser')

export function hamtaFloden(val: Flodesval = {}) {
  const q = new URLSearchParams(Object.entries(val).filter(([, v]) => v) as [string, string][])
  return hamta<Flodesmodell>(`/api/floden${q.toString() ? `?${q}` : ''}`)
}

// Politik och beslut: sammanträden och behandlingar ur protokollen (automatiskt tolkade uppgifter)

export interface Organ {
  id: string
  namn: string
}

export interface Protokollkalla {
  dokument_id: number
  /** Originalet på kommunens webbplats. */
  url: string
  /** Plattformens egen kopia, null när den inte lämnas ut. */
  kopia: string | null
  filnamn: string
  /** Ett 'paragrafprotokoll' är huvudkälla tills hela protokollet publiceras (#229). */
  typ: 'protokoll' | 'paragrafprotokoll'
  version: number
  sha256: string
  storlek: number
  hamtad: string
  tolkad: string
  datakalla: { id: string; titel: string }
}

/**
 * Ett av sammanträdets dokument (#229): protokollet, ett paragrafprotokoll eller en del av protokollet.
 * `text` är länktexten: "Protokoll", "Paragrafprotokoll § 155" eller "Protokoll, sida 1 av 58".
 */
export interface Sammantradesdokument extends Protokollkalla {
  text: string
  roll: 'protokoll' | 'paragrafprotokoll' | 'del'
  /** Sammanträdets huvudkälla, som uppgifterna tolkas ur. */
  huvudkalla: boolean
}

/** En avvikelse vid tolkningen (#121). Kallelsens avvikelser länkar till kallelsen. */
export interface Avvikelse {
  text: string
  /** Till sidan i kallelsen (#page=N), när sidan är känd. */
  lank: { titel: string; url: string; sida: number | null } | null
}

export interface Sammantradesrad {
  id: number
  organ: Organ
  datum: string | null
  starttid: string | null
  sluttid: string | null
  plats: string | null
  tolkning: 'tolkad' | 'ej_tolkad'
  avvikelser: Avvikelse[]
  /** Protokollet är en PDF med bara bilder och har lästs med OCR (#52). */
  ocr: boolean
  antal_behandlingar: number
  /** Första och sista paragrafen. */
  paragrafer: [number, number] | null
  /** Publicerade rättelser av fel i själva protokollet (#74). Fler än 0: "Innehåller felaktigheter". */
  felaktigheter: number
  /** Datumet då redaktionen granskade protokollet (#176), eller null. Vem som granskade visas inte. */
  granskad: string | null
  protokoll: Protokollkalla
  /** Protokollsammanställningen i kort form (#195). null när protokollet inte kunde tolkas. */
  sammanstallning?: Sammanstallningsrad | null
  /**
   * Antal publicerade tidningsartiklar om sammanträdet och dess paragrafer, en per adress (#273). Finns i listan
   * och på sammanträdet. Det är inte en märkning.
   */
  tidningsartiklar?: number
}

/** Raden i sammanträdeslistan (#195): talen, chipsen för Votering, Reservation och Oenighet, och märkningarna. */
export interface Sammanstallningsrad {
  paragrafer: number
  arenden: number
  beslut: number
  forslag_vidare: number
  /** Antal voteringar, reservationer och paragrafer med oenighet, bara de som förekommer. */
  chips: { id: 'votering' | 'reservation' | 'oenighet'; antal: number }[]
  enigt: boolean
  /** Antal paragrafer per märkning, för märkningsfiltret. */
  markningar: Partial<Record<Markningsid, number>>
}

/** Nycklarna i en sammanställnings `filter`: paragraferna bakom varje tal. */
export type Sammanstallningsfilter =
  | 'arenden'
  | 'beslut'
  | 'forslag_vidare'
  | 'information'
  | 'oenighet'
  | 'votering'
  | 'reservation'
  | 'aterremitterad'
  | 'bordlagd'
  | 'jav'
  | 'motioner'
  | 'medborgarforslag'
  | 'interpellationer'
  /** Urvalet i "I korthet" (#293): oenighet, återremiss eller bordläggning. */
  | 'i_korthet'

/** En rad i "I korthet" (#293): paragrafen och märkningarnas detaljer, räknade i backend. */
export interface IKorthetRad {
  paragraf: number
  rubrik: string | null
  oenighet: boolean
  /** "Votering 8–5" och förslaget som vann, när ordförandens konstaterande anger det. */
  voteringar: { text: string; vann: string | null }[]
  /** Partierna alfabetiskt efter förkortning, '-' är partilös. Utan partier står märkningens text. */
  reservation: { text: string; partier: string[] } | null
  /** Partierna bakom yrkandena, när yrkandena går isär. */
  yrkanden_fran: string[]
  aterremitterad: boolean
  bordlagd: boolean
}

/** Protokollsammanställningen på sammanträdessidan (#195), räknad med publicerade rättelser. */
export interface Sammanstallning {
  paragrafer: number
  arenden: number
  beslut: number
  forslag_vidare: number
  oenighet: { paragrafer: number; voteringar: number; reservationer: number; partier: string[]; enigt: boolean }
  beslutsgang: {
    aterremitterade: number
    bordlagda: number
    jav: number
    motioner: number
    medborgarforslag: number
    interpellationer: number
  }
  sammantradet: {
    /** Bara när både start- och sluttid finns. */
    langd_minuter: number | null
    beslutande: number
    tjanstgorande_ersattare: number
    informationsarenden: number
  }
  skickas_vidare: { paragraf: number; rubrik: string | null; till: string }[]
  kallelsen: { ej_behandlade: { rubrik: string | null; text: string; lank: Avvikelse['lank'] }[] }
  /** Högst 8 rader i protokollets ordning. `antal` är hela urvalet, som filtret `i_korthet` visar. */
  i_korthet: { antal: number; rader: IKorthetRad[] }
  filter: Partial<Record<Sammanstallningsfilter, number[]>>
}

export interface Person {
  /** Personen i ledamotsregistret. Saknas för övriga närvarande. */
  ledamot_id: number | null
  namn: string
  /** Som protokollet anger det. '-' är partilös, null betyder att protokollet inte anger parti. */
  parti: string | null
  roll: string | null
  kategori: 'beslutande' | 'ej_tjanstgorande' | 'franvarande' | 'ovrig'
  tjanstgor_for: { namn: string; parti: string | null } | null
  /** Paragrafer personen var beslutande vid, om inte alla. För den som inte var beslutande: paragraferna vid de
   * sittningar personen var närvarande, när protokollet har flera sittningar (#85). */
  paragrafer: number[] | null
  jav: number[]
  /** "Tom plats för Namn" (#165): stolen var tom, och personen räknas som frånvarande. */
  tom_plats?: boolean
  /** Satt när närvarolistan inte anger parti och partiet härletts ur samma eller ett annat protokoll. */
  parti_harlett?: PartiHarlett | null
  /** Publicerade rättelser av partiet. */
  rattelser?: Rattelser
  /** Satt när en fastställd partitillhörighet (#100) ändrade partiet som protokollet anger. */
  partitillhorighet?: Periodmarkering | null
}

/** Pålägget när en fastställd partitillhörighet gäller vid sammanträdet och ändrar partiet (#100, ADR-0006). */
export interface Periodmarkering {
  id: number
  /** Partiet som protokollet anger, null om det inte anger något. */
  protokollet: string | null
  fran: string
  /** null = tills vidare. */
  till: string | null
  motivering: string
  publicerad: string | null
}

export interface PartiHarlett {
  grund: 'samma_protokoll' | 'annat_protokoll'
  /** Sammanträdet partiet hämtades från, när det är ett annat protokoll. */
  sammantrade: { id: number; datum: string | null; organ: Organ } | null
}

/** Kallelsen som diarienumret kommer från, när protokollet saknar det (#109). */
export interface Diarienummerkallelse {
  titel: string
  typ: 'kallelse' | 'kungorelse' | 'handlingar'
  /** Till sidan i kallelsen (#page=N). */
  url: string
  sida: number | null
}

// Märkningar (#162): regelbaserade uppgifter om en behandling eller ett ärende, utlästa ur protokollet.

export type Markningsid =
  | 'votering'
  | 'reservation'
  | 'oenighet'
  | 'aterremitterad'
  | 'bordlagd'
  | 'jav'
  | 'motion'
  | 'medborgarforslag'
  | 'interpellation'
  | 'lang_beredning'
  | 'aterkommande'

export interface Markning {
  id: Markningsid
  /** Det som står på chipet, t.ex. "Votering 26–24" eller "Reservation C, M". */
  text: string
  /** Reservationens partier, alfabetiskt efter förkortning. */
  partier?: string[]
  /** På ett ärende: antalet behandlingar med märkningen. */
  antal?: number
}

/** Märkningarna i visningsordning. Lång beredning och Återkommande finns bara på ärenden. */
export const MARKNINGAR: { id: Markningsid; namn: string; arende?: true }[] = [
  { id: 'votering', namn: 'Votering' },
  { id: 'reservation', namn: 'Reservation' },
  { id: 'oenighet', namn: 'Oenighet' },
  { id: 'aterremitterad', namn: 'Återremitterad' },
  { id: 'bordlagd', namn: 'Bordlagd' },
  { id: 'jav', namn: 'Jäv' },
  { id: 'motion', namn: 'Motion' },
  { id: 'medborgarforslag', namn: 'Medborgarförslag' },
  { id: 'interpellation', namn: 'Interpellation eller fråga' },
  { id: 'lang_beredning', namn: 'Lång beredning', arende: true },
  { id: 'aterkommande', namn: 'Återkommande', arende: true },
]

/**
 * En tabell i ett beslut eller förslag till beslut som inte kunde läsas ut säkert (#321). Texten har då tabellens
 * rader som löptext, och sidan visas med en länk till dokumentet. `url` är null när dokumentet inte finns kvar.
 */
export interface OlastTabell {
  /** Sidan i PDF:en, från 1. */
  sida: number
  url: string | null
}

/**
 * Beslutet delat i inledningen och att-satserna när API:t läser det, också ett rättat beslut (#296). En tabell (#321)
 * står på egna rader i texten, en rad per tabellrad med cellerna åtskilda av tabbtecken.
 */
export interface Beslutsdelar {
  /** Texten före första att-satsen, eller hela beslutet utan att-satser. null när den saknas. */
  inledning: string | null
  att_satser: string[]
}

/**
 * En paragraf i protokollets ärendelista som inte kunde läsas (#358). Rubriken visas inte, eftersom den kan peka ut
 * en fastighet.
 */
export interface OlastParagraf {
  paragraf: number
  /** Sidan i PDF:en, från 1. null när PDF:en saknar sidan. */
  sida: number | null
  /** Sidnumret enligt ärendelistan, när PDF:en saknar sidan. */
  saknad_sida: number | null
  /** Protokollet hos kommunen, på sidan när den finns. */
  url: string
}

export interface Behandlingsrad extends Beslutsdelar {
  paragraf: number
  /** Paragrafen, eller en del av den, är läst med OCR ur en bild (#52, #358). */
  ocr?: boolean
  rubrik: string
  /** Satt när rubriken inte hittades i paragrafen och är hämtad ur protokollets ärendelista. */
  rubrik_ur_arendelistan?: boolean
  /** Satt när protokollet anger att ärendet omfattas av sekretess och därför saknar beslut (#355). */
  sekretess?: boolean
  /** Satt när paragrafens text inte visas här. Den finns i kommunens protokoll (#355). */
  text_utelamnad?: boolean
  diarienummer: string[]
  /** Satt när diarienumret står i kallelsen men inte i protokollet. */
  diarienummer_kallelse?: Diarienummerkallelse | null
  /** Underlaget ur kallelsen på punktens sida, när paragrafen paras ihop med en punkt (#314). */
  underlag?: Kallelseunderlag | null
  beslut: string | null
  /** Tabellerna i beslutet som inte kunde läsas ut (#321). Inga när redaktionen har rättat beslutet. */
  olasta_tabeller?: OlastTabell[]
  /** Paragrafens text när den saknar underrubriker och beslut, t.ex. "Inga frågor har inkommit …" (#124). */
  paragraftext?: string
  /** Behandlingstyp, automatiskt klassad ur rubrik och beslut (eller rättad). null = kunde inte klassas. */
  typ?: Behandlingstyp | null
  /** Saknas när behandlingen saknar voteringar respektive reservationer. */
  antal_voteringar?: number
  antal_reservationer?: number
  /** Publicerade rättelser av rubrik, beslut, diarienummer och typ. */
  rattelser?: Rattelser
  /** Votering, reservation, oenighet m.fl. (#162), med publicerade rättelser pålagda. */
  markningar: Markning[]
  /** Satt när behandlingen bara finns i ett paragrafprotokoll, inte i protokollet (#229). */
  dokument?: { dokument_id: number; text: string }
  /** Antal publicerade tidningsartiklar om paragrafen, en per adress (#273). Finns på sammanträdets behandlingar. */
  tidningsartiklar?: number
}

export type Behandlingstyp =
  | 'beslut'
  | 'forslag'
  | 'motion'
  | 'medborgarforslag'
  | 'interpellation'
  | 'information'
  | 'formalia'

/** Behandlingstyperna i visningsordning. Ordningen avgör också färgen i diagram (design.md). */
export const BEHANDLINGSTYPER: { id: Behandlingstyp; namn: string }[] = [
  { id: 'beslut', namn: 'Beslut' },
  { id: 'forslag', namn: 'Förslag till annat organ' },
  { id: 'motion', namn: 'Motion' },
  { id: 'medborgarforslag', namn: 'Medborgarförslag' },
  { id: 'interpellation', namn: 'Interpellation eller fråga' },
  { id: 'information', namn: 'Informationsärende' },
  { id: 'formalia', namn: 'Formalia' },
]

export interface Kortsammantrade {
  id: number
  datum: string | null
  organ: Organ
}

export interface Behandlingsstatistik {
  fran: number
  till: number
  organ: Organ | null
  typer: { id: Behandlingstyp | 'okand'; namn: string }[]
  rader: {
    ar: number
    organ: Organ
    sammantraden: number
    behandlingar: number
    antal: Record<Behandlingstyp | 'okand', number>
  }[]
  summa: { sammantraden: number; behandlingar: number; antal: Record<Behandlingstyp | 'okand', number> }
  underlag: {
    ej_tolkade: Kortsammantrade[]
    paragrafprotokoll: Kortsammantrade[]
    utan_datum: number
    /** Paragrafer i protokollens ärendelistor som inte kunde läsas och därför inte räknas (#358). */
    olasta_paragrafer: number
  }
  /** Organen som inte räknas in i alla organ, tom när ett organ är valt (#355). */
  utanfor: Organ[]
  tillgangliga_ar: number[]
}

/** En behandling bakom en siffra i statistiken. */
export interface Statistikbehandling {
  sammantrade: Kortsammantrade
  paragraf: number
  rubrik: string
  diarienummer: string[]
}

export type Motionsutfall = 'bifall' | 'avslag' | 'besvarad' | 'delvis' | 'annat'

export interface Forloppsbehandling {
  sammantrade: Kortsammantrade
  paragraf: number
  rubrik: string
  beslut: string | null
  osaker: boolean
}

export interface Forlopp {
  arende_id: number
  rubrik: string
  vackt: {
    datum: string
    sammantrade_id: number
    paragraf: number
    organ: Organ
    grund: 'beslut' | 'samlingspunkt'
    osaker: boolean
  } | null
  forsta_behandling: Forloppsbehandling
  besvarad: (Forloppsbehandling & { beslut: string | null }) | null
  utfall: Motionsutfall | null
  ledtid_dagar: number | null
  aterremisser: number
  bordlaggningar: number
  behandlingar: Forloppsbehandling[]
}

export interface Motionsstatistik {
  fran: number
  till: number
  organ: Organ | null
  idag: string
  utfall: { id: Motionsutfall; namn: string }[]
  motioner: {
    per_ar: { ar: number; vackta: number; besvarade: number; utfall: Record<Motionsutfall, number> }[]
    per_parti: { parti: string; vackta: number; besvarade: number; utfall: Record<Motionsutfall, number> }[]
    lista: (Forlopp & {
      motionarer: Motionar[]
      /** Behandlingen som en rättelse av motionärerna hör till (#78). */
      rattelsemal: { sammantrade_id: number; paragraf: number }
      rattelser?: { motionarer?: Rattelsemarkering }
    })[]
    utan_vackt: number
  }
  medborgarforslag: { lista: Forlopp[] }
}

export interface Aterkommande {
  fran: number
  till: number
  organ: Organ | null
  arenden: {
    id: number
    rubrik: string
    antal_behandlingar: number
    aterremisser: number
    bordlaggningar: number
    foreslagna_kopplingar: number
    forsta: string
    senaste: string
    behandlingar: {
      sammantrade: Kortsammantrade
      paragraf: number
      rubrik: string
      handelse: 'aterremiss' | 'bordlaggning' | null
    }[]
  }[]
  summa: { arenden: number; aterremisser: number; bordlaggningar: number }
}

export type Avvikelsekategori = 'motsagelse' | 'felskrivet' | 'ofullstandigt' | 'paragrafer' | 'kallelsen' | 'tolkning'

/** En publicerad rättelse i listan över felaktigheter (#74). */
export interface Avvikelserattelse {
  id: number
  objekt: NyRattelse['objekt']
  paragraf: number | null
  votering: number | null
  namn: string | null
  rubrik: string | null
  falt: NyRattelse['falt']
  ursprungligt: unknown
  nytt: unknown
  motivering: string
  felet_i: FeletI | null
  publicerad: string
}

export interface Avvikelser {
  fran: number
  till: number
  organ: Organ | null
  kategorier: { id: Avvikelsekategori; namn: string; i_protokollet: boolean; antal: number }[]
  sammantraden: {
    sammantrade: Kortsammantrade & { tolkning: string }
    url: string
    avvikelser: (Avvikelse & { kategori: Avvikelsekategori })[]
    i_protokollet: boolean
    /** Publicerade rättelser av fel i protokollet. */
    felaktigheter: number
    rattelser: Avvikelserattelse[]
  }[]
  felet_i: { id: FeletI | null; antal: number }[]
  granskade: number
}

export interface Namngiven {
  namn: string
  parti: string | null
  ledamot_id: number | null
  partitillhorighet?: Periodmarkering | null
}

export type Rostval = 'ja' | 'nej' | 'avstar' | 'franvarande'

export interface Rostantal {
  ja: number | null
  nej: number | null
  avstar: number | null
  franvarande: number | null
}

export interface Votering {
  nummer: number
  ja_forslag: string | null
  nej_forslag: string | null
  /** Siffrorna som protokollets text anger. */
  angivet: Rostantal
  /** Räknat ur voteringslistan. */
  lista: { ja: number; nej: number; avstar: number; franvarande: number }
  resultat: string | null
  /** Vilket förslag som vann enligt protokollets text. Null när det inte går att avgöra. */
  vinnare: 'ja' | 'nej' | null
  roster: {
    /** Null för en tom stol utan namn. */
    namn: string | null
    parti: string | null
    rost: Rostval
    ledamot_id: number | null
    ersatt: Namngiven | null
    rattelser: Rattelser | null
    partitillhorighet?: Periodmarkering | null
  }[]
  per_parti: { parti: string | null; ja: number; nej: number; avstar: number; franvarande: number }[]
}

/** En sittning i ett protokoll med flera sittningar samma dag, med eget försättsblad (#85). */
export interface Sittningsref {
  nummer: number
  plats: string | null
  starttid: string | null
  sluttid: string | null
  paragrafer: number[]
  /** Den som fattade sittningens beslut på delegation, t.ex. 'kommunstyrelsens presidium'. */
  delegation: string | null
}
export interface Sittning extends Sittningsref {
  beslutande: Person[]
}

export interface Sammantrade extends Omit<Sammantradesrad, 'sammanstallning'> {
  narvaro: Person[]
  behandlingar: Behandlingsrad[]
  /** Paragraferna i ärendelistan som inte kunde läsas (#358). De ingår inte i `behandlingar`. */
  olasta_paragrafer: OlastParagraf[]
  /** Tom när protokollet har en enda sittning. */
  sittningar: Sittning[]
  sammanstallning: Sammanstallning | null
  /** Alla sammanträdets dokument (#229), huvudkällan först. */
  dokument: Sammantradesdokument[]
  /** Sammanträdets alla publicerade länkar till tidningsartiklar (#238, #273), en per adress. */
  artikellankar?: Sammantradesartikel[]
}

export interface Behandling extends Behandlingsrad {
  sammantrade: Sammantradesrad
  /** Dokumentet behandlingen kommer ifrån när det inte är sammanträdets protokoll (#229), annars null. */
  kalla: Sammantradesdokument | null
  beslutande: Person[]
  jav: Person[]
  /** Ärendet behandlingen hör till (ADR-0003), med vägen som en kort tidslinje (#294). */
  arende: Arendevag | null
  /** Sittningen paragrafen hör till, när protokollet har flera sittningar (#85). */
  sittning: Sittningsref | null
  foregaende: number | null
  nasta: number | null
  /** Yrkandet med inledningen och att-satserna (#284). Utan att-satser är inledningen hela texten. */
  yrkanden: { text: string; inledning: string; att_satser: string[]; personer: Namngiven[] }[]
  propositionsordning: string | null
  /** Skälen för en återremiss som de står i protokollet (#347), en rad per stycke, och vem som lämnade dem. */
  aterremisskal: { text: string; personer: Namngiven[] }[]
  voteringar: Votering[]
  reservationer: { text: string; personer: Namngiven[]; partier: string[] }[]
  /** Styrande dokument som behandlingen fastställde, enligt dokumentinformationen (#63). */
  styrande_dokument?: { id: number; titel: string }[]
  /** Detaljplaner och planprogram som en redaktör har kopplat till behandlingen (#237). */
  detaljplaner?: { id: number; namn: string; typ: Plantyp | null }[]
  /** Revisionens granskningar som behandlingen svarar på, enligt redaktionen (#337). */
  revision?: { id: number; titel: string; typ: Granskningstyp | null; typnamn: string | null; ar: number }[]
  /** Publicerade länkar till tidningsartiklar om behandlingen (#238). */
  artikellankar?: Artikellank[]
}

export class Saknas extends Error {}

async function hamtaEllerSaknas<T>(url: string): Promise<T> {
  const svar = await fetch(url)
  if (svar.status === 404) throw new Saknas()
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

export const hamtaOrgan = () => hamta<Organ[]>('/api/organ')
export const hamtaSammantraden = (organ?: string) =>
  hamta<Sammantradesrad[]>(`/api/sammantraden${organ ? `?organ=${encodeURIComponent(organ)}` : ''}`)
export interface Soktraff {
  paragraf: number
  rubrik: string
  diarienummer: string[]
  /** Diarienumret står i kallelsen, inte i protokollet (#109). */
  diarienummer_ur_kallelsen?: boolean
  sammantrade: { id: number; datum: string | null; tolkning: 'tolkad' | 'ej_tolkad'; organ: Organ }
}
export interface Sokresultat {
  /** Antal träffar totalt. Högst 200 skickas. */
  antal: number
  traffar: Soktraff[]
}
export const sokBehandlingar = (q: string, organ?: string, ar?: string, datum?: string) => {
  const p = new URLSearchParams({ q })
  if (organ) p.set('organ', organ)
  if (ar) p.set('ar', ar)
  if (datum) p.set('datum', datum)
  return hamta<Sokresultat>(`/api/behandlingar?${p}`)
}
export const hamtaBehandlingsstatistik = (fran?: string, till?: string, organ?: string) => {
  const p = new URLSearchParams()
  if (fran) p.set('fran', fran)
  if (till) p.set('till', till)
  if (organ) p.set('organ', organ)
  return hamta<Behandlingsstatistik>(`/api/statistik/behandlingar?${p}`)
}
function intervallparametrar(fran?: string, till?: string, organ?: string) {
  const p = new URLSearchParams()
  if (fran) p.set('fran', fran)
  if (till) p.set('till', till)
  if (organ) p.set('organ', organ)
  return p
}
export const hamtaBehandlingarAvTyp = (typ: string, fran?: string, till?: string, organ?: string) =>
  hamta<Statistikbehandling[]>(`/api/statistik/behandlingar/${typ}?${intervallparametrar(fran, till, organ)}`)
/** En motionär: en person i registret med parti, eller ett parti utan namn (en partigrupp). */
export interface Motionar {
  person_id: number | null
  namn: string | null
  parti: string | null
  partitillhorighet?: Periodmarkering | null
}

/** Förslag på parti för en motionär vid sammanträdet där motionen väcktes, med källa (#78). */
export interface Partiforslag {
  parti: string | null
  kalla: {
    grund: 'partitillhorighet' | 'narvaro' | 'samma_protokoll' | 'annat_protokoll'
    sammantrade: { id: number; datum: string | null; organ: Organ } | null
  } | null
}
export const hamtaMotionarParti = (personId: number, sammantradeId: number) =>
  hamta<Partiforslag>(`/api/motionarer/parti?person_id=${personId}&sammantrade_id=${sammantradeId}`)

export const hamtaMotionsstatistik = (fran?: string, till?: string, organ?: string) =>
  hamta<Motionsstatistik>(`/api/statistik/motioner?${intervallparametrar(fran, till, organ)}`)
export const hamtaAterkommande = (fran?: string, till?: string, organ?: string) =>
  hamta<Aterkommande>(`/api/statistik/aterkommande?${intervallparametrar(fran, till, organ)}`)
export const hamtaAvvikelser = (fran?: string, till?: string, organ?: string) =>
  hamta<Avvikelser>(`/api/avvikelser?${intervallparametrar(fran, till, organ)}`)
// Protokollavvikelser att anmäla till kommunen (#47)

export type Protokollavvikelsetyp =
  | 'rostsumma'
  | 'parti_olika'
  | 'ersattare'
  | 'paragrafnummer'
  | 'parti_saknas'
  | 'stavning'
export type Protokollavvikelsestatus = 'ny' | 'anmald' | 'rattad' | 'inte_fel'

/** En uppgift i protokollet som inte stämmer med en annan uppgift i samma protokoll. */
export interface Protokollavvikelse {
  id: number
  typ: Protokollavvikelsetyp
  typnamn: string
  paragraf: number | null
  rubrik: string | null
  sida: number | null
  /** Till sidan i protokollet (#page=N). */
  lank: string
  text: string
  /** Kontrollen hittar avvikelsen i den senaste tolkningen av protokollet. */
  hittas: boolean
  /** Kommunen har publicerat protokollet på nytt, och där finns avvikelsen inte (Reviderad av källan). */
  reviderad: { datum: string; url: string } | null
  status: Protokollavvikelsestatus
  statusnamn: string
  statusdatum: string | null
  anteckning: string | null
}

export interface Protokollavvikelser {
  fran: number
  till: number
  organ: Organ | null
  typer: { id: Protokollavvikelsetyp; namn: string; antal: number }[]
  statusar: { id: Protokollavvikelsestatus; namn: string; antal: number }[]
  sammantraden: {
    sammantrade: Kortsammantrade
    url: string
    /** Saklig text att skicka till nämndsekreteraren. Tom när inget finns att anmäla. */
    sammanstallning: string
    avvikelser: Protokollavvikelse[]
  }[]
}

export function hamtaProtokollavvikelser(filter: { fran?: string; till?: string; organ?: string; typ?: string; status?: string }) {
  const p = new URLSearchParams(intervallparametrar(filter.fran, filter.till, filter.organ))
  if (filter.typ) p.set('typ', filter.typ)
  if (filter.status) p.set('status', filter.status)
  return hamta<Protokollavvikelser>(`/api/protokollavvikelser?${p}`)
}

/** Redaktören sätter status med datum och anteckning. */
export async function sattProtokollavvikelsestatus(
  id: number,
  status: Protokollavvikelsestatus,
  datum: string,
  anteckning: string,
): Promise<Protokollavvikelse> {
  const svar = await fetch(`/api/protokollavvikelser/${id}/status`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, datum: datum || null, anteckning }),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}
// Lagvarningar (#243): uppgifterna tyder på att något kan avvika från kommunallagen. Bara för redaktionen.

export type Lagvarningskontroll = 'jav' | 'beslutforhet' | 'motion'
export type Lagvarningsstatus = 'ny' | 'avvikelse' | 'inte_avvikelse' | 'anmald'

/** En uppgift som varningen bygger på, med källa. */
export interface Lagvarningsunderlag {
  text: string
  sammantrade: Kortsammantrade | null
  paragraf: number | null
  sida: number | null
  /** Protokollet, med #page=N när sidan är känd. */
  dokument: string | null
  /** En sida på plattformen, när uppgiften inte kommer ur ett protokoll. */
  till?: string
}

export interface Lagvarning {
  id: number
  kontroll: Lagvarningskontroll
  kontrollnamn: string
  /** Kapitel och paragraf i kommunallagen: id "5:47", namn "KL 5 kap. 47 §". */
  lagrum: { id: string; namn: string }
  /** Vad lagen kräver, kort. Ingen bedömning av fallet. */
  forklaring: string
  organ: Organ
  sammantrade: Kortsammantrade | null
  paragraf: number | null
  /** Paragraferna i sammanträdet som varningen gäller. */
  paragrafer: number[]
  rubrik: string | null
  sida: number | null
  lank: string | null
  text: string
  underlag: Lagvarningsunderlag[]
  hittad: string
  /** Kontrollen hittar varningen i de senaste uppgifterna. */
  hittas: boolean
  status: Lagvarningsstatus
  statusnamn: string
  statusdatum: string | null
  anteckning: string | null
}

export interface Lagvarningar {
  lagrum: { id: string; namn: string; antal: number }[]
  organ: (Organ & { antal: number })[]
  statusar: { id: Lagvarningsstatus; namn: string; antal: number }[]
  varningar: Lagvarning[]
}

export function hamtaLagvarningar(filter: { lagrum?: string; organ?: string; status?: string }) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(filter)) if (v) p.set(k, v)
  return hamta<Lagvarningar>(`/api/lagvarningar?${p}`)
}

/** Lagvarningarna för ett sammanträde, eller för en paragraf i det. */
export function hamtaLagvarningarFor(sammantrade: number, paragraf?: number) {
  const p = new URLSearchParams({ sammantrade: String(sammantrade) })
  if (paragraf !== undefined) p.set('paragraf', String(paragraf))
  return hamta<{ varningar: Lagvarning[] }>(`/api/lagvarningar?${p}`)
}

/** Redaktören sätter status med datum och anteckning. */
export async function sattLagvarningsstatus(
  id: number,
  status: Lagvarningsstatus,
  datum: string,
  anteckning: string,
): Promise<Lagvarning> {
  const svar = await fetch(`/api/lagvarningar/${id}/status`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, datum: datum || null, anteckning }),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

export const hamtaSammantrade = (id: number | string) =>
  hamtaEllerSaknas<Sammantrade | KommandeSammantrade>(`/api/sammantraden/${id}`)

/** En punkts underlag i kommunens PDF (#314): sidorna och länken till den första. Ingen kopia sparas. */
export interface Kallelseunderlag {
  fran: number
  /** Sidan före nästa punkt med en sida, eller dokumentets sista. null när sidantalet inte är känt. */
  till: number | null
  storlek: number | null
  /** Kommunens PDF på sidan, eller null när kallelsen inte längre finns på kommunens webbplats. */
  url: string | null
  /** Bara på protokollets behandlingar. */
  titel?: string
  typ?: 'kungorelse' | 'kallelse' | 'handlingar'
}

/** En tidigare behandling i ärendet, för en punkt i kallelsen (#314). */
export interface Tidigarebehandling {
  sammantrade: { id: number; datum: string | null; organ: Organ }
  paragraf: number
  rubrik: string | null
  beslut: string | null
  utfall: Vagutfall
  /** Märkningarna på behandlingen (#162, #319). */
  markningar: Markning[]
}

/** Förslaget till beslut ur kallelsen (#319). */
export interface Kallelseforslag {
  /** "Kommunstyrelsen föreslår kommunfullmäktige besluta", null när bara rubriken står. */
  inledning: string | null
  /** Att-satserna. En uppställning efter en sats (ledamöter och ersättare) hör till den, med radbrytningarna kvar. */
  att_satser: string[]
  /** Tabellerna i förslaget som inte kunde läsas ut (#321), med länken till sidan i kallelsen. */
  olasta_tabeller: OlastTabell[]
}

export interface Kallelsepunkt {
  ordning: number
  /** Kallelsens paragrafnummer, preliminärt. */
  paragraf: number | null
  rubrik: string
  diarienummer: string[]
  sida: number | null
  underlag: Kallelseunderlag | null
  /** Förslaget till beslut, null när det inte kunde läsas eller listan bara delvis är läst. */
  forslag: Kallelseforslag | null
  /** Ärendena med tidigare behandlingar, genom automatiska och bekräftade kopplingar (ADR-0003). */
  arenden: { id: number; behandlingar: Tidigarebehandling[] }[]
}

/** Ett planerat sammanträde med en läst kallelse, före protokollet (#314). */
export interface KommandeSammantrade {
  id: number
  kommande: true
  organ: Organ
  datum: string
  starttid: string | null
  plats: string | null
  plats_kalla: 'protokoll' | 'kallelse' | 'antagen' | null
  status: 'planerat' | 'installt' | 'borttaget' | 'hallet'
  kallelse: {
    titel: string
    typ: 'kungorelse' | 'kallelse' | 'handlingar'
    /** Kommunens PDF på sidan 1, eller null när den inte längre finns där. */
    url: string | null
    storlek: number | null
    sidor: number | null
    status: 'last' | 'delvis_fel'
    finns_inte_langre: boolean
    senast_sedd: string
  }
  punkter: Kallelsepunkt[]
  antal: { punkter: number; med_underlag: number; arenden_med_tidigare_behandlingar: number }
  avvikelser: Avvikelse[]
}
export const hamtaBehandling = (id: number | string, paragraf: number | string) =>
  hamtaEllerSaknas<Behandling>(`/api/sammantraden/${id}/behandlingar/${paragraf}`)

// Ledamotsregistret (#30)

export interface Ledamotsrad {
  id: number
  namn: string
  /** Andra namn som en redaktör slagit ihop med personen. */
  andra_namn: string[]
  /** Partiet enligt det senaste protokollet. */
  parti: string | null
  partier: string[]
  organ: Organ[]
  antal_sammantraden: number
  senast: string | null
}

export interface Ledamot {
  id: number
  namn: string
  /** Satt när adressen gällde ett namn som slagits ihop med personen. */
  sammanslagen_med: number | null
  namn_varianter: { id: number; namn: string; huvudnamn: boolean; antal: number }[]
  partier_over_tid: { parti: string | null; fran: string | null; till: string | null; antal: number }[]
  /** Publicerade fastställda partitillhörigheter (#100), äldst först. */
  partitillhorighet: Pick<Partitillhorighet, 'id' | 'parti' | 'fran' | 'till' | 'motivering' | 'publicerad'>[]
  organ: {
    organ: Organ
    roller: string[]
    antal: number
    fran: string | null
    till: string | null
    beslutande: number
    ej_tjanstgorande: number
    franvarande: number
  }[]
  sammantraden: {
    sammantrade: { id: number; datum: string | null; starttid: string | null; organ: Organ; tolkning: string }
    namn: string
    parti: string | null
    parti_harlett: PartiHarlett | null
    rattelser: Rattelser | null
    partitillhorighet: Periodmarkering | null
    roll: string | null
    kategori: 'beslutande' | 'ej_tjanstgorande' | 'franvarande'
    tjanstgor_for: { namn: string; parti: string | null } | null
    /** Alla tjänstgöringar vid sammanträdet. En ersättare kan tjänstgöra för flera ledamöter. */
    tjanstgoringar: { namn: string; parti: string | null; paragrafer: number[] | null }[]
    paragrafer: number[] | null
    jav: number[]
  }[]
  /** Röster i voteringar, senaste först. */
  roster: {
    sammantrade: { id: number; datum: string | null; organ: Organ }
    paragraf: number
    rubrik: string
    votering: number
    antal_voteringar: number
    namn: string
    parti: string | null
    rost: Rostval
    partitillhorighet?: Periodmarkering | null
    /** Publicerade rättelser av rösten eller partiet. */
    rattelser?: Rattelser | null
    ersatt: { namn: string; parti: string | null } | null
    ja_forslag: string | null
    nej_forslag: string | null
    vinnare: 'ja' | 'nej' | null
    resultat: string | null
    /** Behandlingens märkningar (#162). */
    markningar: Markning[]
  }[]
}

export const hamtaLedamoter = () => hamta<Ledamotsrad[]>('/api/ledamoter')
export const hamtaLedamot = (id: number | string) => hamtaEllerSaknas<Ledamot>(`/api/ledamoter/${id}`)

async function skrivLedamot(url: string): Promise<Ledamot> {
  const svar = await fetch(url, { method: 'POST' })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}
export const slaIhopLedamoter = (huvud: number, med: number) =>
  skrivLedamot(`/api/ledamoter/${huvud}/sammanslagningar?med=${med}`)
export const delaUppLedamot = (namnId: number) => skrivLedamot(`/api/ledamoter/${namnId}/uppdelning`)

// Ärendespårning (#32, ADR-0003)

export type Kopplingsstatus = 'automatisk' | 'forslag' | 'bekraftad' | 'avvisad'

export interface Behandlingsref {
  sammantrade: { id: number; datum: string | null; organ: Organ }
  paragraf: number
  rubrik: string
}

/** Kopplingen som läsaren får den på ärendets sida, utan vem som beslutade. */
export interface Arendekoppling {
  id: number
  /** Den tidigare behandlingen. */
  fran: Behandlingsref
  till: Behandlingsref
  grund: 'diarienummer' | 'hanvisning' | 'motionstitel' | 'rubrik' | 'manuell'
  /** Diarienumret, hänvisningen som den står i beslutsunderlaget, motionens normaliserade titel eller rubriken. Tom för
   *  en koppling som en redaktör gjort för hand (#347). */
  underlag: string
  status: Kopplingsstatus
}

/** Kopplingen i redaktionens kö. */
export interface Koppling extends Arendekoppling {
  /** Redaktören som fattade det senaste beslutet, och när. */
  redaktor: string | null
  beslutad: string | null
  /** Alla beslut om kopplingen, äldst först (#77). Skrivs aldrig över. */
  historik: Kopplingsbeslut[]
}

export interface Kopplingsbeslut {
  status: Exclude<Kopplingsstatus, 'automatisk'>
  redaktor: string
  tid: string
  /** Krävs när ett tidigare beslut ändras. */
  motivering: string | null
}

/** En koppling mellan en behandling och något annat: en detaljplan (#237) eller en av revisionens granskningar (#337). */
export interface Objektkoppling {
  id: number
  status: Exclude<Kopplingsstatus, 'automatisk'>
  grund: string
  /** Det som förekommer i behandlingen. */
  underlag: string
  redaktor: string | null
  beslutad: string | null
  behandling: Behandlingsref
  historik: Kopplingsbeslut[]
}

/** Behandlingens utfall i ärendets väg (#294), med samma regler som ärendesidan. */
export type Vagutfall = { typ: 'forslag'; organ: string } | { typ: 'aterremiss' | 'bordlaggning' | 'beslut' }

/** Ett steg i ärendets väg på paragrafsidan: en behandling, eller en lucka med behandlingar som inte visas. */
export type Vagsteg =
  | {
      typ: 'behandling'
      sammantrade: { id: number; datum: string | null; organ: Organ }
      paragraf: number
      rubrik: string | null
      utfall: Vagutfall
      /** Behandlingen som paragrafsidan visar. */
      aktuell: boolean
    }
  | { typ: 'lucka'; antal: number }

/** Ärendet på paragrafsidan (#294). Fler än sex behandlingar kortas av runt den aktuella. */
export interface Arendevag {
  id: number
  antal_behandlingar: number
  vag: Vagsteg[]
  /** Det senaste beslutet, om det inte är ett förslag till ett annat organ. */
  slutligt_beslut: { sammantrade_id: number; paragraf: number; organ: Organ; datum: string | null } | null
  /** Bevaka ärendet från paragrafen (#307): ett ärende utan diarienummer kan inte bevakas. */
  kan_bevakas?: boolean
  /** Om den inloggade bevakar ärendet, null utan inloggning. */
  bevakas?: boolean | null
}

export interface Arende {
  id: number
  rubrik: string | null
  diarienummer: string[]
  /** I tidsordning. */
  behandlingar: (Behandlingsref & {
    diarienummer: string[]
    diarienummer_kallelse?: Diarienummerkallelse | null
    beslut: string | null
    markningar: Markning[]
  })[]
  kopplingar: Arendekoppling[]
  /** Summan av behandlingarnas märkningar, med Lång beredning och Återkommande (#162). */
  markningar: Markning[]
  /** Det senaste beslutet, om det inte är ett förslag till ett annat organ. */
  slutligt_beslut: ({ sammantrade_id: number; paragraf: number; organ: Organ; datum: string | null; beslut: string } &
    Beslutsdelar) | null
  /** Publicerade länkar till tidningsartiklar om ärendets behandlingar (#238). */
  artikellankar?: Artikellank[]
  /** Bevaka ärendet (#307): ett ärende utan diarienummer kan inte bevakas. */
  kan_bevakas: boolean
  /** Om den inloggade bevakar ärendet, null utan inloggning. */
  bevakas: boolean | null
}

export const hamtaArende = (id: number | string) => hamtaEllerSaknas<Arende>(`/api/arenden/${id}`)

export async function hamtaKopplingar(status: Kopplingsstatus = 'forslag', mina = false): Promise<Koppling[]> {
  const svar = await fetch(`/api/kopplingar?status=${status}${mina ? '&mina=true' : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

async function beslutaKoppling(id: number, beslut: 'bekraftelse' | 'avvisning'): Promise<Koppling> {
  const svar = await fetch(`/api/kopplingar/${id}/${beslut}`, { method: 'POST' })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}
export const bekraftaKoppling = (id: number) => beslutaKoppling(id, 'bekraftelse')

/** Namnvarianter med mellannamn eller annan stavning som kan vara samma person (#165). */
export type Namnforslagsstatus = 'forslag' | 'bekraftad' | 'avvisad'
export interface Namnforslag {
  id: number
  status: Namnforslagsstatus
  skal: string
  skapad: string
  beslutad_av: string | null
  beslutad: string | null
  /** De två namnen, med personen i registret som namnet hör till. */
  namn: {
    namn: string
    ledamot: Pick<Ledamotsrad, 'id' | 'namn' | 'andra_namn' | 'partier' | 'organ' | 'antal_sammantraden' | 'senast'> | null
  }[]
}

export async function hamtaNamnforslag(status: Namnforslagsstatus = 'forslag'): Promise<Namnforslag[]> {
  const svar = await fetch(`/api/namnforslag?status=${status}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

async function beslutaNamnforslag(id: number, beslut: 'bekrafta' | 'avvisa'): Promise<Namnforslag> {
  const svar = await fetch(`/api/namnforslag/${id}/${beslut}`, { method: 'POST' })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}
export const bekraftaNamnforslag = (id: number) => beslutaNamnforslag(id, 'bekrafta')
export const avvisaNamnforslag = (id: number) => beslutaNamnforslag(id, 'avvisa')
export const avvisaKoppling = (id: number) => beslutaKoppling(id, 'avvisning')

/** Kopplar två behandlingar till samma ärende för hand (#347). Ordningen spelar ingen roll. */
export async function kopplaForHand(
  fran: { sammantrade_id: number; paragraf: number },
  till: { sammantrade_id: number; paragraf: number },
  motivering: string,
): Promise<Koppling> {
  const svar = await fetch('/api/kopplingar', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fran, till, motivering }),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

/** Ändrar ett tidigare beslut om en koppling, med motivering (#77). */
export async function andraKopplingsbeslut(
  id: number,
  status: Exclude<Kopplingsstatus, 'automatisk'>,
  motivering: string,
): Promise<Koppling> {
  const svar = await fetch(`/api/kopplingar/${id}/beslut`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, motivering }),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

// Redaktionella rättelser (#33)

/** En publicerad rättelse av en uppgift. Värdet i fältet är det rättade, `ursprungligt` vad tolkningen sa. */
export interface Rattelsemarkering {
  id: number
  ursprungligt: unknown
  nytt: unknown
  motivering: string
  felet_i?: FeletI | null
  publicerad: string
  /** Tidigare publicerade versioner av rättelsen, senaste först (#74). */
  tidigare?: { nytt: unknown; motivering: string; felet_i: FeletI | null; publicerad: string }[]
}

/** Var felet som en rättelse rättar finns (#74). null: inte angivet (rättelser från före #74). */
export type FeletI = 'protokollet' | 'inlasningen'
export const FELET_I: Record<FeletI | 'ej_angivet', string> = {
  protokollet: 'I protokollet',
  inlasningen: 'I inläsningen',
  ej_angivet: 'Inte angivet',
}
export type Rattelser = Partial<Record<string, Rattelsemarkering>>

export type Rattelsestatus = 'utkast' | 'granskad' | 'publicerad' | 'ersatt' | 'aterkallad'

export interface NyRattelse {
  sammantrade_id: number
  objekt: 'behandling' | 'rost' | 'narvaro'
  paragraf?: number
  votering?: number
  namn?: string
  falt: 'rubrik' | 'beslut' | 'diarienummer' | 'typ' | 'rost' | 'parti' | 'motionarer'
  nytt: unknown
  motivering: string
  felet_i: FeletI
}

export interface Rattelse extends Versionerad, Omit<NyRattelse, 'paragraf' | 'votering' | 'namn' | 'felet_i'> {
  id: number
  sammantrade: { id: number; datum: string | null; organ: Organ }
  paragraf: number | null
  votering: number | null
  namn: string | null
  /** Behandlingens rubrik enligt tolkningen. */
  rubrik: string | null
  ursprungligt: unknown
  felet_i: FeletI | null
  status: Rattelsestatus
  redaktor: string
  skapad: string
  granskad_av: string | null
  granskad: string | null
  publicerad_av: string | null
  publicerad: string | null
  /** Versionen den här ersätter när den publiceras (#74). */
  ersatter_id: number | null
  aterkallad_av: string | null
  aterkallad: string | null
  aterkallelse: string | null
  /** Tidigare versioner som den här ersätter, senaste först. */
  tidigare: Rattelse[]
}

async function skrivRattelse(url: string, metod: string, data?: unknown): Promise<Rattelse | null> {
  const svar = await fetch(url, {
    method: metod,
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw await svarsfel(svar)
  return svar.status === 204 ? null : svar.json()
}

export async function hamtaRattelser(status?: Rattelsestatus): Promise<Rattelse[]> {
  const svar = await fetch(`/api/rattelser${status ? `?status=${status}` : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const skapaRattelse = (r: NyRattelse) => skrivRattelse('/api/rattelser', 'POST', r) as Promise<Rattelse>
export const granskaRattelse = (u: Visad) =>
  skrivRattelse(`/api/rattelser/${u.id}/granskning`, 'POST', sedd(u)) as Promise<Rattelse>
export const publiceraRattelse = (u: Visad) =>
  skrivRattelse(`/api/rattelser/${u.id}/publicering`, 'POST', sedd(u)) as Promise<Rattelse>
export const taBortRattelse = (id: number) => skrivRattelse(`/api/rattelser/${id}`, 'DELETE')
/** En ny version av en granskad eller publicerad rättelse, som utkast (#74). */
export const nyVersionAvRattelse = (id: number, data: { nytt?: unknown; motivering: string; felet_i: FeletI | null }) =>
  skrivRattelse(`/api/rattelser/${id}/versioner`, 'POST', data) as Promise<Rattelse>
/** En utgivare återkallar en publicerad rättelse direkt. Tolkningen gäller igen. */
export const aterkallaRattelse = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/rattelser/${u.id}/aterkallelse`, 'POST', sedd(u, motivering)) as Promise<Rattelse>
/** En utgivare kasserar ett utkast eller en granskad rättelse som inte ska publiceras, till exempel en dubblett (#204). */
export const kasseraRattelse = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/rattelser/${u.id}/kassering`, 'POST', sedd(u, motivering)) as Promise<Rattelse>

// Granskade protokoll (#176): en redaktör eller utgivare granskar hela protokollet.

export interface Protokollgranskningsrad {
  id: number
  /** gallande, andrad (en omtolkning ändrade någon uppgift) eller aterkallad (togs tillbaka). */
  status: 'gallande' | 'andrad' | 'aterkallad'
  granskad_av: string
  granskad: string
  andrad: string | null
  aterkallad_av: string | null
  aterkallad: string | null
  aterkallelse: string | null
}
export interface Protokollgranskning {
  gallande: Protokollgranskningsrad | null
  /** Den senaste granskningen upphörde för att en omtolkning ändrade någon uppgift. */
  andrad_efter_granskning: boolean
  kan_granskas: boolean
  /** Rättelser som är utkast eller väntar på publicering. De spärrar granskningen. */
  oppna_rattelser: { id: number; objekt: string; paragraf: number | null; namn: string; falt: string; status: string }[]
  /** Avvikelser i protokollet. De ger en varning men stoppar inte granskningen. */
  avvikelser: string[]
  logg: Protokollgranskningsrad[]
}

async function granskningsanrop(url: string, metod = 'GET', data?: unknown): Promise<Protokollgranskning> {
  const svar = await fetch(url, {
    method: metod,
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}
export const hamtaProtokollgranskning = (sammantradeId: number) =>
  granskningsanrop(`/api/sammantraden/${sammantradeId}/granskning`)
export const granskaProtokoll = (sammantradeId: number) =>
  granskningsanrop(`/api/sammantraden/${sammantradeId}/granskning`, 'POST')
export const taTillbakaGranskning = (sammantradeId: number, motivering: string) =>
  granskningsanrop(`/api/sammantraden/${sammantradeId}/granskning/aterkallelse`, 'POST', { motivering })

// Partiernas budgetförslag (#48) mot gemensamma planförutsättningar (#58)

export interface Skattesats {
  /** Förändring mot planförutsättningarnas skattesats i öre (0 om förslaget inte ändrar den). */
  ore?: number
  /** Skattesatsen i procent, bara för ett år utan planförutsättningar. */
  procent?: number
  /** Sidan i PDF:en. Saknas för ett Word-dokument, som inte har fasta sidor. */
  sida?: number
}
export interface Budgetresultat {
  /** Andel av skatteintäkter, generella bidrag och utjämning. */
  procent: number
  sida?: number
}
/** En åtgärd eller satsning som förslaget anger för en ram (#57), nära originalets text. */
export interface Budgetatgard {
  text: string
  /** Ramens förändring i mnkr, när förslaget anger ett belopp. */
  mnkr?: number
  /** Sidan i PDF:en. Saknas för ett Word-dokument. */
  sida?: number
}
export interface Budgetram {
  organ: string
  mnkr: number
  sida?: number
  atgarder?: Budgetatgard[]
}
/** Ett investeringsprojekt i förslaget (#266): en namngiven investering, nära originalets text. */
export interface Investeringsprojekt {
  text: string
  /** Förändringen i mnkr, negativ för en minskning, när förslaget anger ett belopp. */
  mnkr?: number
  sida?: number
}
/** Förslagets investeringsbudget för en nämnd (#266). */
export interface Budgetinvestering {
  organ: string
  mnkr: number
  sida?: number
  projekt?: Investeringsprojekt[]
}
/** Förslagets investeringar. Saknas fältet är de inte avlästa, och en tom lista betyder att förslaget inte ändrar
 * planförutsättningens investeringar. */
export interface Budgetinvesteringar {
  namnder: Budgetinvestering[]
  /** Förslagets egen totalsumma. */
  totalt?: { mnkr: number; sida?: number }
}
/** Investeringarna mot planförutsättningens investeringsbudget. Inga effekter på resultat eller upplåning räknas. */
export interface Investeringsberakning {
  /** Redaktören har läst av investeringarna. Annars är alla belopp null och listan tom. */
  avlast: boolean
  namnder: {
    organ: string
    mnkr: number
    plan: number | null
    /** False: förslaget tar inte upp nämnden, som då är oförändrad. */
    anges: boolean
    forandring: number | null
    projekt: { antal: number; mnkr: number | null }
  }[]
  mnkr: number | null
  /** Planförutsättningens investeringsbudget totalt. */
  plan: number | null
  forandring: number | null
  angivet: { mnkr: number; sida?: number } | null
  /** Förslagets angivna totalsumma − summan per nämnd. */
  avvikelse: number | null
}
/** Hur stor del av ramens förändring åtgärderna förklarar. */
export interface Atgardstackning {
  antal: number
  /** Summan av åtgärdernas belopp, null om inget belopp anges. */
  mnkr: number | null
  /** Redaktören har läst av åtgärderna för ramen. En tom lista betyder att förslaget inte anger några. */
  avlast: boolean
  /** Ramen ändras men förslaget anger enligt avläsningen inga åtgärder. */
  saknas: boolean
}
/** Hänvisningen till behandlingen där förslaget ställdes. */
export interface Behandlingshanvisning {
  organ: string
  /** ÅÅÅÅ-MM-DD. */
  datum: string
  paragraf: number
}
/** Ett svar i summeringen: vad förslaget säger, med sidorna, eller att förslaget inte tar upp frågan. */
export type Summeringssvar = { text: string; sidor?: number[] } | { anges_inte: true }
/** Uppgifterna för budgetåret. */
export interface Budgetuppgifter {
  skattesats: Skattesats
  resultat: Budgetresultat | null
  ramar: Budgetram[]
  behandling?: Behandlingshanvisning
  /** Ett svar per fråga i mallen (#48). */
  summering?: Record<string, Summeringssvar>
  investeringar?: Budgetinvesteringar
}
/** Behandlingen där förslaget ställdes, med partiets yrkande och voteringarna. Yrkandet och sidan i
 * voteringen är automatiskt kopplade. */
export interface Behandlingskoppling extends Behandlingshanvisning {
  /** False när behandlingen inte finns i plattformen. */
  hittad: boolean
  sammantrade_id: number | null
  rubrik: string | null
  yrkanden: { text: string; personer: { namn: string; parti: string | null; ledamot_id: number | null }[] }[]
  voteringar: {
    nummer: number
    ja_forslag: string | null
    nej_forslag: string | null
    vinnare: 'ja' | 'nej' | null
    lista: { ja: number; nej: number; avstar: number; franvarande: number }
    /** Sidan förslaget stod på, när förslagsställarens namn står i voteringen. */
    sida: 'ja' | 'nej' | null
  }[]
}
export interface Summeringsfraga {
  id: string
  fraga: string
}
export type Summeringsrad = Summeringsfraga & { text?: string; sidor?: number[]; anges_inte?: true }
/** Det som skickas vid rättning: ramar kan anges som förändring, skatten som förändring i öre. */
export interface Budgetuppgifterin {
  skattesats: Skattesats
  resultat: Budgetresultat | null
  ramar: (Omit<Budgetram, 'mnkr'> & { mnkr?: number; forandring?: number })[]
  behandling?: Partial<Behandlingshanvisning>
  summering?: Record<string, Summeringssvar>
  investeringar?: {
    namnder: (Omit<Budgetinvestering, 'mnkr'> & { mnkr?: number; forandring?: number })[]
    totalt?: { mnkr?: number; sida?: number }
  }
}
/** Det som räknas fram ur förslaget och planförutsättningarna. */
export interface Budgetberakning {
  planforutsattningar: boolean
  skattesats: { procent: number | null; ore: number | null; plan: number | null }
  /** Skatteintäkternas förändring i mnkr. */
  skattejustering: number | null
  ramar: { organ: string; mnkr: number; plan: number | null; forandring: number | null; atgarder: Atgardstackning }[]
  /** Summan av förändringarna per nämnd. */
  forandring: number | null
  resultat: { procent: number; mnkr: number | null } | null
  plan_resultat: number | null
  /** Planförutsättningarnas resultat − förändringarna + skatteförändringen. */
  beraknat: number | null
  /** Förslagets resultat − det beräknade. */
  differens: number | null
  investeringar: Investeringsberakning
}
export interface Differens {
  mnkr: number
  procent: number | null
}
export type Budgetstatus = 'utkast' | 'granskad' | 'publicerad' | 'ersatt' | 'aterkallad'
/** "Ändrad efter publicering" (#76): versionen ersätter en som var publicerad, som läsaren kan öppna. */
export interface Andring {
  motivering: string
  /** Den förra versionens id, för `/api/budget/tidigare/...`. */
  tidigare: number
  /** När den här versionen publicerades. Null för ett utkast. */
  publicerad: string | null
}
/** Vem som återkallade en publicerad uppgift, när och varför (#76). Bara för redaktionen. */
export interface Aterkallelse {
  aterkallad_av: string | null
  aterkallad: string | null
  aterkallelse: string | null
}
export interface Budgetforslag {
  id: number
  budgetar: number
  /** Undermappen för en ytterligare budgetbehandling (#247), '' för årets första. */
  budgetbehandling: string
  /** Med undermappen som prefix för en ytterligare budgetbehandling, t.ex. 'november/M+S'. */
  nyckel: string
  partier: string[]
  titel: string
  typ: 'budget' | 'tillagg'
  antagen: boolean
  filnamn: string
  anmarkning: string
  status: Budgetstatus
  uppgifter: Budgetuppgifter
  /** Saknas för ett ersatt förslag i formatet före #58. */
  berakning: Budgetberakning | null
  /** Länk till originaldokumentet. Lägg till `#page=N` för en sida. */
  original: string
  publicerad: string | null
  behandling: Behandlingskoppling | null
  /** Summeringen i mallens ordning, märkt Analys. Null om förslaget inte har någon. */
  summering: Summeringsrad[] | null
  andring: Andring | null
  /** En tidigare årsplan (#247): den antagna årsplanen som ersatte den, i en senare budgetbehandling. */
  ersattes_av?: (Arsplan & { budgetbehandling: string; namn: string }) | null
  differens?: {
    /** Öre. */
    skattesats: number | null
    resultat: Differens | null
    ramar: (Differens & { organ: string })[]
  } | null
}
export interface Budgetutkast extends Budgetforslag, Aterkallelse, Versionerad {
  redaktorer: string[]
  granskad_av: string | null
  granskad: string | null
  publicerad_av: string | null
  andrad: string
  inlast: Budgetuppgifter
  /** Summeringens frågor, för att skriva en summering. */
  mall: Summeringsfraga[]
}
export interface Kalla {
  text: string
  /** Förslaget som källan hänvisar till, och sidan i det. */
  forslag?: number
  sida?: number
}
export interface Planpost {
  post: string
  mnkr: number
  kalla: string
  kallor: Kalla[]
}
export type Plantabell = 'resultatbudget' | 'namnder' | 'investeringar' | 'balansbudget' | 'kassaflode'
export interface Kontroll {
  tabell: Plantabell
  post: string
  summa?: number
  angivet?: number
  differens?: number
  procent?: number
}
export interface Planforutsattningar {
  id: number
  budgetar: number
  /** Budgetbehandlingen planförutsättningarna hör till (#247), '' för årets första. */
  budgetbehandling: string
  status: Budgetstatus
  filnamn: string
  skattesats: { procent: number; kalla: string; kallor: Kalla[] }
  tabeller: Record<Plantabell, Planpost[]>
  kontroller: Kontroll[]
  publicerad: string | null
  andring: Andring | null
}
export interface Planutkast extends Planforutsattningar, Aterkallelse, Versionerad {
  redaktorer: string[]
  granskad_av: string | null
  granskad: string | null
  andrad: string
}
/** En antagen årsplan (#247). */
export interface Arsplan {
  id: number
  nyckel: string
  titel: string
  partier: string[]
  behandling: { organ: string; datum: string; paragraf: number } | null
}
/** Kommunfullmäktiges behandling av budgeten för budgetåret vid ett sammanträde (#247). */
export interface Budgetbehandling {
  /** Undermappen, '' för årsmappen (årets första). */
  budgetbehandling: string
  /** "Juni 2026": fullmäktiges månad och år. */
  namn: string
  datum: string | null
  forslag: number
  arsplan: Arsplan | null
  /** Om årsplanen är den gällande: den i den senaste budgetbehandlingen som har en. */
  gallande: boolean
}
export interface Arsplansandring {
  organ: string
  tidigare: number | null
  gallande: number | null
  differens: number | null
}
/** Ändringar mot tidigare årsplan (#247): tidigare → gällande, räknat ur de lagrade uppgifterna. */
export interface AndringarMotTidigare {
  tidigare: Pick<Budgetforslag, 'id' | 'nyckel' | 'titel' | 'partier' | 'budgetbehandling'>
  gallande: Pick<Budgetforslag, 'id' | 'nyckel' | 'titel' | 'partier' | 'budgetbehandling'>
  ramar: Arsplansandring[]
  /** Skattesatsen i procent och skillnaden i öre. */
  skattesats: { tidigare: number | null; gallande: number | null; differens_ore: number | null }
  /** Resultatet i mnkr, och i procent av skatter och bidrag. */
  resultat: {
    tidigare: number | null
    gallande: number | null
    differens: number | null
    tidigare_procent: number | null
    gallande_procent: number | null
  }
}
export interface Budgetjamforelse {
  budgetar: number
  /** Den visade budgetbehandlingen. */
  budgetbehandling: string
  /** Budgetårets budgetbehandlingar i ordning. Valet visas bara när de är fler än en. */
  budgetbehandlingar: Budgetbehandling[]
  /** Sant när en ytterligare budgetbehandling använder budgetårets planförutsättningar. */
  arvda_planforutsattningar: boolean
  andringar: AndringarMotTidigare | null
  organ: string[]
  antagen: number | null
  planforutsattningar: Planforutsattningar | null
  /** Summeringens frågor, samma för alla förslag. */
  mall: Summeringsfraga[]
  forslag: Budgetforslag[]
  /** Planförutsättningarnas skatteintäkter och generella bidrag och utjämning mot SKR:s prognoser (#62). */
  skr: SkrJamforelse
  /** Det som är återkallat för rättning och inte har fått en rättad publicerad version (#76). */
  aterkallat: {
    planforutsattningar: boolean
    forslag: Pick<Budgetforslag, 'nyckel' | 'partier' | 'titel' | 'typ'>[]
  }
}

export interface SkrJamforelse {
  planforutsattningar_mnkr: number | null
  /** En rad per skatteunderlagsprognos med en siffra för budgetåret, sorterade efter publiceringsdatum. */
  prognoser: {
    cirkular: string
    publicerad: string
    url: string
    filnamn: string
    mnkr: number
    /** SKR − planförutsättningar. */
    differens: { mnkr: number; procent: number | null } | null
  }[]
  /** Varför jämförelsen saknas, annars null. */
  saknas: string | null
}

export const hamtaBudgetar = () =>
  hamta<{ budgetar: number; forslag: number; antagen: boolean }[]>('/api/budget')
/** Utan budgetbehandling visas den med den gällande årsplanen. '' är årsmappen (#247). */
export const hamtaBudget = (ar: number, budgetbehandling?: string) =>
  hamta<Budgetjamforelse>(
    `/api/budget/${ar}${budgetbehandling === undefined ? '' : `?budgetbehandling=${encodeURIComponent(budgetbehandling)}`}`,
  )
/** Två förslag för budgetåret, A och B, mot sina egna planförutsättningar och med skillnaden B − A (#266). */
export interface Tvaforslag {
  budgetar: number
  budgetbehandlingar: Budgetbehandling[]
  /** Budgetårets publicerade förslag att välja mellan. */
  alternativ: (Pick<Budgetforslag, 'nyckel' | 'partier' | 'titel' | 'typ' | 'antagen' | 'budgetbehandling'> & { namn: string | null })[]
  /** Valda nycklar som inte är publicerade förslag. */
  saknas: string[]
  a: (Budgetforslag & { namn: string | null; planforutsattningar_fran: string }) | null
  b: (Budgetforslag & { namn: string | null; planforutsattningar_fran: string }) | null
  planforutsattningar: { a: Planforutsattningar | null; b: Planforutsattningar | null }
  olika_planforutsattningar: boolean
  organ: string[]
  investeringsorgan: string[]
  skillnad: {
    ramar: Record<string, number | null>
    ramar_totalt: number | null
    investeringar: Record<string, number | null>
    investeringar_totalt: number | null
    skattesats_ore: number | null
    resultat: number | null
    resultat_procent: number | null
  } | null
}
export const hamtaTvaForslag = (ar: number, a?: string, b?: string) => {
  const q = new URLSearchParams()
  if (a) q.set('a', a)
  if (b) q.set('b', b)
  return hamta<Tvaforslag>(`/api/budget/${ar}/jamfor${q.toString() ? `?${q}` : ''}`)
}
/** Adressen till jämförelsen av två förslag. Nycklarna kodas, så att `november/M+S` går att dela. */
export const jamforLank = (ar: number, a?: string, b?: string) => {
  const q = new URLSearchParams()
  if (a) q.set('a', a)
  if (b) q.set('b', b)
  return `/politik/budget/${ar}/jamfor${q.toString() ? `?${q}` : ''}`
}
/** Budgetbehandlingen ett förslag hör till, ur nyckeln: 'november/M+S' → 'november'. */
export const budgetbehandlingAv = (nyckel: string) => (nyckel.includes('/') ? nyckel.split('/')[0] : '')
export async function hamtaBudgetutkast(status?: Budgetstatus): Promise<Budgetutkast[]> {
  const svar = await fetch(`/api/budgetforslag${status ? `?status=${status}` : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const andraBudgetforslag = (
  id: number,
  versionsmarkor: string,
  data: Partial<Pick<Budgetforslag, 'partier' | 'titel' | 'antagen' | 'anmarkning'>> & { uppgifter?: Budgetuppgifterin },
) => skrivRattelse(`/api/budgetforslag/${id}`, 'PATCH', { ...data, versionsmarkor }) as unknown as Promise<Budgetutkast>
export const granskaBudgetforslag = (u: Visad) =>
  skrivRattelse(`/api/budgetforslag/${u.id}/granskning`, 'POST', sedd(u)) as unknown as Promise<Budgetutkast>
export const publiceraBudgetforslag = (u: Visad) =>
  skrivRattelse(`/api/budgetforslag/${u.id}/publicering`, 'POST', sedd(u)) as unknown as Promise<Budgetutkast>
/** En ny version av ett publicerat eller återkallat förslag, som utkast med samma uppgifter (#76). */
export const nyVersionAvBudgetforslag = (id: number, motivering: string) =>
  skrivRattelse(`/api/budgetforslag/${id}/versioner`, 'POST', { motivering }) as unknown as Promise<Budgetutkast>
/** En förra version av ett förslag som har ändrats efter publicering. */
export const hamtaTidigareForslag = (id: number) =>
  hamtaEllerSaknas<Budgetforslag & { status: Budgetstatus }>(`/api/budget/tidigare/forslag/${id}`)
/** En utgivare återkallar ett publicerat förslag direkt, med motivering (#76). */
export const aterkallaBudgetforslag = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/budgetforslag/${u.id}/aterkallelse`, 'POST', sedd(u, motivering)) as unknown as Promise<Budgetutkast>
/** En utgivare kasserar ett utkast eller ett granskat förslag som inte ska publiceras, till exempel fel fil (#206). */
export const kasseraBudgetforslag = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/budgetforslag/${u.id}/kassering`, 'POST', sedd(u, motivering)) as unknown as Promise<Budgetutkast>
export async function hamtaPlanutkast(status?: Budgetstatus): Promise<Planutkast[]> {
  const svar = await fetch(`/api/planforutsattningar${status ? `?status=${status}` : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const granskaPlanforutsattningar = (u: Visad) =>
  skrivRattelse(`/api/planforutsattningar/${u.id}/granskning`, 'POST', sedd(u)) as unknown as Promise<Planutkast>
export const publiceraPlanforutsattningar = (u: Visad) =>
  skrivRattelse(`/api/planforutsattningar/${u.id}/publicering`, 'POST', sedd(u)) as unknown as Promise<Planutkast>
/** Uppgifterna i planförutsättningarna, som de skickas när ett utkast rättas i gränssnittet (#76). */
export interface Planuppgifterin {
  skattesats: { procent: number; kalla: string }
  tabeller: Record<Plantabell, { post: string; mnkr: number; kalla: string }[]>
}
export const andraPlanforutsattningar = (id: number, versionsmarkor: string, uppgifter: Planuppgifterin) =>
  skrivRattelse(`/api/planforutsattningar/${id}`, 'PATCH', { uppgifter, versionsmarkor }) as unknown as Promise<Planutkast>
export const nyVersionAvPlanforutsattningar = (id: number, motivering: string) =>
  skrivRattelse(`/api/planforutsattningar/${id}/versioner`, 'POST', { motivering }) as unknown as Promise<Planutkast>
export const hamtaTidigarePlan = (id: number) =>
  hamtaEllerSaknas<Planforutsattningar>(`/api/budget/tidigare/planforutsattningar/${id}`)
/** En utgivare återkallar publicerade planförutsättningar direkt, med motivering (#76). */
export const aterkallaPlanforutsattningar = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/planforutsattningar/${u.id}/aterkallelse`, 'POST', sedd(u, motivering)) as unknown as Promise<Planutkast>
/** En utgivare kasserar ett utkast eller granskade planförutsättningar som inte ska publiceras (#208). */
export const kasseraPlanforutsattningar = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/planforutsattningar/${u.id}/kassering`, 'POST', sedd(u, motivering)) as unknown as Promise<Planutkast>

// Sammanträdesplaner (#68): organens planer så som webbsidan visar dem, och skillnaderna mot besluten i
// protokollen. Bara för redaktionen.
export type Planstatus = 'planerat' | 'installt' | 'borttaget'
/** Varifrån planen kommer: tabellen på webbsidan, eller organets beslut i protokollet innan tabellen finns (#99). */
export type Plankalla = 'webbsidan' | 'beslut'

export interface Planversion {
  version: number
  datum: string | null
  starttid: string | null
  status: Planstatus
  anmarkning: string | null
  kalltext: string
  hamtad: string
  kalla: Plankalla
}

export interface PlaneratSammantrade {
  id: number
  nyckel: string
  datum: string | null
  manad: string
  starttid: string | null
  status: Planstatus
  anmarkning: string | null
  version: number
  protokoll: boolean
  kalla: Plankalla
  beslut: { sammantrade_id: number; paragraf: number; datum: string } | null
  versioner: Planversion[]
}

export interface Planskillnad {
  datum: string
  typ: 'bara_sidan' | 'bara_beslutet' | 'tid'
  sidan: string | null
  beslutet: string | null
}

export interface Sammantradesplan {
  organ: { id: string; namn: string }
  ar: number
  url: string | null
  sammantraden: PlaneratSammantrade[]
  /** Webbsidan har ingen plan för året än: alla sammanträden kommer från beslut i protokollen. */
  bara_beslut: boolean
  beslut: { sammantrade_id: number; paragraf: number; rubrik: string; datum: string }[]
  skillnader: Planskillnad[] | null
}

export async function hamtaSammantradesplaner(): Promise<Sammantradesplan[]> {
  const svar = await fetch('/api/sammantradesplaner')
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Kalendern över sammanträden (#68). Flödena ligger på /kalender/<flode>.ics och följer läsningen: öppna med
// ANONYM_LASNING, annars bara för inloggade (#220).
export interface Kalenderhandelse {
  id: number
  uid: string
  /** flode är null när organet inte har något eget flöde (valnämnden, #355). */
  organ: { id: string; namn: string; flode: string | null }
  datum: string
  starttid: string | null
  sluttid: string | null
  sluttid_ungefarlig: boolean
  plats: string | null
  plats_antagen: boolean
  plats_kalla: 'protokoll' | 'kallelse' | 'antagen' | null
  status: 'planerat' | 'installt' | 'borttaget' | 'hallet'
  kallelse: { titel: string; url: string; typ: 'kungorelse' | 'kallelse'; storlek: number | null } | null
  handlingar: { titel: string; url: string; storlek: number | null }[]
  webbsandning: { url: string; inspelning: boolean } | null
  protokoll: boolean
  /** Föredragningslistan i kallelsen är läst: sammanträdet har en sida före protokollet (#314). */
  kallelsens_punkter: boolean
  /** Sidan har handlingarnas ärenden, inte bara kungörelsens (#331). */
  handlingar_lasta: boolean
  sekvens: number
  andrad: string | null
  plan_url: string | null
  /** Planerat enligt ett beslut i protokollet, när webbsidan saknar plan för året (#99). */
  beslut: { sammantrade_id: number; paragraf: number; datum: string; organ: { id: string; namn: string } } | null
}

export interface Kalender {
  idag: string
  floden: { organ: string; namn: string; flode: string | null }[]
  handelser: Kalenderhandelse[]
  /** Organen som visas (#307): de som kontot följer, eller null för alla. */
  urval: string[] | null
}

/** `alla` = Visa allt (#307): också organ som kontot inte följer. */
export async function hamtaKalender(alla = false): Promise<Kalender> {
  const svar = await fetch(alla ? '/api/kalender?alla=true' : '/api/kalender')
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Kommande: ärenden som inte är avslutade (automatiskt tolkade uppgifter)

export type Kommandestatus = 'motion' | 'medborgarforslag' | 'aterremiss' | 'bordlaggning' | 'forslag' | 'uppdrag'

export interface Kommandearende {
  arende_id: number
  rubrik: string
  status: Kommandestatus
  /** Organet som ska fatta nästa beslut, när det framgår. */
  vantar_pa: Organ | null
  /** Sedan när ärendet väntar: väckt (motioner) eller senaste behandlingen. */
  sedan: string
  /** För motioner: om datumet är när motionen väcktes, annars är det första behandlingen. */
  vackt: boolean
  dagar: number
  /** Tidpunkt för återrapportering som beslutet anger, som det står. */
  frist: string | null
  /** Som protokollet anger dem. Namnet saknas när bara partiet anges. */
  motionarer: { namn: string | null; parti: string | null }[]
  diarienummer: string[]
  antal_behandlingar: number
  senaste: Behandlingsref & { beslut: string | null }
  /** Ärendets märkningar (#162). */
  markningar: Markning[]
}

export interface Kommande {
  idag: string
  manader: number
  statusar: { id: Kommandestatus; namn: string; antal: number }[]
  /** Märkningarna bland ärendena, med antal ärenden (#162). */
  markningar: { id: Markningsid; namn: string; antal: number }[]
  arenden: Kommandearende[]
}

export interface Underlagsbehandling extends Behandlingsref {
  diarienummer: string[]
  beslut: string | null
  protokoll: Protokollkalla | null
  /** Hänvisningar i beslutsunderlaget, med behandlingen de pekar på när den finns i protokollen. */
  hanvisningar: { text: string; behandling: { sammantrade_id: number; paragraf: number } | null }[]
}

export interface Arendeunderlag extends Omit<Arende, 'behandlingar'> {
  behandlingar: Underlagsbehandling[]
}

export const hamtaKommande = (manader?: number) =>
  hamta<Kommande>(`/api/kommande${manader ? `?manader=${manader}` : ''}`)
export const hamtaArendeunderlag = (id: number | string) => hamtaEllerSaknas<Arendeunderlag>(`/api/kommande/${id}`)

// Fastställd partitillhörighet per period (#100, ADR-0006)

export type Periodstatus = 'utkast' | 'granskad' | 'publicerad' | 'ersatt' | 'aterkallad'
export interface Partitillhorighet extends Versionerad {
  id: number
  /** Personen, under huvudnamnet. */
  ledamot: { id: number; namn: string }
  /** Partiförkortning, '-' för partilös. */
  parti: string
  fran: string
  /** null = tills vidare. */
  till: string | null
  motivering: string
  status: Periodstatus
  ersatter_id: number | null
  /** Satt när perioden bekräftades tillsammans med andra förslag (#100, del 2). */
  batch: number | null
  redaktor: string
  skapad: string
  granskad_av: string | null
  granskad: string | null
  publicerad_av: string | null
  publicerad: string | null
  aterkallad_av: string | null
  aterkallad: string | null
  aterkallelse: string | null
}
export interface NyPartitillhorighet {
  ledamot_id: number
  parti: string
  fran: string
  till: string | null
  motivering: string
}

const skrivPeriod = (url: string, metod: string, data?: unknown) =>
  skrivRattelse(url, metod, data) as unknown as Promise<Partitillhorighet>

export async function hamtaPartitillhorigheter(): Promise<Partitillhorighet[]> {
  const svar = await fetch('/api/partitillhorighet')
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const skapaPartitillhorighet = (p: NyPartitillhorighet) => skrivPeriod('/api/partitillhorighet', 'POST', p)
export const taBortPartitillhorighet = (id: number) => skrivRattelse(`/api/partitillhorighet/${id}`, 'DELETE')
export const granskaPartitillhorighet = (u: Visad) =>
  skrivPeriod(`/api/partitillhorighet/${u.id}/granskning`, 'POST', sedd(u))
export const publiceraPartitillhorighet = (u: Visad) =>
  skrivPeriod(`/api/partitillhorighet/${u.id}/publicering`, 'POST', sedd(u))
/** En ny version av en granskad eller publicerad period, som utkast. Den ersätter den gamla när den publiceras. */
export const nyVersionAvPartitillhorighet = (id: number, data: Partial<Omit<NyPartitillhorighet, 'ledamot_id'>>) =>
  skrivPeriod(`/api/partitillhorighet/${id}/versioner`, 'POST', data)
/** En utgivare återkallar en publicerad period direkt. Protokollen gäller igen. */
export const aterkallaPartitillhorighet = (u: Visad, motivering: string) =>
  skrivPeriod(`/api/partitillhorighet/${u.id}/aterkallelse`, 'POST', sedd(u, motivering))
// Ett utkast eller en granskad period som inte ska publiceras, till exempel en dubblett (#202).
export const kasseraPartitillhorighet = (u: Visad, motivering: string) =>
  skrivPeriod(`/api/partitillhorighet/${u.id}/kassering`, 'POST', sedd(u, motivering))

/** En föreslagen period ur närvarolistorna, med belägg (#100, del 2). */
export interface Periodforslag {
  parti: string
  fran: string
  till: string | null
  /** Antal sammanträden per angivet parti inom perioden. */
  antal_per_parti: Record<string, number>
  /** Sammanträden inom perioden där närvarolistan inte anger parti. */
  utan_parti: number
  forsta: string | null
  sista: string | null
  exempel: { id: number; datum: string; organ: Organ } | null
  /** Sammanträden inom perioden där protokollet anger ett annat parti. */
  krockar: { id: number; datum: string; organ: Organ; parti: string }[]
}
export interface Personforslag {
  ledamot: { id: number; namn: string }
  perioder: Periodforslag[]
}
export async function hamtaPeriodforslag(): Promise<Personforslag[]> {
  const svar = await fetch('/api/partitillhorighet/forslag')
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const skapaPeriodbatch = (data: {
  motivering: string
  perioder: (NyPartitillhorighet | Omit<NyPartitillhorighet, 'motivering'>)[]
}) => skrivRattelse('/api/partitillhorighet/batcher', 'POST', data) as unknown as Promise<Partitillhorighet[]>
/** Batchens perioder som utgivaren ser dem. Har någon ändrats nekas hela batchen (#330). */
const versioner = (perioder: Versionerad[]) => ({
  versioner: Object.fromEntries(perioder.map((p) => [p.id, p.versionsmarkor])),
})
export const granskaPeriodbatch = (batch: number, perioder: Versionerad[]) =>
  skrivRattelse(`/api/partitillhorighet/batcher/${batch}/granskning`, 'POST', versioner(perioder)) as unknown as Promise<Partitillhorighet[]>
export const publiceraPeriodbatch = (batch: number, perioder: Versionerad[]) =>
  skrivRattelse(`/api/partitillhorighet/batcher/${batch}/publicering`, 'POST', versioner(perioder)) as unknown as Promise<Partitillhorighet[]>

/** En krock: närvarolistan anger ett annat parti än personens fastställda partitillhörighet (#100, del 3). */
export interface Krock {
  sammantrade: { id: number; datum: string; organ: Organ }
  /** Namnet som i närvarolistan. */
  namn: string
  protokollet: string
  period: { id: number; parti: string; fran: string; till: string | null; status: Periodstatus }
}
/** En publicerad rättelse av partiet mot en publicerad period med ett annat parti (#328). Rättelsen gäller. */
export interface Rattelsekrock {
  sammantrade: { id: number; datum: string; organ: Organ }
  /** Namnet som i protokollet. */
  namn: string
  /** Voteringen som rättelsen gäller, null för närvarolistan. */
  paragraf: number | null
  votering: number | null
  rattelse: { id: number; parti: string | null }
  period: { id: number; parti: string; fran: string; till: string | null; status: Periodstatus }
}
export interface Personkrockar {
  ledamot: { id: number; namn: string }
  krockar: Krock[]
  /** Kan inte bekräftas: rättelsen eller perioden ändras eller återkallas i stället. */
  rattelser: Rattelsekrock[]
}
export interface Periodperson {
  ledamot: { id: number; namn: string }
  antal_sammantraden: number
  senast: string | null
  publicerade: Partitillhorighet[]
  /** Perioder som är utkast eller granskade. */
  vantande: number
  krockar: number
}
export const hamtaKrockar = () => hamta<Personkrockar[]>('/api/partitillhorighet/krockar')
export const hamtaPeriodpersoner = () => hamta<Periodperson[]>('/api/partitillhorighet/personer')
/** Bekräftar krockar som rättelser av partiet i närvarolistan, som utkast. */
export const bekraftaKrockar = (data: {
  felet_i: FeletI | null
  motivering: string
  krockar: { sammantrade_id: number; namn: string }[]
}) => skrivRattelse('/api/partitillhorighet/krockar/bekraftelser', 'POST', data) as unknown as Promise<Rattelse[]>

// Budget jämfört med utfall per budgetår (#83, kravspec 3.2): antagen budget ur årsplanen, reviderad budget och
// utfall ur årsredovisningen och helårsprognos ur delårsrapporten, per nämnd och för resultatet.
/** Ett belopp i mnkr med sidan i dokumentet det står i. */
export interface Sidbelopp {
  mnkr: number
  sida: number | null
}
export interface Budgetavvikelse {
  mnkr: number
  procent: number | null
}
export interface Avvikelsekontroll {
  angiven: number
  sida: number
  raknad: number
  differens: number
  stammer: boolean
}
export interface Uppfoljningsnamnd {
  organ: string
  antagen: Sidbelopp | null
  reviderad: Sidbelopp | null
  /** Reviderad minus antagen budget. */
  andring: Budgetavvikelse | null
  /** Helårsprognosen mot budgeten, som delårsrapporten anger den. Procent av budgeten. */
  prognosavvikelse: (Sidbelopp & { procent: number | null }) | null
  /** Nettokostnad. */
  utfall: Sidbelopp | null
  /** Budget minus nettokostnad. */
  avvikelse_reviderad: Budgetavvikelse | null
  avvikelse_antagen: Budgetavvikelse | null
  kontroll: Avvikelsekontroll | null
  /** Besluten under året som ändrade nämndens budget, med beloppet (#134). */
  revideringar: Budgetrevidering[]
  /** Skillnaden mellan antagen och reviderad budget som besluten inte förklarar. Null när den är 0 eller inte utredd. */
  ej_kopplat: number | null
  /** Dokumentens förklaringar till avvikelsen, som citat. */
  orsaker: Avvikelseorsak[]
}
/** Ett beslut om ändrad budget, hänvisat till behandlingen i protokollet. */
export interface Budgetbeslut {
  organ: string
  datum: string
  paragraf: number
  hittad: boolean
  sammantrade_id: number | null
  rubrik: string | null
}
export interface Budgetrevidering {
  beslut: Budgetbeslut
  mnkr: number
  /** Sidan i årsredovisningen när beloppet inte står i beslutet. */
  belopp_sida: number | null
}
export interface Avvikelseorsak {
  dokument: 'arsredovisning' | 'delarsrapport'
  sida: number
  text: string
}
export interface Uppfoljningsresultat {
  antagen: (Sidbelopp & { procent: number; beraknat: boolean }) | null
  reviderad: Sidbelopp | null
  prognos_budget: Sidbelopp | null
  prognos: Sidbelopp | null
  utfall: Sidbelopp | null
  /** Resultat minus budget. */
  avvikelse_reviderad: Budgetavvikelse | null
  avvikelse_antagen: Budgetavvikelse | null
  prognosavvikelse: Budgetavvikelse | null
  kontroll: Avvikelsekontroll | null
}
/** En rad i Investeringar och finansiering (#322). Det som dokumentet inte anger är null. */
export interface Finansieringsrad {
  id: 'investeringar' | 'nyupplaning' | 'laneskuld' | 'likvida_medel'
  titel: string
  budget: Sidbelopp | null
  prognos: Sidbelopp | null
  utfall: Sidbelopp | null
  /** Avvikelsen som dokumentet anger, med dokumentets tecken. */
  avvikelse: Sidbelopp | null
  kontroll: (Avvikelsekontroll & { tecken: 'budget minus utfall' | 'utfall minus budget' | null }) | null
  /** Utfallet mot SCB:s balansräkning. null för rader som SCB inte har. mnkr är null när SCB inte har året än. */
  scb: { matt: string; mnkr: number | null; differens: number | null; stammer: boolean | null } | null
}
/** Ett kort i Nyckeltal för året (#322), med hela serien ur Kolada eller SCB. */
export interface Arsnyckeltal {
  id: string
  /** Kortet på Ekonomisidan som kortet länkar till. */
  kort: string
  titel: string
  forklaring: string
  /** Kortet på Ekonomisidan visar måttet i varianten per invånare. */
  per_invanare: boolean
  nyckeltal: Nyckeltal
}
export interface Uppfoljningsdokument {
  titel: string
  url: string
  /** Var ett dokument som lagras i plattformen kommer ifrån, t.ex. begärt ur kommunens diarium. */
  kalla?: string
}
export interface Uppfoljning {
  id: number
  budgetar: number
  status: Budgetstatus
  filnamn: string
  dokument: { arsredovisning?: Uppfoljningsdokument; delarsrapport?: Uppfoljningsdokument }
  antagen: {
    id: number
    titel: string
    original: string
    behandling: { organ: string; datum: string; paragraf: number; hittad: boolean; sammantrade_id: number | null } | null
  } | null
  berakning: {
    namnder: Uppfoljningsnamnd[]
    utan_uppfoljning: { organ: string; antagen: Sidbelopp }[]
    resultat: Uppfoljningsresultat
    /** Om revideringarna under året är utredda. Annars visas de inte. */
    revideringar_utredda: boolean
    /** Citat om nämnderna i stort. */
    orsaker: Avvikelseorsak[]
    /** Investeringar och finansiering (#322). null när de inte är avlästa för året. */
    finansiering: { rader: Finansieringsrad[] } | null
  }
  /** Nyckeltal för året ur Kolada och SCB (#322). */
  nyckeltal: Arsnyckeltal[]
  publicerad: string | null
  andring: { motivering: string; tidigare: number; publicerad: string | null } | null
  aterkallad?: boolean
}
export interface Uppfoljningsutkast extends Versionerad, Omit<Uppfoljning, 'aterkallad'> {
  redaktorer: string[]
  granskad_av: string | null
  publicerad_av: string | null
  andrad: string
  aterkallelse: string | null
  aterkallad_av: string | null
  /** När den återkallades eller kasserades. En kasserad uppföljning har aldrig publicerats. */
  aterkallad: string | null
}

export const hamtaUppfoljningsar = () => hamta<{ budgetar: number; publicerad: boolean }[]>('/api/budget-och-utfall')
/** Den publicerade uppföljningen, eller {budgetar, aterkallad: true} när den är återkallad. */
export const hamtaUppfoljning = (ar: number) =>
  hamtaEllerSaknas<Uppfoljning | { budgetar: number; aterkallad: true }>(`/api/budget-och-utfall/${ar}`)
export async function hamtaUppfoljningsutkast(status?: Budgetstatus): Promise<Uppfoljningsutkast[]> {
  const svar = await fetch(`/api/uppfoljning${status ? `?status=${status}` : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const granskaUppfoljning = (u: Visad) =>
  skrivRattelse(`/api/uppfoljning/${u.id}/granskning`, 'POST', sedd(u)) as unknown as Promise<Uppfoljningsutkast>
export const publiceraUppfoljning = (u: Visad) =>
  skrivRattelse(`/api/uppfoljning/${u.id}/publicering`, 'POST', sedd(u)) as unknown as Promise<Uppfoljningsutkast>
export const aterkallaUppfoljning = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/uppfoljning/${u.id}/aterkallelse`, 'POST', sedd(u, motivering)) as unknown as Promise<Uppfoljningsutkast>
/** En utgivare kasserar ett utkast eller en granskad uppföljning som inte ska publiceras, till exempel fel fil (#207). */
export const kasseraUppfoljning = (u: Visad, motivering: string) =>
  skrivRattelse(`/api/uppfoljning/${u.id}/kassering`, 'POST', sedd(u, motivering)) as unknown as Promise<Uppfoljningsutkast>

// Sammansättning: kön och ålder bland kandidater, valda och tjänstgörande (#65)

export interface Sammansattningsmatt {
  antal: number
  kvinnor: number
  man: number
  kon_saknas: number
  andel_kvinnor: number | null
  andel_man: number | null
  andel_kon_saknas: number | null
  medelalder: number | null
  aldersgrupper: Record<string, number>
}

export interface Sammansattningskalla {
  titel: string
  url: string | null
  stampel: string | null
  hamtad: string | null
}

export interface Sammansattningsled {
  totalt: Sammansattningsmatt
  per_parti: (Sammansattningsmatt & { parti: string })[]
  kallor: (Sammansattningskalla | null)[]
  /** Tjänstgörande: antal personer och sammanträden bakom tjänstgöringarna. */
  personer?: number
  sammantraden?: number
}

export interface Sammansattning {
  period: { ar: number; namn: string; fran: string; till: string; valdag: string }
  organ: Organ
  perioder: { ar: number; namn: string }[]
  organlista: Organ[]
  kandidater: { alla: Sammansattningsled; topp: Sammansattningsled | null } | null
  valda: {
    vid_start: Sammansattningsled | null
    med_eftertradare: Sammansattningsled | null
    enligt_protokollen?: Sammansattningsled | null
  } | null
  tjanstgorande: Sammansattningsled | null
  referens: {
    valar: number
    antal: number
    andel_kvinnor: number
    andel_man: number
    aldersgrupper: Record<string, number>
    kallor: (Sammansattningskalla | null)[]
  } | null
  aldersgrupper: string[]
  konstext: string
}

export const hamtaSammansattning = (period: string, organ: string) =>
  hamta<Sammansattning>(
    `/api/sammansattning?${new URLSearchParams({ ...(period ? { period } : {}), ...(organ ? { organ } : {}) })}`,
  )

export type Valkopplingsstatus = 'automatisk' | 'forslag' | 'bekraftad' | 'avvisad'

export interface Valkoppling {
  id: number
  status: Valkopplingsstatus
  skal: string
  beslutad_av: string | null
  beslutad: string | null
  ledamot: { id: number; namn: string }
  val: {
    valar: number
    kandidatnummer: number
    namn: string | null
    parti: string | null
    kon: 'K' | 'M' | null
    alder: number | null
    vald: boolean
    ersattare: boolean
    ordning: number | null
  }
}

export type Personuppgiftsstatus = 'utkast' | 'granskad' | 'publicerad' | 'aterkallad'

export interface Personuppgift extends Versionerad {
  id: number
  ledamot: { id: number; namn: string }
  kon: 'K' | 'M' | null
  fodelsear: number | null
  kalla: string
  status: Personuppgiftsstatus
  redaktor: string
  granskad_av: string | null
  publicerad_av: string | null
  publicerad: string | null
  aterkallelse: string | null
  aterkallad_av: string | null
  aterkallad: string | null
}

export interface Sammansattningsperson {
  id: number
  namn: string
  kon: 'K' | 'M' | null
  alder: number | null
  kalla: 'valmyndigheten' | 'redaktionen' | null
  kopplingar: Valkoppling[]
  vantande_uppgifter: Personuppgift[]
}

async function skrivSammansattning<T>(url: string, metod = 'POST', data?: unknown): Promise<T> {
  const svar = await fetch(url, {
    method: metod,
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw await svarsfel(svar)
  return svar.status === 204 ? (null as T) : svar.json()
}

export const hamtaValkopplingar = (status: Valkopplingsstatus = 'forslag') =>
  hamta<Valkoppling[]>(`/api/sammansattning/kopplingar?status=${status}`)
export const bekraftaValkoppling = (id: number) =>
  skrivSammansattning<Valkoppling>(`/api/sammansattning/kopplingar/${id}/bekraftelse`)
export const avvisaValkoppling = (id: number) =>
  skrivSammansattning<Valkoppling>(`/api/sammansattning/kopplingar/${id}/avvisning`)
export const hamtaSammansattningspersoner = () => hamta<Sammansattningsperson[]>('/api/sammansattning/personer')
export const hamtaPersonuppgifter = () => hamta<Personuppgift[]>('/api/sammansattning/uppgifter')
export const skapaPersonuppgift = (u: { ledamot_id: number; kon: string | null; fodelsear: number | null; kalla: string }) =>
  skrivSammansattning<Personuppgift>('/api/sammansattning/uppgifter', 'POST', u)
export const taBortPersonuppgift = (id: number) =>
  skrivSammansattning<null>(`/api/sammansattning/uppgifter/${id}`, 'DELETE')
export const granskaPersonuppgift = (u: Visad) =>
  skrivSammansattning<Personuppgift>(`/api/sammansattning/uppgifter/${u.id}/granskning`, 'POST', sedd(u))
export const publiceraPersonuppgift = (u: Visad) =>
  skrivSammansattning<Personuppgift>(`/api/sammansattning/uppgifter/${u.id}/publicering`, 'POST', sedd(u))
/** En utgivare kasserar ett utkast eller en granskad uppgift som inte ska publiceras (#205). */
export const kasseraPersonuppgift = (u: Visad, motivering: string) =>
  skrivSammansattning<Personuppgift>(`/api/sammansattning/uppgifter/${u.id}/kassering`, 'POST', sedd(u, motivering))

// Rankningar (#66): externa aktörers jämförelser av kommunerna, t.ex. företagsklimat och miljöbästa kommun.

export interface Rankningssammanfattning {
  ar: number
  placering: number
  antal: number | null
  poang: number | null
  max_poang: number | null
  foregaende: { ar: number; placering: number } | null
  /** Skillnaden i placeringens nummer mot året före (negativ = närmare plats 1). */
  andring: number | null
  /** Metoden byttes mellan föregående år och det senaste, så placeringarna går inte att jämföra (#177). */
  metodbyte: boolean
}

export interface Rankningsinfo {
  id: string
  titel: string
  avsandare: string
  avsandartyp: string
  beskrivning: string
  url: string
  metod_url: string
  villkor: string
  senaste: Rankningssammanfattning | null
}

export interface Metodbyte {
  ar: number
  beskrivning: string
}

export interface Rankningsdelmatt {
  id: string
  namn: string
  grupp: string
  enhet: string
  ar: number
  varde: number | null
  svar: string | null
  riksvarde: number | null
  placering: number | null
  foregaende: { ar: number; varde: number | null; svar: string | null; placering: number | null } | null
}

export interface Rankningssida extends Rankningsinfo {
  datakalla: { id: string; titel: string; url: string }
  metodbyten: Metodbyte[]
  kommuner: { kommun: string; punkter: { ar: number; placering: number; antal: number | null; poang: number | null }[] }[]
  delmatt: Rankningsdelmatt[]
  hamtad: string | null
  kallor: string[]
}

export const hamtaRankningar = () => hamta<Rankningsinfo[]>('/api/rankningar')
export const hamtaRankning = (id: string) => hamtaEllerSaknas<Rankningssida>(`/api/rankningar/${encodeURIComponent(id)}`)

async function metodbytessvar(svar: Response): Promise<Metodbyte[]> {
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

/** Redaktören registrerar ett metodbyte (år och vad som ändrades). Linjen i diagrammet bryts där. */
export async function registreraMetodbyte(rankning: string, ar: number, beskrivning: string): Promise<Metodbyte[]> {
  return metodbytessvar(
    await fetch(`/api/rankningar/${encodeURIComponent(rankning)}/metodbyten`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ar, beskrivning }),
    }),
  )
}

export async function taBortMetodbyte(rankning: string, ar: number): Promise<Metodbyte[]> {
  return metodbytessvar(
    await fetch(`/api/rankningar/${encodeURIComponent(rankning)}/metodbyten/${ar}`, { method: 'DELETE' }),
  )
}

// Sökning (#142): fulltext i behandlingar, protokollsidor, budgetförslag, ärenden, ledamöter och kallelsepunkter.

export type Soktyp =
  | 'behandling'
  | 'protokollsida'
  | 'budgetforslag'
  | 'arende'
  | 'ledamot'
  | 'kallelsepunkt'
  | 'styrande_dokument'
  | 'revision'
export type Sokmarkering =
  | 'automatiskt_tolkad'
  | 'ocr'
  | 'rattad'
  | 'felaktigheter'
  | 'diarienummer_ur_kallelsen'
export type Soksortering = 'relevans' | 'datum'

export interface Soktraff {
  typ: Soktyp
  rubrik: string
  undertitel: string | null
  organ: Organ | null
  datum: string | null
  ar: number | null
  lank: string
  dokument: string | null
  sida: number | null
  markeringar: Sokmarkering[]
  /** Behandlingens eller ärendets märkningar (#162). Tom för andra träffar. */
  markningar: Markning[]
  utdrag: { text: string; markerad: boolean }[]
  /** Träffen kommer bara från vektorsökningen (#69): den innehåller inte sökorden. */
  betydelse: boolean
  sammantrade_id: number | null
  felaktigheter: number
}

export interface Soksvar {
  antal: number
  per_typ: { typ: Soktyp; namn: string; antal: number }[]
  sida: number
  sidstorlek: number
  ar_i_index: number[]
  traffar: Soktraff[]
}

export interface Sokfilter {
  q: string
  organ?: string
  ar?: string
  typ?: Soktyp
  sortering?: Soksortering
  sida?: number
  /** Bara behandlingar och ärenden med märkningen (#162). Söktexten får då vara tom. */
  markning?: Markningsid
}

export class ForManga extends Error {}

export async function sok(f: Sokfilter): Promise<Soksvar> {
  const p = new URLSearchParams({ q: f.q })
  if (f.organ) p.set('organ', f.organ)
  if (f.ar) p.set('ar', f.ar)
  if (f.typ) p.set('typ', f.typ)
  if (f.sortering && f.sortering !== 'relevans') p.set('sortering', f.sortering)
  if (f.sida && f.sida > 1) p.set('sida', String(f.sida))
  if (f.markning) p.set('markning', f.markning)
  const svar = await fetch(`/api/sok?${p}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 429) throw new ForManga('För många sökningar på kort tid. Vänta en stund och försök igen.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

// Styrande dokument (#63)

export type Giltighetsstatus = 'gallande' | 'utganget' | 'borttaget'

export interface Giltighet {
  status: Giltighetsstatus
  /** Varifrån giltigheten kommer. null: dokumentet anger ingen giltighetstid, eller det är borttaget. */
  kalla: 'dokumentinformationen' | 'titeln' | null
  till: string | null
  borttagen?: string
  text: string
}

export interface Faststallt {
  /** "Fastställd/upprättad av" som det står i dokumentet. */
  text: string | null
  organ: Organ | null
  datum: string | null
}

export interface Styrdokumentrad {
  id: number
  /** Dokumentets id på kommunens sida (18.…). */
  sitevision_id: string
  titel: string
  kategorier: string[]
  faststallt: Faststallt
  giltighet: Giltighet
  /** Antal publicerade motstridigheter (#151). Saknas på dokumentsidan, som har listan. */
  motstridigheter?: number
  /** Antal publicerade processer som dokumentet ingår i (#152). Saknas på dokumentsidan, som har listan. */
  processer?: number
}

export interface Styrdokumentkalla {
  titel: string
  url: string
  kontrollerad: string | null
}

export interface Styrdokumentlista {
  dokument: Styrdokumentrad[]
  kategorier: string[]
  kalla: Styrdokumentkalla
}

export type Dokumentinformationsfalt =
  | 'dokumentnamn'
  | 'dokumenttyp'
  | 'faststalld_av'
  | 'datum'
  | 'diarienummer'
  | 'dokumentansvarig'
  | 'version'
  | 'senast_reviderad'
  | 'giltig_tom'
  | 'dokumentinformation'
  | 'galler_for'
  | 'annan_information'

export interface Styrdokumentversion {
  version: number
  hamtad: string
  ersatt: string | null
  kommunens_url: string
  kopia: string
  storlek: number
  sidor: number
  ocr: boolean
  textfel: string | null
}

export interface Styrdokument extends Omit<Styrdokumentrad, 'motstridigheter' | 'processer'> {
  filnamn: string
  url: string
  borttagen: string | null
  forst_sedd: string
  senast_sedd: string
  dokumentinformation: { ruta: boolean } & Record<Dokumentinformationsfalt, string | null>
  galler_fran: string | null
  beslut: { sammantrade_id: number; paragraf: number; rubrik: string; organ: Organ; datum: string; grund: string }[]
  versioner: Styrdokumentversion[]
  kalla: Styrdokumentkalla
  motstridigheter: Motstridighet[]
  /** De publicerade processerna som dokumentet ingår i, med antalet steg ur dokumentet. */
  processer: { id: number; namn: string; steg: number }[]
}

export const hamtaStyrandeDokument = () => hamta<Styrdokumentlista>('/api/styrande-dokument')
export const hamtaStyrdokument = (id: number) => hamtaEllerSaknas<Styrdokument>(`/api/styrande-dokument/${id}`)

// Detaljplaner och planprogram (#237)

export type Plantyp = 'detaljplan' | 'planprogram'
export type Skedesid = 'samrad' | 'granskning' | 'antagande' | 'overklagad' | 'laga_kraft'

export interface Planskede {
  skede: Skedesid
  namn: string
  /** Datumet för skedet som det står på kommunens sida. */
  datum: string | null
}

export interface Planrad {
  id: number
  /** Planens namn i kommunens meny. */
  namn: string
  /** Rubriken på plansidan. */
  rubrik: string | null
  typ: Plantyp | null
  /** null: skedet gick inte att läsa säkert, se avvikelser. */
  skede: Planskede | null
  /** När skedet inte gick att läsa nu: det senast lästa skedet. */
  senast_kanda_skede: (Planskede & { sedd: string }) | null
  avvikelser: string[]
  under_framtagande: boolean
  /** När planen försvann ur kommunens lista. */
  inte_under_framtagande: string | null
  kommunens_url: string
}

export interface Detaljplankalla {
  titel: string
  url: string
  kontrollerad: string | null
}

export interface Planlista {
  planer: Planrad[]
  kalla: Detaljplankalla
}

export interface Plandokument {
  id: number
  titel: string
  /** Rubriken som länken står under på kommunens sida, t.ex. Samrådshandling. */
  grupp: string | null
  kommunens_url: string
  /** Plattformens kopia, när filen har hämtats. */
  kopia: string | null
  storlek: number | null
  /** När länken försvann från kommunens sida. */
  borttagen: string | null
}

export interface Plan extends Planrad {
  /** Skedena som sidan har rubriker för, med texten under rubriken. */
  skeden: (Planskede & { rubrik: string; text: string })[]
  diarienummer: string[]
  sidan_uppdaterad: string | null
  forst_sedd: string
  senast_last: string | null
  /** Skedena som plattformen har läst, äldst först. */
  historik: (Planskede & { sedd: string })[]
  dokument: Plandokument[]
  /** Behandlingar som en redaktör har kopplat till planen. */
  behandlingar: (Behandlingsref & { grund: Plankopplingsgrund; underlag: string })[]
  kalla: Detaljplankalla
}

export type Plankopplingsgrund = 'diarienummer' | 'namn' | 'fastighetsbeteckning'

export interface Plankoppling extends Objektkoppling {
  grund: Plankopplingsgrund
  plan: { id: number; namn: string; typ: Plantyp | null }
}

export const hamtaDetaljplaner = () => hamta<Planlista>('/api/detaljplaner')
export const hamtaDetaljplan = (id: number) => hamtaEllerSaknas<Plan>(`/api/detaljplaner/${id}`)

export async function hamtaPlankopplingar(
  status: Exclude<Kopplingsstatus, 'automatisk'> = 'forslag',
  mina = false,
): Promise<Plankoppling[]> {
  const svar = await fetch(`/api/detaljplaner/kopplingar?status=${status}${mina ? '&mina=true' : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

/** Bekräftar eller avvisar ett förslag, eller ändrar ett tidigare beslut (då med motivering). */
export async function beslutaPlankoppling(
  id: number,
  status: Exclude<Kopplingsstatus, 'automatisk'>,
  motivering?: string,
): Promise<Plankoppling> {
  const svar = await fetch(`/api/detaljplaner/kopplingar/${id}/beslut`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, motivering }),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

// Revision (#337): revisionens granskningar och nämndernas svar i protokollen

export type Granskningstyp =
  | 'fordjupad'
  | 'uppfoljande'
  | 'grundlaggande'
  | 'delarsrapport'
  | 'bokslut'
  | 'revisionsberattelse'
  | 'forstudie'

export interface Revisionsorgan extends Organ {
  /** false: plattformen läser inte organets protokoll, till exempel arbetslivsnämndens. */
  protokoll: boolean
}

export interface Granskningsrad {
  id: number
  titel: string
  /** Årsrubriken på kommunens sida, eller året för det första svaret när rapporten saknas. */
  ar: number
  /** null: titeln visar inte vilken typ det är, se avvikelser. */
  typ: Granskningstyp | null
  typnamn: string | null
  publicerad: string | null
  /** false: protokollen har ett svar, men rapporten finns inte på kommunens sida. */
  har_rapport: boolean
  /** granskas: redaktionen har inte tagit ställning till ett möjligt svar än. */
  organ: (Revisionsorgan & { granskas: boolean })[]
  /** Behandlingarna som en redaktör har bekräftat som svar, äldst först. */
  svar: Behandlingsref[]
  rapportdatum: string | null
  sista_svarsdag: string | null
  utford_av: string | null
  har_foljebrev: boolean
  avvikelser: string[]
  /** Ur den publicerade analysen: antalet rekommendationer och de uppföljningsstatusar som finns. null utan analys. */
  uppfoljning: { rekommendationer: number; statusar: { id: Rekommendationsstatus; namn: string }[] } | null
}

export type Rekommendationsstatus = 'beslutad' | 'paborjad' | 'genomford' | 'ej_genomford' | 'ingen_uppgift'

/** Ett ordagrant citat ur rapporten. `lank` går till sidan i plattformens kopia. */
export interface Rapportcitat {
  text: string
  sida: number
  lank: string
}

/** Ett organs svar på en rekommendation, eller en uppgift om en åtgärd (status). */
export interface Revisionsuppgift {
  status: Rekommendationsstatus | null
  statusnamn?: string
  datum: string
  citat: string
  kalla: {
    typ: 'rapport' | 'svar' | 'protokoll' | 'handlingar'
    sida: number
    /** null: handlingarna finns inte kvar på kommunens sida. */
    lank: string | null
    titel: string | null
    granskning_id: number | null
    sammantrade: { id: number; datum: string; organ: Revisionsorgan } | null
    /** Paragrafen där organet svarade, enligt redaktionen. */
    paragraf: number | null
  }
}

/** Bedömningen, rekommendationerna och uppföljningen, inlästa av skillen harnosandskollen-revision. */
export interface Revisionsanalys {
  id: number
  publicerad: string | null
  dokument_andrat: string | null
  syfte: Rapportcitat
  bedomning: Rapportcitat
  sammanfattning: string | null
  /** Granskningarna som en uppföljande granskning följer upp. */
  tidigare: { id: number; titel: string; ar: number }[]
  rekommendationer: (Rapportcitat & {
    id: number
    riktad_till: string
    organ: {
      organ: Revisionsorgan
      status: Rekommendationsstatus
      statusnamn: string
      svar: Revisionsuppgift[]
      /** En lista per åtgärd, med uppgifterna i tidsordning. Den sista gäller. */
      atgarder: Revisionsuppgift[][]
    }[]
  })[]
}

export interface Redaktionsanalys extends Revisionsanalys {
  versionsmarkor: string
  granskning: Granskningsstatus | 'ersatt'
  om: { id: number; titel: string; ar: number; typnamn: string | null }
  redaktorer: string[]
  skapad: string
  granskad_av: string | null
  publicerad_av: string | null
  avvisning: string | null
  aterkallelse: string | null
}

export interface Granskningslista {
  granskningar: Granskningsrad[]
  kalla: Detaljplankalla
}

export interface Revisionsdokument {
  id: number
  titel: string
  kommunens_url: string
  /** Organet som svarar. null för rapporten. */
  organ: Revisionsorgan | null
  publicerad: string | null
  /** När filen försvann från kommunens sida. */
  borttagen: string | null
  /** Den senaste versionen först. */
  versioner: {
    version: number
    kopia: string
    storlek: number
    sidor: number
    publicerad: string | null
    hamtad: string
    ersatt: string | null
  }[]
}

export interface Revisionsgranskning extends Granskningsrad {
  svar: (Behandlingsref & { inledning: string | null; att_satser: string[] })[]
  rapport: Revisionsdokument | null
  /** Svaren som nämnderna har publicerat på kommunens sida. */
  publicerade_svar: Revisionsdokument[]
  kalla: Detaljplankalla
  /** Den publicerade analysen, om den finns. */
  analys: Revisionsanalys | null
  /** De uppföljande granskningarna, med revisionens egen bedömning av vad som har hänt. */
  foljs_upp_av: { id: number; titel: string; ar: number; bedomning: Rapportcitat }[]
}

export interface Revisionskoppling extends Objektkoppling {
  grund: 'rubrik' | 'beslut'
  granskning: {
    id: number
    titel: string
    typ: Granskningstyp | null
    typnamn: string | null
    ar: number
    har_rapport: boolean
  }
}

export const hamtaGranskningar = () => hamta<Granskningslista>('/api/revision')
export const hamtaGranskning = (id: number) => hamtaEllerSaknas<Revisionsgranskning>(`/api/revision/${id}`)

export const hamtaRevisionsanalyser = () =>
  hamta<{ analyser: Redaktionsanalys[]; andrade: Redaktionsanalys[] }>('/api/revision/analyser')
export const granskaRevisionsanalys = (u: Visad) =>
  skrivSammansattning<Redaktionsanalys>(`/api/revision/analyser/${u.id}/granskning`, 'POST', sedd(u))
export const publiceraRevisionsanalys = (u: Visad) =>
  skrivSammansattning<Redaktionsanalys>(`/api/revision/analyser/${u.id}/publicering`, 'POST', sedd(u))
export const avvisaRevisionsanalys = (u: Visad, motivering: string) =>
  skrivSammansattning<Redaktionsanalys>(`/api/revision/analyser/${u.id}/avvisning`, 'POST', sedd(u, motivering))
export const aterkallaRevisionsanalys = (u: Visad, motivering: string) =>
  skrivSammansattning<Redaktionsanalys>(`/api/revision/analyser/${u.id}/aterkallelse`, 'POST', sedd(u, motivering))
export const taStallningTillRevisionsanalys = (id: number) =>
  skrivSammansattning<Redaktionsanalys>(`/api/revision/analyser/${id}/stallning`)

export async function hamtaRevisionskopplingar(
  status: Exclude<Kopplingsstatus, 'automatisk'> = 'forslag',
  mina = false,
): Promise<Revisionskoppling[]> {
  const svar = await fetch(`/api/revision/kopplingar?status=${status}${mina ? '&mina=true' : ''}`)
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}

/** Bekräftar eller avvisar ett förslag, eller ändrar ett tidigare beslut (då med motivering). */
export async function beslutaRevisionskoppling(
  id: number,
  status: Exclude<Kopplingsstatus, 'automatisk'>,
  motivering?: string,
): Promise<Revisionskoppling> {
  const svar = await fetch(`/api/revision/kopplingar/${id}/beslut`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, motivering }),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör.')
  if (!svar.ok) throw new Error((await svar.json().catch(() => null))?.detail ?? `API-fel ${svar.status}`)
  return svar.json()
}

// Motstridigheter i styrande dokument (#151)

export type Motstridighetstyp = 'motsagelse' | 'felaktig_hanvisning' | 'flera_versioner'
export type Motstridighetsstatus = 'ny' | 'anmald' | 'atgardad'
export type Granskningsstatus = 'utkast' | 'granskad' | 'publicerad' | 'avvisad' | 'aterkallad'

/** Ett citerat ställe i ett styrande dokument, i den version det kommer från. */
export interface Stalle {
  dokument_id: number
  titel: string | null
  version: number
  sida: number
  paragraf?: string | null
  text?: string
  /** Dokumentsidan. */
  lank: string
  /** Sidan i plattformens kopia av versionen. */
  kopia: string
}

export interface Motstridighet {
  /** Finns i listorna som en utgivare arbetar med (#330). */
  versionsmarkor?: string
  id: number
  typ: Motstridighetstyp
  typnamn: string
  forklaring: string
  citat: Stalle[]
  /** Felaktig hänvisning: uppgiften om det som finns, med källa. */
  uppgift: (Stalle & { citat?: string }) | null
  dokument: { id: number; titel: string | null; version: number | null }[]
  kalla: 'insamling' | 'skill'
  /** Insamlingens grund för en kandidat, t.ex. "samma diarienummer". */
  grund: string | null
  status: Motstridighetsstatus
  statusnamn: string
  statusdatum: string | null
  anteckning: string | null
  /** Ett berört dokument har fått en ny version, och ingen redaktör har tagit ställning. */
  dokument_andrat: string | null
  publicerad: string | null
  // Redaktionens fält.
  granskning?: Granskningsstatus
  redaktorer?: string[]
  skapad?: string
  granskad_av?: string | null
  publicerad_av?: string | null
  avvisning?: string | null
  aterkallelse?: string | null
}

export interface Motstridigheter {
  typer: { id: Motstridighetstyp; namn: string; antal: number }[]
  statusar: { id: Motstridighetsstatus; namn: string; antal: number }[]
  motstridigheter: Motstridighet[]
}

export interface Motstridighetsforslag {
  forslag: Motstridighet[]
  andrade: Motstridighet[]
  typer: { id: Motstridighetstyp; namn: string }[]
  dokument: { id: number; titel: string | null }[]
}

function parametrar(filter: Record<string, string | undefined>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(filter)) if (v) p.set(k, v)
  const q = p.toString()
  return q ? `?${q}` : ''
}

export const hamtaMotstridigheter = (filter: { typ?: string; status?: string } = {}) =>
  hamta<Motstridigheter>(`/api/motstridigheter${parametrar(filter)}`)
export const hamtaMotstridighetsforslag = (filter: { granskning?: string; typ?: string; dokument?: string } = {}) =>
  hamta<Motstridighetsforslag>(`/api/motstridigheter/forslag${parametrar(filter)}`)
export const granskaMotstridighet = (u: Visad) =>
  skrivSammansattning<Motstridighet>(`/api/motstridigheter/${u.id}/granskning`, 'POST', sedd(u))
export const publiceraMotstridighet = (u: Visad) =>
  skrivSammansattning<Motstridighet>(`/api/motstridigheter/${u.id}/publicering`, 'POST', sedd(u))
export const avvisaMotstridighet = (u: Visad, motivering: string) =>
  skrivSammansattning<Motstridighet>(`/api/motstridigheter/${u.id}/avvisning`, 'POST', sedd(u, motivering))
export const aterkallaMotstridighet = (u: Visad, motivering: string) =>
  skrivSammansattning<Motstridighet>(`/api/motstridigheter/${u.id}/aterkallelse`, 'POST', sedd(u, motivering))
export const sattMotstridighetsstatus = (id: number, status: Motstridighetsstatus, datum: string, anteckning: string) =>
  skrivSammansattning<Motstridighet>(`/api/motstridigheter/${id}/status`, 'POST', {
    status,
    datum: datum || null,
    anteckning,
  })
export const taStallningTillMotstridighet = (id: number) =>
  skrivSammansattning<Motstridighet>(`/api/motstridigheter/${id}/stallning`)

// Processer ur reglementen och delegationsordningar (#152)

export interface Overgang {
  /** Stegets id. */
  till: number
  villkor: string | null
}

export interface Processteg {
  id: number
  ordning: number
  /** Kort namn som bestämmer stegets bana i processdiagrammet (#158). Saknas för steg inlästa före #158. */
  aktor: string | null
  /** Stegen som följer. Tom lista: steget avslutar processen. Flera: ett vägval, med villkor. */
  overgangar: Overgang[]
  vem: string
  vad: string
  /** När, eller inom vilken tidsfrist, om dokumentet anger det. */
  nar: string | null
  kalla: Stalle & { paragraf: string; text: string }
  /** Dokumentet har fått en ny version, och ingen redaktör har tagit ställning. */
  dokument_andrat: string | null
  /** Publicerade motstridigheter som citerar stället steget bygger på. */
  motstridigheter: Motstridighet[]
}

export interface Process {
  /** Finns i listorna som en utgivare arbetar med (#330). */
  versionsmarkor?: string
  id: number
  namn: string
  beskrivning: string | null
  ordning: number
  publicerad: string | null
  steg: Processteg[]
  dokument: { id: number; titel: string | null }[]
  dokument_andrat: boolean
  // Redaktionens fält.
  granskning?: Granskningsstatus
  redaktorer?: string[]
  skapad?: string
  skapad_av?: string | null
  steg_inlasta?: string | null
  granskad_av?: string | null
  publicerad_av?: string | null
  avvisning?: string | null
  aterkallelse?: string | null
}

export const hamtaProcesser = () => hamta<{ processer: Process[] }>('/api/processer')
export const hamtaProcess = (id: number) => hamtaEllerSaknas<Process>(`/api/processer/${id}`)
export const hamtaProcesserForRedaktionen = () =>
  hamta<{ processer: Process[]; andrade: Process[] }>('/api/processer/redaktion')
export const laggTillProcess = (namn: string, beskrivning: string) =>
  skrivSammansattning<Process>('/api/processer', 'POST', { namn, beskrivning })
export const granskaProcess = (u: Visad) =>
  skrivSammansattning<Process>(`/api/processer/${u.id}/granskning`, 'POST', sedd(u))
export const publiceraProcess = (u: Visad) =>
  skrivSammansattning<Process>(`/api/processer/${u.id}/publicering`, 'POST', sedd(u))
export const avvisaProcess = (u: Visad, motivering: string) =>
  skrivSammansattning<Process>(`/api/processer/${u.id}/avvisning`, 'POST', sedd(u, motivering))
export const aterkallaProcess = (u: Visad, motivering: string) =>
  skrivSammansattning<Process>(`/api/processer/${u.id}/aterkallelse`, 'POST', sedd(u, motivering))
export const taStallningTillProcessteg = (id: number, steg: number) =>
  skrivSammansattning<Process>(`/api/processer/${id}/steg/${steg}/stallning`)

// Topplistor per år eller mandatperiod (#163)

/** En behandling som räknats i en topplista. */
export interface Topplistebehandling {
  sammantrade: Kortsammantrade
  paragraf: number
  rubrik: string
}

interface Topplisterad {
  plats: number
  behandlingar: Topplistebehandling[]
}

export interface Arenderad extends Topplisterad {
  arende_id: number
  rubrik: string
}

export interface Personrad extends Topplisterad {
  person_id: number
  namn: string
  parti: string | null
  antal: number
}

export interface Partirad {
  /** null: partiet framgår inte av protokollet. */
  parti: string | null
  antal: number
  mandat: number | null
  per_mandat: number | null
  behandlingar: Topplistebehandling[]
}

export interface Topplista<T> {
  rader: T[]
  /** Antal rader innan listan kortades till de tio första. */
  totalt: number
}

export interface Topplistor {
  /** Organen som inte räknas in i alla organ, tom när ett organ är valt (#355). */
  utanfor: Organ[]
  urval: { ar: number | null; period: number | null; namn: string; fran: string; till: string }
  val: { ar: number[]; perioder: { valar: number; namn: string }[] }
  idag: string
  mandat: { valar: number; period: string; totalt: number; per_parti: Record<string, number> } | null
  underlag: {
    sammantraden: number
    ej_tolkade: Kortsammantrade[]
    paragrafprotokoll: Kortsammantrade[]
    utan_datum: number
    /** Paragrafer i protokollens ärendelistor som inte kunde läsas och därför inte räknas (#358). */
    olasta_paragrafer: number
  }
  listor: {
    langsta_beredning: Topplista<Arenderad & { dagar: number; fran: string; till: string }>
    langst_pagaende: Topplista<Arenderad & { dagar: number; fran: string; status: string }>
    reservationer_per_parti: Topplista<Partirad>
    reservationer_per_ledamot: Topplista<Personrad>
    motioner_per_parti: Topplista<Partirad>
    langsta_ledtid_motioner: Topplista<
      Arenderad & { dagar: number; vackt: string; besvarad: string; utfall: Motionsutfall | null }
    >
    jamnaste_voteringar: Topplista<{
      plats: number
      behandling: Topplistebehandling
      votering: number
      antal_voteringar: number
      ja: number
      nej: number
      skillnad: number
      /** Skillnaden i procent av ja- och nejrösterna. */
      skillnad_procent: number
      ja_forslag: string | null
      nej_forslag: string | null
    }>
    yrkanden_per_ledamot: Topplista<Personrad>
  }
}

/** ar är ett år, eller "mandatperiod" med periodens valår. Utan ar väljs det senaste året. */
export function hamtaTopplistor(ar?: string, period?: string): Promise<Topplistor> {
  const p = new URLSearchParams()
  if (ar) p.set('ar', ar)
  if (period) p.set('period', period)
  return hamta<Topplistor>(`/api/topplistor?${p}`)
}

// Nyheter från kommunen (#238): kommunens RSS-flöde Kommun & styrning, nyast först.

export interface Nyhet {
  id: number
  titel: string
  /** pubDate i flödet. */
  publicerad: string
  /** När kommunen senast ändrade nyheten efter publiceringen (#271), annars null. */
  andrad: string | null
  /** Kommunens korta beskrivning, utan HTML. */
  beskrivning: string | null
  url: string
}

export interface Nyhetslista {
  nyheter: Nyhet[]
  totalt: number
  kalla: { titel: string; url: string; kontrollerad: string | null }
}

export const hamtaNyheter = (antal?: number) =>
  hamta<Nyhetslista>(`/api/nyheter${antal ? `?antal=${antal}` : ''}`)

// Länkar till tidningsartiklar (#238): en redaktör lägger till, en annan person med rollen utgivare granskar och
// publicerar (ADR-0002). Läsaren ser bara de publicerade.

export type Artikellankstatus = 'utkast' | 'granskad' | 'publicerad' | 'aterkallad'

export interface NyArtikellank {
  sammantrade_id: number
  /** null: länken gäller hela sammanträdet. */
  paragraf: number | null
  url: string
  titel: string
  /** Tidningen, till exempel Tidningen Ångermanland. */
  kalla: string
  /** Artikelns datum, ÅÅÅÅ-MM-DD. */
  datum: string
}

export interface Artikellank extends Omit<NyArtikellank, 'sammantrade_id'> {
  id: number
  sammantrade: { id: number; datum: string | null; organ: Organ }
  /** Behandlingens rubrik, när länken gäller en behandling. */
  rubrik: string | null
}

/** En artikel på sammanträdet (#273), med paragraferna den gäller. Tom lista: den gäller bara hela sammanträdet. */
export interface Sammantradesartikel extends Artikellank {
  behandlingar: { paragraf: number; rubrik: string | null }[]
}

/** Värdet i märkningsfiltret för behandlingar och sammanträden med tidningsartiklar (#273). Inte en märkning. */
export const TIDNINGSARTIKLAR = 'tidningsartiklar'

/** Redaktionens vy av en länk, med granskningsflödet. */
export interface Artikellanksrad extends Artikellank, Versionerad {
  status: Artikellankstatus
  redaktor: string
  skapad: string
  granskad_av: string | null
  granskad: string | null
  publicerad_av: string | null
  publicerad: string | null
  aterkallad_av: string | null
  aterkallad: string | null
  aterkallelse: string | null
}

async function skrivArtikellank(url: string, metod: string, data?: unknown): Promise<Artikellanksrad | null> {
  const svar = await fetch(url, {
    method: metod,
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (svar.status === 401) throw new EjInloggad()
  if (!svar.ok) throw await svarsfel(svar)
  return svar.status === 204 ? null : svar.json()
}

export async function hamtaArtikellankar(): Promise<Artikellanksrad[]> {
  const svar = await fetch('/api/artikellankar')
  if (svar.status === 401) throw new EjInloggad()
  if (svar.status === 403) throw new Error('Kräver rollen redaktör eller utgivare.')
  if (!svar.ok) throw new Error(`API-fel ${svar.status}`)
  return svar.json()
}
export const skapaArtikellank = (l: NyArtikellank) =>
  skrivArtikellank('/api/artikellankar', 'POST', l) as Promise<Artikellanksrad>
export const granskaArtikellank = (u: Visad) =>
  skrivArtikellank(`/api/artikellankar/${u.id}/granskning`, 'POST', sedd(u)) as Promise<Artikellanksrad>
export const publiceraArtikellank = (u: Visad) =>
  skrivArtikellank(`/api/artikellankar/${u.id}/publicering`, 'POST', sedd(u)) as Promise<Artikellanksrad>
export const taBortArtikellank = (id: number) => skrivArtikellank(`/api/artikellankar/${id}`, 'DELETE')
export const aterkallaArtikellank = (u: Visad, motivering: string) =>
  skrivArtikellank(`/api/artikellankar/${u.id}/aterkallelse`, 'POST', sedd(u, motivering)) as Promise<Artikellanksrad>
export const kasseraArtikellank = (u: Visad, motivering: string) =>
  skrivArtikellank(`/api/artikellankar/${u.id}/kassering`, 'POST', sedd(u, motivering)) as Promise<Artikellanksrad>

// Voteringar: hur partierna röstade, sida vid sida (#295)

/** Partiets röst: null när ingen av partiets ledamöter var närvarande. text är "Ja", "Delat 3–1–0" eller "–". */
export interface Partirost {
  rost: 'ja' | 'nej' | 'avstar' | 'delat' | null
  ja: number
  nej: number
  avstar: number
  text: string
}

export interface Voteringsrad {
  sammantrade: Kortsammantrade
  paragraf: number
  rubrik: string
  /** Voteringens nummer i behandlingen, från 1. */
  votering: number
  ja_forslag: string | null
  nej_forslag: string | null
  vinnare: 'ja' | 'nej' | null
  /** Ordförandens konstaterande, ordagrant. Visas när vinnaren är okänd (#359). */
  resultat: string | null
  /** Per parti, i samma ordning som Voteringsoversikt.partier. Saknas för voteringar utan röstlista. */
  partier?: Record<string, Partirost>
}

export interface Voteringsoversikt {
  /** Organen som inte räknas in i alla organ, tom när ett organ är valt (#355). */
  utanfor: Organ[]
  urval: { ar: number | null; period: number | null; namn: string; fran: string; till: string; organ: Organ }
  val: { ar: number[]; perioder: { valar: number; namn: string }[]; organ: Organ[] }
  /** Partierna som röstade i urvalet, i bokstavsordning. */
  partier: string[]
  /** Nyast först. */
  voteringar: Voteringsrad[]
  /** En rad per parti. andel är null när paret saknar jämförbara voteringar, och på diagonalen. */
  roster_lika: {
    parti: string
    mot: { parti: string; lika: number | null; jamforbara: number | null; andel: number | null }[]
  }[]
  underlag: {
    voteringar: number
    med_roster: number
    utan_roster: Voteringsrad[]
    roster_utan_parti: number
    roster_partilosa: number
    delat: { parti: string; voteringar: number }[]
  }
}

/** ar är ett år, eller "mandatperiod" med periodens valår. Utan ar väljs den pågående mandatperioden. */
export function hamtaVoteringsoversikt(ar?: string, period?: string, organ?: string): Promise<Voteringsoversikt> {
  const p = new URLSearchParams()
  if (ar) p.set('ar', ar)
  if (period) p.set('period', period)
  if (organ) p.set('organ', organ)
  return hamta<Voteringsoversikt>(`/api/voteringar?${p}`)
}
