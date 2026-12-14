<script setup lang="ts">
// Personer med länk till ledamotens sida och partiets förkortning som text, i protokollets ordning.
import type { Namngiven } from '../api'
import Partimarkering from './Partimarkering.vue'
import Periodmarkering from './Periodmarkering.vue'

defineProps<{ personer: Namngiven[] }>()
</script>

<template>
  <template v-for="(p, j) in personer" :key="p.namn">
    <template v-if="j">, </template>
    <RouterLink v-if="p.ledamot_id" :to="`/politik/ledamoter/${p.ledamot_id}`">{{ p.namn }}</RouterLink>
    <template v-else>{{ p.namn }}</template>
    {{ ' ' }}<Partimarkering :parti="p.parti" /><Periodmarkering v-if="p.partitillhorighet" :period="p.partitillhorighet" />
  </template>
</template>
