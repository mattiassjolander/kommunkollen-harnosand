<script setup lang="ts">
// Reservrutan för en tabell som inte kunde läsas ut säkert ur dokumentet (#321). Texten har då tabellens rader som
// löptext, och rutan länkar till sidan i kommunens PDF (#page=N). Sidan står i texten, eftersom #page= inte öppnar
// rätt sida i alla mobiler. Finns dokumentet inte längre hos kommunen står sidan kvar utan länk.
import type { OlastTabell } from '../api'

defineProps<{ tabell: OlastTabell; dokument: 'protokollet' | 'kallelsen' }>()
</script>

<template>
  <p class="olast" data-testid="olast-tabell" :data-sida="tabell.sida">
    <span class="ikon" aria-hidden="true">!</span>
    <span
      >Tabellen kunde inte läsas ut ur dokumentet.
      <a v-if="tabell.url" :href="tabell.url" target="_blank" rel="noopener" data-testid="olast-tabell-lank"
        >Se tabellen i {{ dokument }}, s. {{ tabell.sida }}</a
      ><template v-else>Se tabellen i {{ dokument }}, s. {{ tabell.sida }}.</template></span
    >
  </p>
</template>

<style scoped>
.olast {
  display: flex;
  gap: 8px;
  align-items: baseline;
  margin: 8px 0 0;
  padding: 8px 12px;
  border: 1px dashed var(--line-strong);
  border-radius: 4px;
  max-width: 80ch;
  font-size: 13px;
  color: var(--ink-secondary);
}
.ikon {
  font-weight: 600;
}
.olast a {
  color: var(--accent);
  display: inline-flex;
  align-items: center;
  /* Målstorlek (#264): minst 24 px hög. */
  min-height: 24px;
}
</style>
