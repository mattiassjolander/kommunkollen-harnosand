<script setup lang="ts">
// Tidsrutnätet i kalenderns vecko- och dagvy (#269), kl. 07–21. Ett block går från start- till sluttid, och
// sammanträden som krockar står bredvid varandra. En ungefärlig sluttid ger blocket ett streckat slut. Saknas
// sluttiden får blocket en standardlängd och märks på samma sätt. Sammanträden utan starttid står överst.
import { computed } from 'vue'
import type { Kalenderhandelse } from '../api'
import {
  FORSTA_TIMME,
  SISTA_TIMME,
  block,
  handelsebeskrivning,
  installt,
  klockslag,
  kortVeckodag,
  langtDatum,
} from '../kalender'
import { organfarg, organforkortning } from '../organ'

const props = defineProps<{ dagar: string[]; idag: string; perDag: Map<string, Kalenderhandelse[]> }>()
const emit = defineEmits<{ oppna: [h: Kalenderhandelse, el: HTMLElement]; dag: [datum: string] }>()

const TIMHOJD = 44
const timmar = Array.from({ length: SISTA_TIMME - FORSTA_TIMME }, (_, i) => FORSTA_TIMME + i)
const ensam = computed(() => props.dagar.length === 1)
const perKolumn = computed(() => props.dagar.map((d) => block(props.perDag.get(d) ?? [])))
const utanTid = computed(() => props.dagar.map((d) => (props.perDag.get(d) ?? []).filter((h) => !h.starttid)))
const nagonUtanTid = computed(() => utanTid.value.some((l) => l.length))

function lage(b: ReturnType<typeof block>[number]) {
  const [min, max] = [FORSTA_TIMME * 60, SISTA_TIMME * 60]
  const start = Math.min(Math.max(b.start, min), max - 30)
  const slut = Math.min(Math.max(b.slut, start + 30), max)
  return {
    top: `${((start - min) / 60) * TIMHOJD}px`,
    height: `${((slut - start) / 60) * TIMHOJD - 2}px`,
    left: `calc(${(b.kolumn / b.kolumner) * 100}% + 2px)`,
    width: `calc(${100 / b.kolumner}% - 4px)`,
    '--organ': organfarg(b.h.organ.id),
  }
}
</script>

<template>
  <div class="tidsrutnat" :class="{ ensam }" :style="{ '--dagar': dagar.length, '--timhojd': `${TIMHOJD}px` }" data-testid="tidsrutnat">
    <div class="huvud">
      <span />
      <template v-for="d in dagar" :key="d">
        <span v-if="ensam" class="dagrubrik" :class="{ idag: d === idag }" aria-hidden="true">
          {{ kortVeckodag(d) }} <strong>{{ Number(d.slice(8)) }}</strong>
        </span>
        <button
          v-else
          type="button"
          class="dagrubrik"
          :class="{ idag: d === idag }"
          data-testid="dagrubrik"
          :data-dag="d"
          @click="emit('dag', d)"
        >
          {{ kortVeckodag(d) }} <strong>{{ Number(d.slice(8)) }}</strong>
          <span class="visually-hidden">, {{ langtDatum(d) }}{{ d === idag ? ', i dag' : '' }}, visa dagen</span>
        </button>
      </template>
    </div>
    <div v-if="nagonUtanTid" class="rad utan-tid">
      <span class="timetikett">Utan tid</span>
      <div v-for="(lista, i) in utanTid" :key="dagar[i]" class="cell">
        <button
          v-for="h in lista"
          :key="h.id"
          type="button"
          class="chip"
          :class="{ installt: installt(h) }"
          :style="{ '--organ': organfarg(h.organ.id) }"
          :title="handelsebeskrivning(h)"
          data-testid="block"
          :data-organ="h.organ.id"
          :data-sammantrade-id="h.id"
          @click="emit('oppna', h, $event.currentTarget as HTMLElement)"
        >
          <span aria-hidden="true">{{ ensam ? h.organ.namn : organforkortning(h.organ.id) }}</span>
          <span class="visually-hidden">{{ handelsebeskrivning(h) }}</span>
        </button>
      </div>
    </div>
    <div class="rad kropp">
      <div class="timmar" aria-hidden="true">
        <span v-for="t in timmar" :key="t" class="timetikett">{{ String(t).padStart(2, '0') }}:00</span>
      </div>
      <section
        v-for="(kolumn, i) in perKolumn"
        :key="dagar[i]"
        class="kolumn"
        :class="{ idag: dagar[i] === idag }"
        :aria-label="langtDatum(dagar[i])"
        data-testid="dagkolumn"
        :data-dag="dagar[i]"
      >
        <button
          v-for="b in kolumn"
          :key="b.h.id"
          type="button"
          class="block"
          :class="{ installt: installt(b.h), osakert: b.osakertSlut }"
          :style="lage(b)"
          :title="handelsebeskrivning(b.h)"
          data-testid="block"
          :data-organ="b.h.organ.id"
          :data-status="b.h.status"
          :data-sammantrade-id="b.h.id"
          :data-kolumn="b.kolumn"
          :data-kolumner="b.kolumner"
          :data-osakert="b.osakertSlut"
          @click="emit('oppna', b.h, $event.currentTarget as HTMLElement)"
        >
          <span aria-hidden="true">
            <span class="klocka">{{ klockslag(b.h.starttid!) }}</span>
            {{ ensam ? b.h.organ.namn : organforkortning(b.h.organ.id) }}
          </span>
          <span class="visually-hidden">{{ handelsebeskrivning(b.h) }}</span>
        </button>
      </section>
    </div>
  </div>
</template>

<style scoped>
.tidsrutnat {
  --kolumner: 48px repeat(var(--dagar), minmax(0, 1fr));
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
  font-size: 12px;
}
.huvud,
.rad {
  display: grid;
  grid-template-columns: var(--kolumner);
}
.huvud {
  border-bottom: 1px solid var(--line);
}
.dagrubrik {
  font: inherit;
  text-align: left;
  padding: 6px;
  color: var(--ink-secondary);
  border: none;
  border-left: 1px solid var(--line);
  background: none;
}
button.dagrubrik {
  cursor: pointer;
}
button.dagrubrik:hover {
  background: var(--accent-wash);
}
.dagrubrik strong {
  color: var(--ink);
}
.dagrubrik.idag strong {
  display: inline-block;
  min-width: 22px;
  border-radius: 11px;
  text-align: center;
  background: var(--accent);
  color: var(--surface);
}
.utan-tid {
  border-bottom: 1px solid var(--line);
}
.utan-tid .cell {
  border-left: 1px solid var(--line);
  padding: 2px;
}
.timetikett {
  color: var(--ink-muted);
  padding: 0 6px;
  font-variant-numeric: tabular-nums;
}
.timmar {
  display: grid;
  grid-auto-rows: var(--timhojd);
}
.timmar .timetikett {
  transform: translateY(-0.6em);
}
.timmar .timetikett:first-child {
  transform: none;
}
.kolumn {
  position: relative;
  height: calc(var(--timhojd) * 14);
  border-left: 1px solid var(--line);
  background-image: repeating-linear-gradient(
    to bottom,
    transparent 0,
    transparent calc(var(--timhojd) - 1px),
    var(--line) calc(var(--timhojd) - 1px),
    var(--line) var(--timhojd)
  );
}
.kolumn.idag {
  background-color: var(--accent-wash);
}
.block,
.chip {
  font: inherit;
  font-size: 12px;
  line-height: 16px;
  color: var(--ink);
  text-align: left;
  border: 1px solid var(--line-strong);
  border-left: 3px solid var(--organ);
  border-radius: 2px;
  background: var(--page);
  overflow: hidden;
  cursor: pointer;
}
.chip {
  display: flex;
  align-items: center;
  width: 100%;
  padding-inline: 4px;
  margin-bottom: 2px;
  white-space: nowrap;
}
.block {
  position: absolute;
  display: flex;
  align-items: flex-start;
  padding: 2px 4px;
}
.block:hover,
.chip:hover {
  text-decoration: underline;
}
/* Ungefärlig eller saknad sluttid: streckat slut. */
.block.osakert {
  border-bottom: 2px dashed var(--ink-muted);
}
.installt {
  text-decoration: line-through;
  color: var(--ink-muted);
}
.klocka {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}
.visually-hidden {
  white-space: nowrap;
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
</style>
