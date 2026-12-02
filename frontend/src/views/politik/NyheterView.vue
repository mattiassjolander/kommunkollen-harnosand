<script setup lang="ts">
// Nyheter från kommunen (#238): kommunens RSS-flöde Kommun & styrning, nyast först. Plattformen sparar titel, datum,
// kommunens korta beskrivning och länk. Hela artikeln och bilderna finns hos kommunen.
import { inject, onMounted, ref } from 'vue'
import { EjInloggad, hamtaNyheter, type Nyhetslista } from '../../api'
import { datum } from '../../format'

const utloggad = inject<() => void>('utloggad', () => {})
const data = ref<Nyhetslista | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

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
    <ol class="nyheter" data-testid="nyheter">
      <li v-for="n in data.nyheter" :key="n.id" data-testid="nyhet">
        <h3>
          <a :href="n.url" target="_blank" rel="noopener">{{ n.titel }}</a>
        </h3>
        <p class="datum"><time :datetime="n.publicerad">{{ datum(n.publicerad) }}</time></p>
        <p v-if="n.beskrivning" class="beskrivning">{{ n.beskrivning }}</p>
      </li>
    </ol>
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
  margin-bottom: 12px;
}
.nyheter {
  list-style: none;
  margin: 0;
  padding: 0;
}
.nyheter li {
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
  max-width: 80ch;
}
.nyheter h3 {
  margin: 0;
  font-size: 15px;
}
.datum {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.beskrivning {
  margin: 6px 0 0;
  color: var(--ink-secondary);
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
