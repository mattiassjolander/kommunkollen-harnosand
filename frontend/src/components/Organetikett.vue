<script setup lang="ts">
// Ett organ med sin färg som kantlinje (design.md, Organfärger). Med `kort` står förkortningen, och det fulla namnet
// finns i `title` och i text för skärmläsare.
import { organfarg, organforkortning } from '../organ'

defineProps<{ id: string; namn: string; kort?: boolean }>()
</script>

<template>
  <span class="organ" :style="{ borderColor: organfarg(id) }" :title="kort ? namn : undefined" :data-organ="id">
    <template v-if="kort">
      <span aria-hidden="true">{{ organforkortning(id) }}</span><span class="visually-hidden">{{ namn }}</span>
    </template>
    <template v-else>{{ namn }}</template>
  </span>
</template>

<style scoped>
.organ {
  border-left: 3px solid;
  padding-left: 6px;
  color: var(--ink);
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
