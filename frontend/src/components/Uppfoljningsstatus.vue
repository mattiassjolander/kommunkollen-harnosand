<script setup lang="ts">
// Uppföljningsstatusen för en rekommendation och ett organ (#337), som räknas ut ur åtgärderna. Neutralt, utan
// statusfärg: det finns ingen röd eller grön status. Ingen uppgift har streckad kantlinje, som ett saknat svar.
import type { Rekommendationsstatus } from '../api'

defineProps<{ status: Rekommendationsstatus; namn: string }>()
</script>

<template>
  <span class="status" :class="{ saknas: status === 'ingen_uppgift' }" data-testid="uppfoljningsstatus" :data-status="status">{{ namn }}</span>
</template>

<style scoped>
.status {
  display: inline-block;
  border: 1px solid var(--accent);
  border-radius: 4px;
  padding: 1px 8px;
  background: var(--accent-wash);
  font-size: 12px;
  font-weight: 400;
  color: var(--ink);
  white-space: nowrap;
}
.saknas {
  border: 1px dashed var(--line-strong);
  background: none;
  color: var(--ink-secondary);
}
</style>
