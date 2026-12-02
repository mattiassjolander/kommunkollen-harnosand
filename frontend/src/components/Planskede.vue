<script setup lang="ts">
// En plans skede (#237), förklarat med begreppet från begreppslistan (#236).
import { computed } from 'vue'
import type { Skedesid } from '../api'
import { BEGREPP } from '../begrepp'
import Begrepp from './Begrepp.vue'

const BEGREPP_FOR: Record<Skedesid, string> = {
  samrad: 'samrad',
  granskning: 'granskning-planering',
  antagande: 'antagande-planering',
  overklagad: 'overklagande',
  laga_kraft: 'laga-kraft',
}

const props = defineProps<{ skede: Skedesid; namn: string }>()
const begrepp = computed(() => BEGREPP.find((b) => b.id === BEGREPP_FOR[props.skede]))
</script>

<template>
  <span class="skede" data-testid="planskede" :data-skede="skede"
    ><Begrepp v-if="begrepp" :begrepp="begrepp">{{ namn }}</Begrepp
    ><template v-else>{{ namn }}</template></span
  >
</template>
