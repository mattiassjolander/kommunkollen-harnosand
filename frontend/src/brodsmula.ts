// Brödsmulans detaljled (#262, design.md *Navigering*). Brödsmulan ritas bara av `Brodsmula` i App.vue, som
// visar huvudvyn och undervyn ur navigering.ts. En detaljvy kan lägga till led efter dem, till exempel
// sammanträdet på en paragraf. Sidans eget namn läggs inte till, eftersom det står i h1.
// En modul-store och inte provide/inject: Brodsmula ritas utanför RouterView, och provide/inject går bara nedåt.
import { computed, onScopeDispose, shallowRef, watchEffect, type ComputedRef } from 'vue'
import { useRoute } from 'vue-router'

export interface Brodsmulled {
  namn: string
  till: string
}

/** Leden gäller bara sökvägen de sattes för, så att de rensas vid sidbyte. */
const detalj = shallowRef<{ sokvag: string; led: Brodsmulled[] } | null>(null)

/** Detaljleden för den aktuella sidan. Läses av Brodsmula. */
export function useDetaljled(): ComputedRef<Brodsmulled[]> {
  const route = useRoute()
  return computed(() => (detalj.value?.sokvag === route.path ? detalj.value.led : []))
}

/**
 * En detaljvy sätter sina led efter huvudvyn och undervyn. Funktionen körs om när det den läser ändras,
 * till exempel när sammanträdet har hämtats, och leden tas bort när vyn lämnas.
 */
export function useBrodsmula(led: () => Brodsmulled[]): void {
  const route = useRoute()
  let egna: typeof detalj.value = null
  watchEffect(() => {
    egna = { sokvag: route.path, led: led() }
    detalj.value = egna
  })
  onScopeDispose(() => {
    // Nästa vy kan redan ha satt sina led.
    if (detalj.value === egna) detalj.value = null
  })
}
