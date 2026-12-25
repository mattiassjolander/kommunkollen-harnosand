<script setup lang="ts">
// Källrad för en uppgift ur ett protokoll: originalet hos kommunen och plattformens kopia.
// Med `dokument` länkar raden också till sammanträdets övriga dokument (#229): paragrafprotokoll och delar
// av protokollet.
import { computed } from 'vue'
import type { Protokollkalla, Sammantradesdokument } from '../api'
import { datum } from '../format'

const props = defineProps<{
  protokoll: Protokollkalla | Sammantradesdokument
  paragraf?: number
  dokument?: Sammantradesdokument[]
}>()

// Uppgiften kommer ur ett paragrafprotokoll som inte är sammanträdets huvudkälla: paragrafen finns bara där.
const urParagrafprotokoll = computed(() => 'huvudkalla' in props.protokoll && !props.protokoll.huvudkalla)
const flera = computed(() => (props.dokument?.length ?? 0) > 1)
</script>

<template>
  <p class="kallrad" data-testid="kallrad">
    Källa:
    <a :href="protokoll.url" target="_blank" rel="noopener" data-testid="original">{{ protokoll.filnamn }}</a>
    <template v-if="paragraf"> § {{ paragraf }}</template>
    (harnosand.se)
    <template v-if="protokoll.kopia">
      · <a :href="protokoll.kopia" target="_blank" rel="noopener" data-testid="kopia">Sparad kopia</a>
    </template>
    <template v-if="protokoll.version > 1"> · Version {{ protokoll.version }}</template>
    · Hämtad {{ datum(protokoll.hamtad) }}
    <span class="hash" :title="`SHA-256 ${protokoll.sha256}`">· SHA-256 {{ protokoll.sha256.slice(0, 12) }}…</span>
  </p>
  <p v-if="flera" class="kallrad" data-testid="dokument">
    Dokument:
    <template v-for="(d, i) in dokument" :key="d.dokument_id"
      ><template v-if="i"> · </template
      ><a :href="d.url" target="_blank" rel="noopener" data-testid="dokumentlank">{{ d.text }}</a
      ><template v-if="d.kopia"> (<a :href="d.kopia" target="_blank" rel="noopener">sparad kopia</a>)</template></template
    >
  </p>
  <p v-if="urParagrafprotokoll" class="kallrad" data-testid="ur-paragrafprotokoll">
    Paragrafen finns bara i paragrafprotokollet, inte i protokollet för hela sammanträdet.
  </p>
  <p v-else-if="protokoll.typ === 'paragrafprotokoll'" class="kallrad" data-testid="paragrafprotokoll">
    Uppgifterna kommer från ett paragrafprotokoll med de paragrafer som justerades direkt. När hela protokollet
    publiceras blir det sammanträdets källa.
  </p>
</template>

<style scoped>
.kallrad {
  font-size: 12px;
  color: var(--ink-muted);
  margin: 12px 0 0;
}
.kallrad a {
  color: inherit;
}
.hash {
  font-variant-numeric: tabular-nums;
}
</style>
