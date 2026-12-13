<script setup lang="ts">
// Varför en granskning inte har något svar att visa (#337). Neutralt, utan statusfärg: ett svar kan finnas utan att det
// står i ett protokoll som plattformen har läst. Har redaktionen inte tagit ställning till ett möjligt svar än står det
// så, i stället för att inget svar har hittats.
import { computed } from 'vue'
import type { Granskningsrad } from '../api'

const props = defineProps<{ organ: Granskningsrad['organ'] }>()

const text = computed(() => {
  if (props.organ.some((o) => o.granskas)) return 'Ett möjligt svar granskas av redaktionen'
  if (props.organ.length && props.organ.every((o) => !o.protokoll)) return 'Kommunkollen läser inte organets protokoll'
  return 'Inget svar hittat i protokollen'
})
</script>

<template>
  <span class="saknat-svar" data-testid="saknat-svar">{{ text }}</span>
</template>

<style scoped>
.saknat-svar {
  display: inline-block;
  border: 1px dashed var(--line-strong);
  border-radius: 4px;
  padding: 1px 8px;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-secondary);
}
</style>
