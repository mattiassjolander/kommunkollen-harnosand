<script setup lang="ts">
// Syftet och revisionens samlade bedömning (#337), ordagrant med sida. Plattformens korta sammanfattning står för sig med
// streckad kantlinje och etiketten Analys (design.md, Säkerhetsmarkeringar).
import type { Revisionsanalys } from '../api'
import { datum } from '../format'

defineProps<{ a: Revisionsanalys }>()
</script>

<template>
  <p v-if="a.dokument_andrat" class="andrat" data-testid="dokument-andrat">
    Dokumentet har ändrats {{ datum(a.dokument_andrat) }}. Citaten är ur den tidigare versionen.
  </p>
  <h3>Syfte</h3>
  <blockquote data-testid="syfte">”{{ a.syfte.text }}”</blockquote>
  <p class="kalla">
    Ordagrant ur rapporten, <a :href="a.syfte.lank" target="_blank" rel="noopener">s. {{ a.syfte.sida }}</a>
  </p>
  <h3>Samlad bedömning</h3>
  <blockquote data-testid="bedomning">”{{ a.bedomning.text }}”</blockquote>
  <p class="kalla">
    Ordagrant ur rapporten, <a :href="a.bedomning.lank" target="_blank" rel="noopener">s. {{ a.bedomning.sida }}</a>
  </p>
  <div v-if="a.sammanfattning" class="analys" data-testid="sammanfattning">
    <span class="analysetikett">Analys</span>
    <p>{{ a.sammanfattning }}</p>
  </div>
  <p v-if="a.tidigare.length" class="foljer" data-testid="tidigare-granskning">
    Följer upp:
    <template v-for="(t, i) in a.tidigare" :key="t.id">
      <template v-if="i">, </template>
      <RouterLink :to="`/politik/revision/${t.id}`">{{ t.titel }} ({{ t.ar }})</RouterLink>
    </template>
  </p>
</template>

<style scoped>
h3 {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-secondary);
}
.kalla + h3 {
  margin-top: 16px;
}
blockquote {
  margin: 0;
  padding-left: 12px;
  border-left: 2px solid var(--line-strong);
  max-width: 70ch;
}
.kalla {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.analys {
  margin-top: 16px;
  padding: 12px 16px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius);
  font-size: 13px;
}
.analys p {
  margin: 4px 0 0;
  max-width: 70ch;
}
.analysetikett,
.andrat {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
}
.andrat {
  border-style: solid;
  margin: 0 0 12px;
}
.foljer {
  margin: 16px 0 0;
  font-size: 13px;
}
</style>
