<script setup lang="ts">
// En tabell i ett beslut eller förslag till beslut (#321), som den står i dokumentet. Den första raden är rubriker
// (`th scope="col"`), och den första kolumnen blir inte radrubriker. Streck och tomma celler visas som i dokumentet.
// En rad med färre celler än rubrikraden får tomma celler. På en smal skärm rullar tabellen i sidled i en ram som går
// att fokusera med tangentbordet och har en etikett för skärmläsare. Texten krymper inte.
import { computed } from 'vue'

const props = defineProps<{ rader: string[][]; etikett: string }>()

const bredd = computed(() => Math.max(...props.rader.map((r) => r.length)))
const fyllda = computed(() => props.rader.map((r) => [...r, ...Array(bredd.value - r.length).fill('')]))
</script>

<template>
  <div class="tabellram" tabindex="0" role="region" :aria-label="etikett" data-testid="beslutstabell">
    <table class="tabell">
      <thead>
        <tr>
          <th v-for="(c, k) in fyllda[0]" :key="k" scope="col">{{ c }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(rad, i) in fyllda.slice(1)" :key="i">
          <td v-for="(c, k) in rad" :key="k">{{ c }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.tabellram {
  overflow-x: auto;
  max-width: 100%;
  margin: 8px 0;
}
.tabellram:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.tabell th,
.tabell td {
  text-align: left;
  vertical-align: top;
  padding: 4px 16px 4px 0;
  border-bottom: 1px solid var(--line);
  line-height: 1.5;
  white-space: nowrap;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
}
</style>
