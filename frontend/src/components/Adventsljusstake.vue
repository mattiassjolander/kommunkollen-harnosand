<script setup lang="ts">
import { computed } from 'vue'
import { ljushojd } from '../hogtider'

/*
 * Adventsljusstaken (docs/design.md, Högtidsteman). Ett ljus tänds varje advent, och de tända brinner ner ett steg
 * per advent. Linjerna har textfärgen där ljusstaken står: --hogtid-linje i navigeringen och vitt i sidhuvudet.
 * Ljusstaken är dekor: raden i sidhuvudet bär innebörden.
 */
const props = defineProps<{ ljus: number }>()

const FOT = 29
const ljusen = computed(() =>
  [0, 1, 2, 3].map((i) => {
    const hojd = ljushojd(i, props.ljus)
    return { x: 6 + 12 * i, y: FOT - hojd, hojd, tant: i < props.ljus }
  }),
)
</script>

<template>
  <svg viewBox="0 0 48 38" data-testid="adventsljusstake" :data-ljus="ljus" aria-hidden="true">
    <template v-for="l in ljusen" :key="l.x">
      <rect class="ljus" :x="l.x - 2.5" :y="l.y" width="5" :height="l.hojd" rx="0.8" stroke-width="1.2" />
      <path
        v-if="l.tant"
        class="laga"
        :transform="`translate(${l.x} ${l.y - 11})`"
        d="M0 1c2.4 3 3.2 4.6 3.2 6.3a3.2 3.2 0 0 1-6.4 0C-3.2 5.6-2.4 4 0 1z"
      />
      <path v-else class="linje" :d="`M${l.x} ${l.y}v-2.5`" stroke-width="1.2" />
    </template>
    <path class="linje" d="M2 29h44v3.5a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z" stroke-width="1.6" />
    <path class="linje" d="M9 37h30" stroke-width="1.6" />
  </svg>
</template>

<style scoped>
svg {
  flex: none;
  overflow: visible;
}
.ljus {
  fill: var(--hogtid-vit);
  stroke: currentColor;
}
.laga {
  fill: var(--hogtid-guld);
}
.linje {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
