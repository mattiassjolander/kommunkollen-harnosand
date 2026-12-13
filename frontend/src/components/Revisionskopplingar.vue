<script setup lang="ts">
// Kopplingar mellan revisionens granskningar och nämndernas svar i protokollen (#337). En granskning utan rapport har
// ingen sida förrän en koppling till den är bekräftad, så den är ingen länk i förslagen.
import { beslutaRevisionskoppling, hamtaRevisionskopplingar, type Revisionskoppling } from '../api'
import Objektkopplingar from './Objektkopplingar.vue'

defineProps<{ flik: Revisionskoppling['status']; mina: boolean }>()

const GRUND: Record<Revisionskoppling['grund'], string> = {
  rubrik: 'Granskningen nämns i rubriken',
  beslut: 'Granskningen nämns i beslutet',
}
</script>

<template>
  <Objektkopplingar
    namn="revisions"
    rubrik="Revision"
    ingress="Behandlingar som ser ut att vara en nämnds svar på en av revisionens granskningar. En bekräftad koppling visas på granskningens sida och på behandlingen. Finns ingen rapport på kommunens sida blir granskningen synlig för läsarna först när ett svar är bekräftat."
    :grunder="GRUND"
    :flik="flik"
    :mina="mina"
    :hamta="hamtaRevisionskopplingar"
    :besluta="beslutaRevisionskoppling"
  >
    <template #objekt="{ koppling: k }">
      <p class="anteckning">
        {{ k.granskning.typnamn ?? 'Granskning' }}, {{ k.granskning.ar }}
        <template v-if="!k.granskning.har_rapport"> · rapporten finns inte på kommunens sida</template>
      </p>
      <RouterLink v-if="k.granskning.har_rapport || k.status === 'bekraftad'" :to="`/politik/revision/${k.granskning.id}`">
        {{ k.granskning.titel }}
      </RouterLink>
      <strong v-else>{{ k.granskning.titel }}</strong>
    </template>
  </Objektkopplingar>
</template>
