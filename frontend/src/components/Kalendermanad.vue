<script setup lang="ts">
// Kalenderns månadsvy (#269): en månad i full bredd, alltid 6 veckorader, så att höjden är densamma varje månad.
// Dagar från föregående och nästa månad är grå. På dator står sammanträdena som chips, högst tre per dag och
// sedan "+N till", som öppnar dagvyn. På mobil står en färgad prick per sammanträde, och ett tryck på en dag visar
// dagens sammanträden under rutnätet.
import { computed } from 'vue'
import type { Kalenderhandelse } from '../api'
import { dagOchManad, handelsebeskrivning, installt, klockslag, langtDatum, manadsrutnat, veckonummer } from '../kalender'
import { organfarg, organforkortning } from '../organ'
import Sammantradesdetaljer from './Sammantradesdetaljer.vue'

const props = defineProps<{
  datum: string
  idag: string
  perDag: Map<string, Kalenderhandelse[]>
  mobil: boolean
}>()
const emit = defineEmits<{ oppna: [h: Kalenderhandelse, el: HTMLElement]; dag: [datum: string]; valj: [datum: string] }>()

const MAX = 3
const VECKODAGAR = ['Måndag', 'Tisdag', 'Onsdag', 'Torsdag', 'Fredag', 'Lördag', 'Söndag']
const rutnat = computed(() => manadsrutnat(props.datum))
const manad = computed(() => props.datum.slice(0, 7))
const dagens = computed(() => props.perDag.get(props.datum) ?? [])
const antalText = (n: number) => (n === 0 ? 'inga sammanträden' : n === 1 ? '1 sammanträde' : `${n} sammanträden`)
</script>

<template>
  <table class="manad" :class="{ mobil }" data-testid="manadsvy" :data-manad="manad">
    <thead>
      <tr>
        <th v-for="d in VECKODAGAR" :key="d" scope="col">
          <abbr :title="d">{{ mobil ? d.charAt(0) : d.slice(0, 3) }}</abbr>
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="vecka in rutnat" :key="vecka[0]" :data-vecka="veckonummer(vecka[0])">
        <td
          v-for="dag in vecka"
          :key="dag"
          :class="{ utanfor: dag.slice(0, 7) !== manad, idag: dag === idag, vald: mobil && dag === datum }"
          :data-dag="dag"
          data-testid="dag"
        >
          <template v-if="!mobil">
            <button
              type="button"
              class="dagnummer"
              :aria-current="dag === idag ? 'date' : undefined"
              @click="emit('dag', dag)"
            >
              {{ Number(dag.slice(8)) }}<span class="visually-hidden">, {{ langtDatum(dag) }}{{ dag === idag ? ", i dag" : "" }}, visa dagen</span>
            </button>
            <button
              v-for="h in (perDag.get(dag) ?? []).slice(0, MAX)"
              :key="h.id"
              type="button"
              class="chip"
              :class="{ installt: installt(h) }"
              :style="{ '--organ': organfarg(h.organ.id) }"
              :title="handelsebeskrivning(h)"
              data-testid="chip"
              :data-organ="h.organ.id"
              :data-status="h.status"
              :data-sammantrade-id="h.id"
              @click="emit('oppna', h, $event.currentTarget as HTMLElement)"
            >
              <span aria-hidden="true" data-testid="chiptext">{{ h.starttid ? `${klockslag(h.starttid)} ` : '' }}{{ organforkortning(h.organ.id) }}</span>
              <svg v-if="h.protokoll" class="protokollikon" viewBox="0 0 10 12" aria-hidden="true" data-testid="protokollikon">
                <path d="M1 .5h5.5L9 3v8.5H1z M6.5 .5V3H9 M3 6h4 M3 8h4" fill="none" stroke="currentColor" />
              </svg>
              <span class="visually-hidden">{{ handelsebeskrivning(h) }}</span>
            </button>
            <button
              v-if="(perDag.get(dag) ?? []).length > MAX"
              type="button"
              class="fler"
              data-testid="fler"
              @click="emit('dag', dag)"
            >
              <span data-testid="flertext">+{{ (perDag.get(dag) ?? []).length - MAX }} till</span>
              <span class="visually-hidden">{{ ` ${dagOchManad(dag)}, visa dagen` }}</span>
            </button>
          </template>
          <button
            v-else
            type="button"
            class="mobildag"
            :aria-pressed="dag === datum"
            :aria-current="dag === idag ? 'date' : undefined"
            @click="emit('valj', dag)"
          >
            <span class="dagnummer">{{ Number(dag.slice(8)) }}</span>
            <span class="visually-hidden">
              , {{ langtDatum(dag) }}{{ dag === idag ? ', i dag' : '' }}, {{ antalText((perDag.get(dag) ?? []).length) }}
            </span>
            <span class="prickar" aria-hidden="true">
              <span
                v-for="h in perDag.get(dag) ?? []"
                :key="h.id"
                class="prick"
                :class="{ installt: installt(h) }"
                :style="{ '--organ': organfarg(h.organ.id) }"
                data-testid="prick"
                :data-organ="h.organ.id"
              />
            </span>
          </button>
        </td>
      </tr>
    </tbody>
  </table>

  <section v-if="mobil" class="dagens" aria-labelledby="dagens-rubrik" data-testid="dagens-sammantraden">
    <h3 id="dagens-rubrik">{{ langtDatum(datum) }}</h3>
    <p v-if="!dagens.length" class="saknas">Inga sammanträden den här dagen.</p>
    <ul v-else>
      <li v-for="h in dagens" :key="h.id">
        <Sammantradesdetaljer :h="h" :idag="idag" :rubrikniva="3" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.manad {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 12px;
}
.manad th {
  color: var(--ink-secondary);
  font-weight: 600;
  padding: 4px 6px;
  text-align: left;
}
abbr {
  text-decoration: none;
}
.manad td {
  border: 1px solid var(--line);
  /* Fast höjd: dagnumret, tre chips och "+N till" ryms, och månaden är lika hög varje månad. Alla är minst
     24 px höga (#264). */
  height: 136px;
  vertical-align: top;
  padding: 4px;
  background: var(--surface);
  overflow: hidden;
}
.manad td.utanfor {
  background: var(--page);
}
.dagnummer {
  display: inline-block;
  font: inherit;
  font-size: 12px;
  min-width: 24px;
  height: 24px;
  padding: 0 4px;
  margin-bottom: 2px;
  border: none;
  border-radius: 12px;
  background: none;
  color: var(--ink-secondary);
  text-align: center;
  cursor: pointer;
}
button.dagnummer:hover {
  background: var(--accent-wash);
  color: var(--ink);
}
.utanfor .dagnummer {
  color: var(--ink-muted);
}
.idag .dagnummer {
  background: var(--accent);
  color: var(--surface);
  font-weight: 700;
}
.idag button.dagnummer:hover {
  background: var(--accent);
  color: var(--surface);
}
/* Chippet: neutral bakgrund och organets färg som kantlinje till vänster (design.md, Organfärger). */
.chip {
  display: flex;
  align-items: center;
  gap: 4px;
  width: 100%;
  font: inherit;
  font-size: 12px;
  line-height: 18px;
  margin: 0 0 2px;
  padding-inline: 4px;
  border: none;
  border-left: 3px solid var(--organ);
  border-radius: 2px;
  background: var(--page);
  color: var(--ink);
  text-align: left;
  white-space: nowrap;
  overflow: hidden;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
}
.utanfor .chip {
  background: var(--surface);
}
.chip:hover {
  text-decoration: underline;
}
.chip.installt {
  text-decoration: line-through;
  color: var(--ink-muted);
}
.protokollikon {
  width: 9px;
  height: 11px;
  flex: none;
  color: var(--ink-secondary);
}
.fler {
  min-height: 24px;
  font: inherit;
  font-size: 12px;
  padding: 0 4px;
  border: none;
  background: none;
  color: var(--accent);
  cursor: pointer;
}
.fler:hover {
  text-decoration: underline;
}

/* Mobil: prickar i stället för chips, och hela dagen är en knapp. */
.mobil td {
  height: 52px;
  padding: 0;
}
.mobildag {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  width: 100%;
  height: 100%;
  padding: 4px 0;
  font: inherit;
  border: none;
  background: none;
  color: var(--ink);
  cursor: pointer;
}
.mobil .vald {
  background: var(--accent-wash);
}
.mobil .vald .mobildag {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}
.prickar {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 2px;
}
.prick {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--organ);
}
.prick.installt {
  background: none;
  box-shadow: inset 0 0 0 1.5px var(--organ);
}
.dagens h3 {
  font-size: 15px;
  margin: 16px 0 8px;
}
.dagens ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 12px;
}
.dagens li {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
  padding: 12px;
}
.saknas {
  color: var(--ink-secondary);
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
