<script setup lang="ts">
import { computed, inject, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { EjInloggad, hamtaDetaljplaner, type Planlista, type Planrad } from '../../api'
import { datum, tabelldatum } from '../../format'
import BegreppText from '../../components/BegreppText.vue'
import Planskede from '../../components/Planskede.vue'

// Detaljplaner och planprogram (#237): planerna på kommunens sida Detaljplaner under framtagande, och de som har
// försvunnit från den. Skedet är läst ur plansidan efter fasta regler. Går det inte att läsa säkert står det så.

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})

const data = ref<Planlista | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

// Urvalet står i URL:en, så att det går att dela. Pågående planer visas om inget annat valts.
const visa = computed<'pagaende' | 'avslutade' | 'alla'>({
  get: () => {
    const v = route.query.visa
    return v === 'avslutade' || v === 'alla' ? v : 'pagaende'
  },
  set: (v) => router.replace({ query: { ...route.query, visa: v === 'pagaende' ? undefined : v } }),
})

onMounted(async () => {
  try {
    data.value = await hamtaDetaljplaner()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
})

const alla = computed(() => data.value?.planer ?? [])
const antalPagaende = computed(() => alla.value.filter((p) => p.under_framtagande).length)
const antalAvslutade = computed(() => alla.value.length - antalPagaende.value)
const urval = computed(() =>
  alla.value.filter((p) => visa.value === 'alla' || p.under_framtagande === (visa.value === 'pagaende')),
)
const typnamn = (p: Planrad) => (p.typ === 'planprogram' ? 'Planprogram' : p.typ === 'detaljplan' ? 'Detaljplan' : null)
</script>

<template>
  <header class="vyhuvud">
    <h1>Detaljplaner</h1>
    <p class="ingress">
      <BegreppText text="Detaljplaner och planprogram som kommunen tar fram, enligt kommunens sida Detaljplaner under framtagande." />
      Skedet och datumet är lästa ur varje plans sida och återges som de står där. Går skedet inte att läsa säkert
      står det som en avvikelse. En plan som försvinner från kommunens lista finns kvar här med sitt senast kända
      skede. Gällande planer, som bara finns i kommunens kartverktyg, ingår inte.
    </p>
  </header>

  <div class="filter">
    <label>
      Visa
      <select v-model="visa" data-testid="visa">
        <option value="pagaende">Under framtagande ({{ antalPagaende }})</option>
        <option value="avslutade">Inte längre under framtagande ({{ antalAvslutade }})</option>
        <option value="alla">Alla ({{ alla.length }})</option>
      </select>
    </label>
  </div>

  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="fel" class="fel">Kunde inte hämta uppgifter: {{ fel }}</p>
  <p v-else-if="!alla.length" class="ingress">Inga planer har hämtats än.</p>
  <section v-else class="kort" aria-labelledby="plan-rubrik">
    <h2 id="plan-rubrik">{{ urval.length === 1 ? '1 plan' : `${urval.length} planer` }}</h2>
    <p v-if="!urval.length" class="ingress">Ingen plan matchar urvalet.</p>
    <table v-else class="tabell" data-testid="detaljplaner">
      <thead>
        <tr>
          <th scope="col">Plan</th>
          <th scope="col">Typ</th>
          <th scope="col">Skede</th>
          <th scope="col">Datum enligt sidan</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in urval" :key="p.id" data-testid="detaljplan" :data-id="p.id">
          <th scope="row">
            <RouterLink :to="`/politik/detaljplaner/${p.id}`">{{ p.namn }}</RouterLink>
            <span v-if="!p.under_framtagande" class="avslutad" data-testid="inte-under-framtagande">
              Inte längre under framtagande sedan {{ datum(p.inte_under_framtagande) }}
            </span>
          </th>
          <td>
            <template v-if="typnamn(p)">{{ typnamn(p) }}</template>
            <span v-else class="saknas">Framgår inte</span>
          </td>
          <td>
            <Planskede v-if="p.skede" :skede="p.skede.skede" :namn="p.skede.namn" />
            <template v-else>
              <span class="avvikelse" data-testid="skede-avvikelse">Kunde inte läsas</span>
              <span v-if="p.senast_kanda_skede" class="anteckning">
                Senast läst: {{ p.senast_kanda_skede.namn }}
              </span>
            </template>
          </td>
          <td class="tal">
            <template v-if="p.skede?.datum">{{ tabelldatum(p.skede.datum) }}</template>
          </td>
        </tr>
      </tbody>
    </table>
    <p class="kallrad" data-testid="kallrad">
      Källa: <a :href="data!.kalla.url" target="_blank" rel="noopener">harnosand.se, {{ data!.kalla.titel }}</a> ·
      Kontrollerad {{ datum(data!.kalla.kontrollerad) }}
    </p>
  </section>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 16px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.filter {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 24px;
  font-size: 13px;
}
.filter label {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink-secondary);
}
.filter select {
  font: inherit;
  padding: 4px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface-raised);
  color: var(--ink);
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
  overflow-x: auto;
}
.kort h2 {
  margin-bottom: 12px;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}
.tabell th,
.tabell td {
  padding: 6px 16px 6px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
  white-space: nowrap;
}
.tabell tbody th {
  font-weight: 600;
  max-width: 48ch;
}
.avslutad,
.anteckning {
  display: block;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-secondary);
}
.avvikelse {
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
  white-space: nowrap;
}
.saknas {
  color: var(--ink-muted);
}
.tal {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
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
