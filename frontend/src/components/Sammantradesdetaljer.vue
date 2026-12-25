<script setup lang="ts">
// Ett sammanträde i kalendern (#269): organ, datum, tid, plats, kallelse, handlingar, webbsändning, länk till
// sammanträdets sida och .ics-filen. Används i detaljpanelen och i dagvyns kort.
import type { Kalenderhandelse } from '../api'
import { sammantradesdatum } from '../format'
import { installt, tidstext } from '../kalender'
import { organfarg } from '../organ'

const props = defineProps<{ h: Kalenderhandelse; idag: string; rubrikId?: string; rubrikniva?: 2 | 3 }>()

const STATUS: Record<Kalenderhandelse['status'], string> = {
  planerat: 'Planerat',
  installt: 'Inställt',
  borttaget: 'Borttaget ur planen',
  hallet: 'Hållet',
}
function storlek(byte: number): string {
  return byte >= 1_000_000 ? `${(byte / 1_000_000).toFixed(0)} MB` : `${Math.max(1, Math.round(byte / 1_000))} kB`
}
const tidigare = () => props.h.datum < props.idag
</script>

<template>
  <div class="detaljer" :class="{ installt: installt(h) }" data-testid="sammantradesdetaljer" :data-datum="h.datum">
    <component :is="`h${rubrikniva ?? 2}`" :id="rubrikId" class="organnamn" :style="{ '--organ': organfarg(h.organ.id) }">
      {{ h.organ.namn }}
    </component>
    <p v-if="installt(h)" class="statusetikett" data-testid="status">{{ STATUS[h.status] }}</p>
    <dl>
      <dt>Datum</dt>
      <dd class="datum">{{ sammantradesdatum(h.datum) }}</dd>
      <dt>Tid</dt>
      <dd class="tid">{{ tidstext(h) }}</dd>
      <template v-if="h.plats && !installt(h)">
        <dt>Plats</dt>
        <dd data-testid="plats" :data-kalla="h.plats_kalla">
          {{ h.plats }}<template v-if="h.plats_antagen"> (enligt senaste protokollet)</template>
          <template v-else-if="h.plats_kalla === 'kallelse'"> (enligt kallelsen)</template>
        </dd>
      </template>
    </dl>
    <RouterLink
      v-if="h.beslut"
      class="beslutskalla"
      data-testid="enligt-beslut"
      :to="`/politik/sammantraden/${h.beslut.sammantrade_id}/paragraf/${h.beslut.paragraf}`"
    >
      Enligt beslut i protokollet ({{ h.beslut.organ.namn.toLowerCase() }} {{ h.beslut.datum }} § {{ h.beslut.paragraf }})
    </RouterLink>
    <ul class="lankar">
      <li v-if="h.protokoll">
        <RouterLink :to="`/politik/sammantraden/${h.id}`" data-testid="sammantradets-sida">
          Sammanträdets sida med protokollet
        </RouterLink>
      </li>
      <!-- Före protokollet har sammanträdet en sida när kallelsen är läst (#314). -->
      <li v-else-if="h.kallelsens_punkter">
        <RouterLink :to="`/politik/sammantraden/${h.id}`" data-testid="sammantradets-sida">
          Sammanträdets sida med kallelsens ärenden
        </RouterLink>
      </li>
      <li v-if="!h.protokoll && !installt(h)" class="anteckning">
        {{ tidigare() ? 'Protokollet finns inte i Kommunkollen än.' : 'Protokollet kommer efter sammanträdet.' }}
      </li>
      <li v-if="h.kallelse">
        <a :href="h.kallelse.url" rel="noopener" data-testid="kallelse">
          {{ h.kallelse.typ === 'kungorelse' ? 'Kungörelse' : 'Kallelse' }}
        </a>
      </li>
      <li v-for="x in h.handlingar" :key="x.url">
        <a :href="x.url" rel="noopener" data-testid="handlingar">
          Handlingar<template v-if="x.storlek"> ({{ storlek(x.storlek) }})</template>
        </a>
      </li>
      <li v-if="h.webbsandning && (!tidigare() || h.webbsandning.inspelning)">
        <a :href="h.webbsandning.url" rel="noopener" data-testid="webbsandning">
          {{ h.webbsandning.inspelning ? 'Inspelning' : 'Webb-tv' }}
        </a>
      </li>
      <li v-if="!installt(h)">
        <a :href="`/kalender/sammantraden/${h.id}.ics`" :download="`${h.organ.flode ?? h.organ.id.toLowerCase()}-${h.datum}.ics`" data-testid="ladda-ner-ics">
          Lägg till i kalendern (.ics)
        </a>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.organnamn {
  font-size: 16px;
  margin: 0 0 6px;
  border-left: 4px solid var(--organ);
  padding-left: 8px;
}
.statusetikett {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
  margin: 0 0 6px;
}
dl {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 2px 12px;
  margin: 0 0 8px;
  font-size: 13px;
}
dt {
  color: var(--ink-secondary);
}
dd {
  margin: 0;
}
.installt .organnamn,
.installt .datum,
.installt .tid {
  text-decoration: line-through;
  color: var(--ink-muted);
}
.beslutskalla {
  display: block;
  font-size: 12px;
  margin-bottom: 8px;
}
.lankar {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 4px;
  font-size: 13px;
}
.anteckning {
  color: var(--ink-muted);
  font-size: 12px;
}
</style>
