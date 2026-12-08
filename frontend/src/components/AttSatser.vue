<script setup lang="ts">
import { computed } from 'vue'

/**
 * En text med inledning och att-satser, som ett yrkande (#284) eller ett beslut (#296). Från `listaFran` att-satser
 * står inledningen över en punktlista med satserna. Annars är texten löptext, med inledningen och satserna i följd.
 * Satserna står som i protokollet, och API:t har redan fogat ihop radbrytningarna inuti dem.
 */
const props = withDefaults(defineProps<{
  inledning: string | null
  attSatser: string[]
  /** Hur många att-satser som ger en punktlista: en för yrkandena, två för besluten. */
  listaFran?: number
}>(), { listaFran: 1 })

const lista = computed(() => props.attSatser.length >= props.listaFran)
const lopande = computed(() => [props.inledning, ...props.attSatser].filter((t) => t).join(' '))
</script>

<template>
  <div class="att-satstext">
    <template v-if="lista">
      <p v-if="inledning" data-testid="inledning">{{ inledning }}</p>
      <ul class="att-satser" data-testid="att-satser">
        <li v-for="(a, k) in attSatser" :key="k" data-testid="att-sats">{{ a }}</li>
      </ul>
    </template>
    <p v-else data-testid="lopande">{{ lopande }}</p>
  </div>
</template>

<style scoped>
p {
  margin: 0;
  max-width: 80ch;
}
.att-satser {
  margin: 4px 0 0;
  padding-left: 1.5em;
  max-width: 80ch;
  list-style: disc;
}
.att-satser li + li {
  margin-top: 4px;
}
</style>
