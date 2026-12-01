<script setup lang="ts">
// En uppgift ur redaktionsuppgifter.ts. En platshållare som inte är ifylld visas tydligt märkt, så att den syns
// innan sidan blir publik (#197).
import { computed } from 'vue'
import { arPlatshallare } from '../redaktionsuppgifter'

const props = defineProps<{ varde: string }>()
const tom = computed(() => arPlatshallare(props.varde))
</script>

<template>
  <mark v-if="tom" class="platshallare" data-testid="platshallare">{{ varde }}</mark>
  <template v-else>{{ varde }}</template>
</template>

<style scoped>
.platshallare {
  background: none;
  color: var(--ink);
  border: 2px dashed var(--status-warning);
  border-radius: var(--radius-mark);
  padding: 0 4px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
</style>
