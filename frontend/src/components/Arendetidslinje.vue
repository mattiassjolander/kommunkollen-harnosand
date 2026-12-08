<script setup lang="ts">
// Ärendets väg som en kort tidslinje på paragrafsidan (#294). Stegen, utfallen och avkortningen kommer från
// backend (arenden.arendets_vag) med samma regler som ärendesidan.
import type { Arendevag, Vagutfall } from '../api'
import { datum } from '../format'

defineProps<{ arende: Arendevag }>()

const lank = (sammantradeId: number, paragraf: number) => `/politik/sammantraden/${sammantradeId}/paragraf/${paragraf}`

function utfallstext(u: Vagutfall): string {
  if (u.typ === 'forslag') return `Förslag till ${u.organ}`
  if (u.typ === 'aterremiss') return 'Återremitterad'
  if (u.typ === 'bordlaggning') return 'Bordlagd'
  return 'Beslut'
}
</script>

<template>
  <ol class="tidslinje" data-testid="arendets-tidslinje">
    <template v-for="(s, i) in arende.vag" :key="i">
      <li
        v-if="s.typ === 'behandling'"
        class="steg"
        :class="{ aktuell: s.aktuell }"
        data-testid="tidslinje-steg"
        :data-organ="s.sammantrade.organ.id"
        :data-paragraf="s.paragraf"
        :data-aktuell="s.aktuell"
      >
        <RouterLink :to="lank(s.sammantrade.id, s.paragraf)" :aria-current="s.aktuell ? 'page' : undefined">
          {{ s.sammantrade.organ.namn }}, {{ datum(s.sammantrade.datum) }} § {{ s.paragraf }}
        </RouterLink>
        <span class="utfall" data-testid="tidslinje-utfall">{{ utfallstext(s.utfall) }}</span>
        <span v-if="s.aktuell" class="aktuelltext">Den här behandlingen</span>
      </li>
      <li v-else class="lucka" data-testid="tidslinje-lucka">
        <RouterLink :to="`/politik/arenden/${arende.id}`">
          … {{ s.antal }} {{ s.antal === 1 ? 'behandling' : 'behandlingar' }} till
        </RouterLink>
      </li>
    </template>
  </ol>
  <p class="slutligt" data-testid="tidslinje-slutligt">
    <template v-if="arende.slutligt_beslut">
      Slutligt beslut:
      <RouterLink :to="lank(arende.slutligt_beslut.sammantrade_id, arende.slutligt_beslut.paragraf)">
        {{ arende.slutligt_beslut.organ.namn }} {{ datum(arende.slutligt_beslut.datum) }} §
        {{ arende.slutligt_beslut.paragraf }}
      </RouterLink>
    </template>
    <template v-else>Inget slutligt beslut i protokollen än</template>
  </p>
</template>

<style scoped>
.tidslinje {
  list-style: none;
  margin: 0;
  padding: 0 0 0 20px;
  border-left: 2px solid var(--line);
  font-size: 13px;
}
.tidslinje li {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: 8px;
  padding: 0 0 8px;
}
.tidslinje li:last-child {
  padding-bottom: 0;
}
/* Punkten på linjen: tom för de andra behandlingarna, fylld för den här. */
.steg::before {
  content: '';
  position: absolute;
  left: -27px;
  top: 5px; /* mitt på den första raden, som är 24 px hög */
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--surface);
  border: 2px solid var(--accent);
}
.steg.aktuell::before {
  background: var(--accent);
}
/* Målstorlek (#264): länkarna står tätt i en lista, så de är minst 24 px höga. */
.tidslinje a,
.slutligt a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--accent);
}
.steg.aktuell a {
  font-weight: 600;
}
.utfall {
  color: var(--ink-secondary);
}
.aktuelltext {
  font-size: 12px;
  color: var(--ink-muted);
}
.slutligt {
  margin: 12px 0 8px;
  font-size: 13px;
}
</style>
