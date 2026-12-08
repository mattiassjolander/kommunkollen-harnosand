<script setup lang="ts">
// En punkts underlag i kommunens PDF (#314): "Underlag s. 142–159 (PDF, 54 MB)". Länken går till kommunens fil på
// punktens sida (#page=N). Plattformen sparar ingen kopia, och ingenting laddas förrän läsaren klickar. Sidorna står
// i texten, eftersom #page= inte öppnar rätt sida i alla mobiler. Finns kallelsen inte längre hos kommunen står
// sidorna kvar utan länk.
import { computed } from 'vue'
import type { Kallelseunderlag } from '../api'
import { filstorlek, sidtext } from '../format'

const props = withDefaults(defineProps<{ underlag: Kallelseunderlag; etikett?: string }>(), { etikett: 'Underlag' })
const text = computed(() => `${props.etikett} ${sidtext(props.underlag.fran, props.underlag.till)}`)
const fil = computed(() => (props.underlag.storlek ? `PDF, ${filstorlek(props.underlag.storlek)}` : 'PDF'))
</script>

<template>
  <a
    v-if="underlag.url"
    class="underlag"
    :href="underlag.url"
    target="_blank"
    rel="noopener"
    data-testid="underlag"
    :data-sida="underlag.fran"
    >{{ text }} <span class="fil">({{ fil }})</span></a
  >
  <span v-else class="underlag utan-lank" data-testid="underlag" :data-sida="underlag.fran">{{ text }}</span>
</template>

<style scoped>
.underlag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  /* Målstorlek (#264): minst 24 px hög. */
  min-height: 24px;
  font-size: 13px;
}
a.underlag {
  color: var(--accent);
}
.utan-lank,
.fil {
  color: var(--ink-secondary);
}
</style>
