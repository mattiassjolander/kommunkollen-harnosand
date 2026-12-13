<script setup lang="ts">
// Revisionens rekommendationer (#337), ordagrant och i rapportens ordning, under rapportens ord om vem de är riktade till.
// Varje rekommendation följs upp per organ: uppföljningsstatusen, och organets svar och åtgärder med citat, källa och
// datum.
import { computed } from 'vue'
import type { Revisionsanalys, Revisionsuppgift } from '../api'
import { datum } from '../format'
import Organetikett from './Organetikett.vue'
import Uppfoljningsstatus from './Uppfoljningsstatus.vue'

const props = defineProps<{ a: Revisionsanalys }>()

const grupper = computed(() => {
  const ut: { till: string; rek: Revisionsanalys['rekommendationer'] }[] = []
  for (const r of props.a.rekommendationer) {
    const g = ut.find((x) => x.till === r.riktad_till)
    if (g) g.rek.push(r)
    else ut.push({ till: r.riktad_till, rek: [r] })
  }
  return ut
})

function innehall(o: { svar: unknown[]; atgarder: unknown[] }): string {
  const delar = []
  if (o.svar.length) delar.push(o.svar.length === 1 ? 'Svar' : `${o.svar.length} svar`)
  if (o.atgarder.length) delar.push(o.atgarder.length === 1 ? '1 åtgärd' : `${o.atgarder.length} åtgärder`)
  return delar.join(' och ')
}

function kalla(u: Revisionsuppgift): string {
  const k = u.kalla
  const vad = { rapport: k.titel, svar: 'Svaret på kommunens sida', protokoll: 'Protokollet', handlingar: 'Handlingarna' }
  return `${vad[k.typ]}, s. ${k.sida}`
}
</script>

<template>
  <section v-for="(g, i) in grupper" :key="g.till" class="grupp" data-testid="rekommendationsgrupp">
    <h3 :id="`rek-${a.id}-${i}`">Till {{ g.till }}</h3>
    <ul class="rekommendationer" :aria-labelledby="`rek-${a.id}-${i}`">
      <li v-for="r in g.rek" :key="r.id" data-testid="rekommendation">
        <div>
          <blockquote data-testid="rekommendationstext">”{{ r.text }}”</blockquote>
          <p class="kalla">Ordagrant ur rapporten, <a :href="r.lank" target="_blank" rel="noopener">s. {{ r.sida }}</a></p>
        </div>
        <ul class="organ">
          <li v-for="o in r.organ" :key="o.organ.id" data-testid="uppfoljning" :data-organ="o.organ.id">
            <div class="rad">
              <Organetikett :id="o.organ.id" :namn="o.organ.namn" />
              <Uppfoljningsstatus :status="o.status" :namn="o.statusnamn" />
            </div>
            <details v-if="o.svar.length || o.atgarder.length">
              <summary>{{ innehall(o) }}<span class="visually-hidden"> från {{ o.organ.namn.toLocaleLowerCase('sv') }}</span></summary>
              <div v-for="(u, n) in [...o.svar, ...o.atgarder.flat()]" :key="n" class="uppgift" data-testid="uppgift">
                <p class="sort">
                  {{ u.statusnamn ? `Åtgärd, ${u.statusnamn.toLocaleLowerCase('sv')}` : 'Svar' }} · {{ datum(u.datum) }}
                </p>
                <blockquote>”{{ u.citat }}”</blockquote>
                <p class="kalla">
                  <a v-if="u.kalla.lank" :href="u.kalla.lank" target="_blank" rel="noopener">{{ kalla(u) }}</a>
                  <template v-else>{{ kalla(u) }}</template>
                  <template v-if="u.kalla.sammantrade && u.kalla.paragraf">
                    · <RouterLink :to="`/politik/sammantraden/${u.kalla.sammantrade.id}/paragraf/${u.kalla.paragraf}`">Behandlingen, § {{ u.kalla.paragraf }}</RouterLink>
                  </template>
                  <template v-else-if="u.kalla.sammantrade">
                    · <RouterLink :to="`/politik/sammantraden/${u.kalla.sammantrade.id}`">Sammanträdet</RouterLink>
                  </template>
                </p>
              </div>
            </details>
          </li>
        </ul>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.grupp + .grupp {
  margin-top: 24px;
}
h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-secondary);
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
.rekommendationer > li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px 32px;
  padding: 16px 0;
  border-bottom: 1px solid var(--line);
}
.grupp:last-child .rekommendationer > li:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}
blockquote {
  margin: 0;
  padding-left: 12px;
  border-left: 2px solid var(--line-strong);
  max-width: 60ch;
}
.kalla {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.organ {
  font-size: 13px;
}
.organ > li + li {
  margin-top: 12px;
}
.rad {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px 12px;
}
summary {
  padding: 4px 0;
  min-height: 24px;
  color: var(--ink-secondary);
  cursor: pointer;
}
.uppgift {
  margin: 4px 0 12px;
}
.sort {
  margin: 0 0 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
@media (max-width: 760px) {
  .rekommendationer > li {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
