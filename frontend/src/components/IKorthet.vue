<script setup lang="ts">
// "I korthet" (#293): paragraferna med oenighet, återremiss eller bordläggning, överst på sammanträdets sida.
// Urvalet och raderna räknas i backend (protokollsammanstallning.py) ur märkningarna (#162), i protokollets ordning
// och högst 8 rader. Har protokollet fler visar "Visa alla N" samma urval i Behandlingar (filtret `visa=i_korthet`).
// Plattformen värderar inte, så rutan säger aldrig "viktigaste" och aldrig att besluten var eniga: det finns ingen
// märkning "Enig". Votering, Reservation och Oenighet har samma fyllning som i Märkningar (#174, #319), och
// "Yrkanden från" har Oenighetens, eftersom det är oenigheten chipet visar. Återremitterad och Bordlagd är
// konturchips. Ingen partifärg, och partierna står som förkortningar (design.md).
import { nextTick } from 'vue'
import type { IKorthetRad, Sammanstallning, Sammanstallningsfilter } from '../api'
import { parti } from '../format'

const props = defineProps<{
  sammantradeId: number
  iKorthet: Sammanstallning['i_korthet']
  modelValue: Sammanstallningsfilter | ''
}>()
const emit = defineEmits<{ 'update:modelValue': [Sammanstallningsfilter | ''] }>()

const partier = (ps: string[]) => ps.map(parti).join(', ')

function reservation(r: NonNullable<IKorthetRad['reservation']>): string {
  return r.partier.length ? `Reservation: ${partier(r.partier)}` : r.text
}

async function visaAlla() {
  emit('update:modelValue', 'i_korthet')
  await nextTick()
  document.getElementById('beh-rubrik')?.scrollIntoView()
}

// Oenighet står som eget chip bara när varken votering, reservation eller yrkanden visar den.
const baraOenighet = (r: IKorthetRad) => r.oenighet && !r.voteringar.length && !r.reservation && !r.yrkanden_fran.length
const fler = () => props.iKorthet.antal > props.iKorthet.rader.length
</script>

<template>
  <section class="kort i-korthet" aria-labelledby="i-korthet-rubrik" data-testid="i-korthet">
    <h2 id="i-korthet-rubrik">I korthet</h2>
    <p class="ingress">Ärenden med oenighet, återremiss eller bordläggning.</p>

    <p v-if="!iKorthet.rader.length" class="ingen" data-testid="i-korthet-ingen">
      Protokollet visar ingen oenighet, återremiss eller bordläggning.
    </p>

    <template v-else>
      <ol class="rader">
        <li v-for="r in iKorthet.rader" :key="r.paragraf" data-testid="i-korthet-rad" :data-paragraf="r.paragraf">
          <RouterLink :to="`/politik/sammantraden/${sammantradeId}/paragraf/${r.paragraf}`" class="paragraf">
            <span class="nr">§ {{ r.paragraf }}</span>
            <span class="rubrik">{{ r.rubrik || 'Rubrik saknas' }}</span>
          </RouterLink>
          <ul class="detaljer" aria-label="Märkningar">
            <li v-for="(v, i) in r.voteringar" :key="`v${i}`" data-testid="i-korthet-votering">
              <span class="chip fylld votering">{{ v.text }}</span>
              <span v-if="v.vann" class="vann">Bifölls: {{ v.vann }}</span>
            </li>
            <li v-if="r.reservation" data-testid="i-korthet-reservation">
              <span class="chip fylld reservation">{{ reservation(r.reservation) }}</span>
            </li>
            <li v-if="r.yrkanden_fran.length" data-testid="i-korthet-yrkanden">
              <span class="chip fylld oenighet">Yrkanden från: {{ partier(r.yrkanden_fran) }}</span>
            </li>
            <li v-if="baraOenighet(r)"><span class="chip fylld oenighet">Oenighet</span></li>
            <li v-if="r.aterremitterad"><span class="chip">Återremitterad</span></li>
            <li v-if="r.bordlagd"><span class="chip">Bordlagd</span></li>
          </ul>
        </li>
      </ol>
      <button
        v-if="fler()"
        type="button"
        class="visa-alla"
        :aria-pressed="modelValue === 'i_korthet'"
        data-testid="i-korthet-visa-alla"
        @click="visaAlla"
      >
        Visa alla {{ iKorthet.antal }}
      </button>
    </template>
  </section>
</template>

<style scoped>
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
}
.kort h2 {
  margin: 0 0 4px;
}
.ingress,
.ingen {
  margin: 0;
  color: var(--ink-secondary);
  max-width: 70ch;
}
.ingen {
  margin-top: 12px;
}
.rader {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
}
.rader > li {
  padding: 8px 0;
  border-top: 1px solid var(--line);
}
.paragraf {
  display: inline-flex;
  align-items: baseline;
  gap: 12px;
  /* Målstorlek (#264): minst 24 px hög. */
  min-height: 24px;
  padding-block: 2px;
  font-weight: 600;
  color: var(--ink);
  text-decoration: none;
}
.paragraf:hover .rubrik {
  color: var(--accent);
  text-decoration: underline;
}
.nr {
  min-width: 48px;
  font-variant-numeric: tabular-nums;
  color: var(--ink-secondary);
}
.detaljer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  list-style: none;
  margin: 2px 0 0 60px;
  padding: 0;
}
.detaljer li {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
/* Chips som bara är text, 20 px höga (design.md, Märkningar). */
.chip {
  display: inline-flex;
  align-items: center;
  padding-inline: 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-mark);
  font-size: 11px;
  line-height: 18px;
  color: var(--ink);
  white-space: nowrap;
}
.fylld {
  border-color: transparent;
  font-weight: 500;
}
.votering {
  background: var(--markning-votering);
  color: var(--markning-votering-text);
}
.reservation {
  background: var(--markning-reservation);
  color: var(--markning-reservation-text);
}
.oenighet {
  background: var(--markning-oenighet);
  color: var(--markning-oenighet-text);
}
.vann {
  font-size: 12px;
  color: var(--ink-secondary);
}
.visa-alla {
  /* Målstorlek (#264): minst 24 px hög. */
  min-height: 24px;
  margin-top: 12px;
  padding: 2px 10px;
  font: inherit;
  font-size: 13px;
  color: var(--ink);
  background: var(--surface-raised);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  cursor: pointer;
}
.visa-alla:hover,
.visa-alla[aria-pressed='true'] {
  border-color: var(--accent);
  color: var(--accent);
}
@media (max-width: 760px) {
  .detaljer {
    margin-left: 0;
  }
}
</style>
