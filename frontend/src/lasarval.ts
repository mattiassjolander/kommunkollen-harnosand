// Följ nämnder (#307): organen som den inloggade följer, och Visa allt. Översikten, Nytt sedan senast, kalendern och
// notisikonen delar tillståndet här. Valet sparas på kontot (sidan Mitt konto). Visa allt gäller bara för stunden:
// det sparas ingenstans och nollställs när sidan laddas om eller någon annan loggar in.
import { ref } from 'vue'
import { hamtaOrgan, type Organ } from './api'

/** De följda organen i appens ordning, som API:t senast angav dem. Tom = inget val, allt visas. */
export const foljda = ref<string[]>([])
/** Visa allt: också organ som inte följs, tills sidan laddas om. */
export const visaAllt = ref(false)
/** Organen med namn, i appens ordning (KF, KS, SAM, SOC, SKOL, VAL, OFN). */
export const organlista = ref<Organ[]>([])

let organHamtade: Promise<void> | null = null

/** Hämtar organens namn en gång. */
export function hamtaOrganlista(): Promise<void> {
  organHamtade ??= hamtaOrgan()
    .then((o) => void (organlista.value = o))
    .catch(() => void (organHamtade = null))
  return organHamtade
}

/** Ett svar från API:t säger vilka organ som visas. Med Visa allt anger svaret inget urval, så valet står kvar. */
export function noteraUrval(urval: string[] | null): void {
  if (!visaAllt.value) foljda.value = urval ?? []
}

/** När någon loggar in eller ut. */
export function aterstallUrval(): void {
  foljda.value = []
  visaAllt.value = false
}

export function organnamn(id: string): string {
  return organlista.value.find((o) => o.id === id)?.namn ?? id
}
