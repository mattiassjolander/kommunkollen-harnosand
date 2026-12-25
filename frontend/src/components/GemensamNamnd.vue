<script setup lang="ts">
// Överförmyndarnämnden är gemensam med Kramfors kommun (#355). Protokollet anger inte vilken kommun en ledamot kommer
// från, så det visas inte per person.
defineProps<{ organ: string }>()
</script>

<template>
  <p v-if="organ === 'OFN'" class="gemensam" data-testid="gemensam-namnd">
    Överförmyndarnämnden är gemensam för Härnösands och Kramfors kommuner. Ledamöterna kommer från båda kommunerna.
    Protokollen anger inte vilken kommun var och en representerar.
  </p>
</template>

<style scoped>
.gemensam {
  margin: 12px 0 16px;
  max-width: 72ch;
  color: var(--ink-secondary);
  font-size: 14px;
}
</style>
