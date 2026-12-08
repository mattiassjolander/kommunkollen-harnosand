<script setup lang="ts">
// En grupp i vyn Nytt sedan senast (#258): rubriken med antalet, de 10 senaste posterna och en knapp som fäller ut
// resten. Vyn visar de dolda grupperna (#308) med samma markering, under raden "Dolt enligt dina inställningar", och
// då med rubriknivå 3.
import { computed } from 'vue'
import type { Nyttgrupp } from '../api'
import { forled, RUBRIK } from '../nytt'

const I_GRUPPEN = 10

const props = defineProps<{ grupp: Nyttgrupp; utfalld: boolean; niva?: 2 | 3 }>()
defineEmits<{ vaxla: [] }>()

const poster = computed(() => (props.utfalld ? props.grupp.poster : props.grupp.poster.slice(0, I_GRUPPEN)))
</script>

<template>
  <section class="grupp" :aria-labelledby="`nyttvy-${grupp.typ}`" data-testid="nytt-vy-grupp" :data-typ="grupp.typ">
    <component :is="niva === 3 ? 'h3' : 'h2'" :id="`nyttvy-${grupp.typ}`">
      {{ RUBRIK[grupp.typ] }} <span class="antal tal" data-testid="nytt-vy-antal">{{ grupp.antal }}</span>
    </component>
    <ul :id="`nyttvy-lista-${grupp.typ}`">
      <li v-for="(p, i) in poster" :key="i">
        <span v-if="forled(p)" class="forled">{{ forled(p) }} · </span>
        <RouterLink v-if="p.till" :to="p.till">{{ p.text }}</RouterLink>
        <a v-else-if="p.url" :href="p.url" rel="noopener">{{ p.text }}</a>
        <template v-else>{{ p.text }}</template>
      </li>
    </ul>
    <button
      v-if="grupp.poster.length > I_GRUPPEN"
      type="button"
      class="lankknapp"
      :aria-expanded="utfalld"
      :aria-controls="`nyttvy-lista-${grupp.typ}`"
      data-testid="nytt-vy-visa-alla"
      @click="$emit('vaxla')"
    >
      {{ utfalld ? 'Visa färre' : `Visa alla ${grupp.antal}` }}
    </button>
  </section>
</template>

<style scoped>
.grupp {
  padding: 16px 0;
  border-top: 1px solid var(--line);
}
.grupp h2,
.grupp h3 {
  font-size: 15px;
  margin-bottom: 6px;
}
.antal {
  display: inline-block;
  min-width: 20px;
  margin-left: 4px;
  padding: 0 6px;
  border-radius: 4px;
  background: var(--accent-wash);
  color: var(--ink);
  font-size: 12px;
  text-align: center;
}
ul {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 14px;
}
li {
  padding: 3px 0;
}
.forled {
  color: var(--ink-secondary);
}
.lankknapp {
  margin-top: 6px;
  padding: 0;
  border: none;
  background: none;
  color: var(--accent);
  font: inherit;
  font-size: 13px;
  text-decoration: underline;
  cursor: pointer;
}
</style>
