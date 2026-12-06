<script setup lang="ts">
// Nyheter från kommunen (#238): kommunens RSS-flöde Kommun & styrning, nyast först. Plattformen sparar titel, datum,
// kommunens korta beskrivning och länk. Hela artikeln och bilderna finns hos kommunen. Listan har en rubrik per
// månad och visar de 20 senaste, och "Visa 20 till" visar fler (#271, som Tidigare i kalendern).
import { computed, inject, onMounted, ref } from 'vue'
import { EjInloggad, hamtaNyheter, type Nyhetslista } from '../../api'
import Nyhetslistan from '../../components/Nyhetslista.vue'
import { datum } from '../../format'

const utloggad = inject<() => void>('utloggad', () => {})
const data = ref<Nyhetslista | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
const BLOCK = 20
const antal = ref(BLOCK)
const visade = computed(() => data.value?.nyheter.slice(0, antal.value) ?? [])
const kvar = computed(() => (data.value?.nyheter.length ?? 0) - antal.value)

onMounted(async () => {
  try {
    data.value = await hamtaNyheter()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
})
</script>

<template>
  <header class="vyhuvud">
    <h1>Nyheter från kommunen</h1>
    <p class="ingress">
      Kommunens egna nyheter om kommun och styrning, ur kommunens nyhetsflöde. Varje nyhet har kommunens rubrik,
      datum och korta beskrivning och länkar till hela nyheten på kommunens webbplats.
    </p>
  </header>

  <p v-if="laddar">Hämtar nyheter…</p>
  <p v-else-if="fel" class="fel">Kunde inte hämta nyheter: {{ fel }}</p>
  <p v-else-if="!data?.nyheter.length" class="ingress">Inga nyheter har hämtats än.</p>
  <section v-else class="kort" aria-labelledby="nyhet-rubrik">
    <h2 id="nyhet-rubrik">{{ data.totalt === 1 ? '1 nyhet' : `${data.totalt} nyheter` }}</h2>
    <Nyhetslistan :nyheter="visade" grupperad :niva="4" />
    <button v-if="kvar > 0" type="button" class="knapp fler" data-testid="visa-fler" @click="antal += BLOCK">
      Visa {{ Math.min(BLOCK, kvar) }} till
    </button>
    <p class="kallrad" data-testid="kallrad">
      Källa: <a :href="data.kalla.url" target="_blank" rel="noopener">harnosand.se, {{ data.kalla.titel }}</a> ·
      Kontrollerad {{ datum(data.kalla.kontrollerad) }}
    </p>
  </section>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 24px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
}
.kort h2 {
  margin-bottom: 16px;
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.fler {
  margin-top: 12px;
}
.kallrad {
  margin: 12px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.fel {
  color: var(--status-critical);
}
</style>
