<script setup lang="ts">
// En paragraf i protokollets ärendelista som inte kunde läsas (#358). Bara numret visas: rubriken i ärendelistan kan
// peka ut en fastighet.
import type { OlastParagraf } from '../api'

defineProps<{ olast: OlastParagraf }>()
</script>

<template>
  <li class="olast" data-testid="olast-paragraf" :data-paragraf="olast.paragraf">
    <span class="nr">§ {{ olast.paragraf }}</span>
    <span>
      Paragrafen kan inte läsas.
      <template v-if="olast.saknad_sida">Sidan {{ olast.saknad_sida }} saknas i kommunens PDF.{{ ' ' }}</template>
      <a :href="olast.url" target="_blank" rel="noopener"
        >{{ olast.sida ? `Se sidan ${olast.sida} i protokollet` : 'Se protokollet' }} (PDF, harnosand.se)</a
      >
    </span>
  </li>
</template>

<style scoped>
.olast {
  display: flex;
  align-items: baseline;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
  color: var(--ink-secondary);
}
.nr {
  min-width: 48px;
  flex-shrink: 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
</style>
