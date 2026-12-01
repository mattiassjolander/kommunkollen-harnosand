<script setup lang="ts">
// En text där begreppen i begrepp.ts märks (#236). Bara första förekomsten i vyn får understrykning och
// förklaring, så komponenten kan användas fritt i listor och kort. Använd iLank när texten står i en länk.
import { computed } from 'vue'
import { delaText } from '../begrepp'
import Begrepp from './Begrepp.vue'

const props = defineProps<{ text: string; iLank?: boolean }>()
const delar = computed(() => delaText(props.text))
</script>

<template>
  <template v-for="(d, i) in delar" :key="i"
    ><Begrepp v-if="d.begrepp" :begrepp="d.begrepp" :i-lank="iLank">{{ d.text }}</Begrepp
    ><template v-else>{{ d.text }}</template></template
  >
</template>
