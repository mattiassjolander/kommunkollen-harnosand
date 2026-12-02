<script setup lang="ts">
// Lagvarningar (#243) på sammanträdes- och paragrafsidan. Bara redaktör och utgivare ser markeringen, och för
// andra hämtas inget. Varje varning länkar till sidan Lagvarningar, där underlaget och statusen finns.
import { computed, inject, ref, watch, type Ref } from 'vue'
import { hamtaLagvarningarFor, type Jag, type Lagvarning } from '../api'

const props = defineProps<{ sammantradeId: number; paragraf?: number }>()
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const behorig = computed(() => !!jag.value?.roller.some((r) => r === 'redaktor' || r === 'utgivare'))

const varningar = ref<Lagvarning[]>([])
async function ladda() {
  varningar.value = []
  if (!behorig.value) return
  try {
    varningar.value = (await hamtaLagvarningarFor(props.sammantradeId, props.paragraf)).varningar
  } catch {
    // Markeringen är ett hjälpmedel. Går den inte att hämta visas den inte.
    varningar.value = []
  }
}
watch([() => props.sammantradeId, () => props.paragraf, behorig], ladda, { immediate: true })
</script>

<template>
  <section v-if="varningar.length" class="lagvarningar" aria-labelledby="lagvarningar-rubrik" data-testid="lagvarningsmarkering">
    <h2 id="lagvarningar-rubrik">
      <span class="ikon" aria-hidden="true">§</span>
      {{ varningar.length === 1 ? 'Lagvarning' : `${varningar.length} lagvarningar` }}
      <span class="bara">Visas bara för redaktionen</span>
    </h2>
    <ul>
      <li v-for="v in varningar" :key="v.id" data-testid="lagvarningsmarkering-rad">
        <RouterLink :to="`/redaktion/lagvarningar#lagvarning-${v.id}`">{{ v.lagrum.namn }}: {{ v.kontrollnamn }}</RouterLink>
        <span class="status">{{ v.statusnamn }}</span>
        <p>{{ v.text }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.lagvarningar {
  background: var(--surface);
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius);
  padding: 12px 16px;
  margin-bottom: 16px;
  font-size: 13px;
  color: var(--ink-secondary);
}
h2 {
  font-size: 14px;
  margin: 0 0 6px;
  color: var(--ink);
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  align-items: baseline;
}
.ikon {
  font-weight: 700;
}
.bara {
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-muted);
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
li {
  padding: 4px 0;
}
li p {
  margin: 2px 0 0;
}
.status {
  margin-left: 8px;
  font-size: 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
}
a {
  color: var(--accent);
}
</style>
