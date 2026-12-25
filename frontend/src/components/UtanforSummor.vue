<script setup lang="ts">
// Organen som inte räknas in när alla organ räknas (#355): överförmyndarnämnden är gemensam med Kramfors kommun.
// API:t anger dem i `utanfor`, som är tom när ett organ är valt. `valj` när organet går att välja för sig på sidan.
import type { Organ } from '../api'

defineProps<{ organ?: Organ[]; valj?: boolean }>()
</script>

<template>
  <p v-for="o in organ ?? []" :key="o.id" class="utanfor" data-testid="utanfor-summor" :data-organ="o.id">
    {{ o.namn }} räknas inte in, eftersom nämnden är gemensam med Kramfors kommun.<template v-if="valj">
      Välj nämnden för sig för att se den.</template
    >
  </p>
</template>

<style scoped>
.utanfor {
  margin: 0 0 16px;
  max-width: 72ch;
  color: var(--ink-secondary);
  font-size: 14px;
}
</style>
