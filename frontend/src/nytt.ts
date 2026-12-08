// Nytt sedan senast (#239, #258): det som är nytt sedan förra inloggningen eller "Rensa alla". Notisikonen i
// sidhuvudet och vyn /nytt delar tillståndet här, så att siffran vid ikonen försvinner när vyn rensar.
import { computed, ref } from 'vue'
import { hamtaNytt, rensaNytt, type Notisval, type Nytt, type Nyttpost, type Nyttyp } from './api'
import { datum } from './format'
import { noteraUrval, visaAllt } from './lasarval'

export const RUBRIK: Record<Nyttyp, string> = {
  bevakade: 'Bevakade ärenden',
  protokoll: 'Sammanträden med nytt protokoll',
  kallelser: 'Nya kallelser',
  beslut: 'Nya beslut',
  voteringar: 'Nya voteringar',
  nyheter: 'Nyheter från kommunen',
  publicerat: 'Publicerat av redaktionen',
  forslag: 'Nya förslag som väntar i redaktionen',
  lagvarningar: 'Nya lagvarningar',
}

/** Notisinställningarna (#308) i ordningen på sidan Mitt konto. `redaktion` = bara för redaktör och utgivare. */
export const NOTISVAL: { val: Notisval; namn: string; redaktion?: boolean }[] = [
  { val: 'protokoll', namn: 'Protokoll och beslut i nämnderna du följer' },
  { val: 'voteringar', namn: 'Voteringar' },
  { val: 'kallelser', namn: 'Kallelser' },
  { val: 'bevakade', namn: 'Bevakade ärenden' },
  { val: 'nyheter', namn: 'Nyheter från kommunen' },
  { val: 'publicerat', namn: 'Redaktionens publicerade uppgifter' },
  { val: 'forslag', namn: 'Förslag som väntar i redaktionen', redaktion: true },
  { val: 'lagvarningar', namn: 'Lagvarningar', redaktion: true },
]

/** Poster per grupp i notispanelen. */
export const I_PANELEN = 3

/** Det som notispanelen visar, med de senaste posterna per grupp. Null tills det har hämtats. */
export const panelensNytt = ref<Nytt | null>(null)

/** Antalet nya saker i alla grupper, för siffran vid ikonen. Avstängda grupper (#308) står i `dolda` och räknas inte. */
export const antalNytt = computed(() => (panelensNytt.value?.grupper ?? []).reduce((s, g) => s + g.antal, 0))

/** Hämtar det nya för notispanelen. Går det inte visas ikonen utan siffra, och sidan fungerar som vanligt. */
export async function uppdateraNytt(): Promise<void> {
  try {
    panelensNytt.value = await hamtaNytt(I_PANELEN, visaAllt.value)
    noteraUrval(panelensNytt.value.organ)
  } catch {
    panelensNytt.value = null
  }
}

/** "Rensa alla": sätter läsmarkeringen och hämtar om, så att siffran försvinner. */
export async function rensaAllt(): Promise<void> {
  await rensaNytt()
  await uppdateraNytt()
}

/** Organet och datumet före länken: "Kommunfullmäktige 23 mar 2026". */
export function forled(p: Nyttpost): string {
  return [p.organ?.namn, p.datum ? datum(p.datum) : null].filter(Boolean).join(' ')
}

/** "99+" över 99, som siffran vid ikonen. */
export function kortAntal(n: number): string {
  return n > 99 ? '99+' : String(n)
}
