<script setup lang="ts">
// Chippet "3 tidningsartiklar" (#273) i sammanträdeslistan och vid behandlingarna på sammanträdet. Artiklarna kopplas
// av redaktionen och är inte en märkning ur protokollet (GLOSSARY, Märkning). Därför har chippet en kantlinje i
// accentfärg och ingen fyllnad, och en tidningsikon, så att det inte förväxlas med märkningarna.
import { computed } from 'vue'

const props = defineProps<{
  antal: number
  /** Dit chippet leder, till exempel avsnittet Tidningsartiklar på sammanträdet. */
  till: string
}>()

const text = computed(() => (props.antal === 1 ? '1 tidningsartikel' : `${props.antal} tidningsartiklar`))
</script>

<template>
  <RouterLink :to="till" class="tidningsartikelchip" data-testid="tidningsartikelchip">
    <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false">
      <path d="M2.5 3.5h9v9h-8a1 1 0 0 1-1-1z" />
      <path d="M11.5 6h2v5.5a1 1 0 0 1-2 0" />
      <path d="M4.5 6h5M4.5 8.5h5M4.5 11h3" />
    </svg>
    {{ text }}
  </RouterLink>
</template>

<style scoped>
.tidningsartikelchip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding-inline: 6px;
  font-size: 11px;
  font-weight: 500;
  line-height: 16px;
  white-space: nowrap;
  color: var(--accent);
  background: none;
  border: 1px solid var(--accent);
  border-radius: var(--radius-mark);
  text-decoration: none;
}
.tidningsartikelchip:hover {
  text-decoration: underline;
}
svg {
  flex: none;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.4;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
