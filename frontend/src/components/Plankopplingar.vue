<script setup lang="ts">
// Kopplingar mellan detaljplaner och behandlingar (#237). Plattformen föreslår en koppling när planens namn,
// fastighetsbeteckning eller diarienummer förekommer i behandlingens rubrik.
import { beslutaPlankoppling, hamtaPlankopplingar, type Plankoppling } from '../api'
import Objektkopplingar from './Objektkopplingar.vue'

defineProps<{ flik: Plankoppling['status']; mina: boolean }>()

const GRUND: Record<Plankoppling['grund'], string> = {
  diarienummer: 'Samma diarienummer',
  namn: 'Planens namn i rubriken',
  fastighetsbeteckning: 'Fastighetsbeteckningen i rubriken',
}
</script>

<template>
  <Objektkopplingar
    namn="plan"
    rubrik="Detaljplaner"
    ingress="Behandlingar där en detaljplans eller ett planprograms namn, fastighetsbeteckning eller diarienummer förekommer. En bekräftad koppling visas på planens sida och på behandlingen."
    :grunder="GRUND"
    :flik="flik"
    :mina="mina"
    :hamta="hamtaPlankopplingar"
    :besluta="beslutaPlankoppling"
  >
    <template #objekt="{ koppling }">
      <p class="anteckning">{{ koppling.plan.typ === 'planprogram' ? 'Planprogram' : 'Detaljplan' }}</p>
      <RouterLink :to="`/politik/detaljplaner/${koppling.plan.id}`">{{ koppling.plan.namn }}</RouterLink>
    </template>
  </Objektkopplingar>
</template>
